"""Autenticação, sessão e gestão da coleção 'usuarios' no Firestore."""
import json
import os
import re
from datetime import datetime

from flask import g, session
from werkzeug.security import check_password_hash, generate_password_hash

from config import settings
from config.firebase_config import get_db
from services import saude_service

HASH_METODO = "pbkdf2:sha256"
ROLES = ("user", "admin")
_NAO_CARREGADO = object()
_REGEX_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _colecao():
    return get_db().collection(settings.COLECAO_USUARIOS)


def agora_texto():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _ordem_id(user_id):
    return int(re.sub(r"\D", "", str(user_id)) or 0)


def gerar_hash(senha):
    return generate_password_hash(senha, method=HASH_METODO)


def normalizar_usuario(doc_id, dados):
    """Converte qualquer documento de usuário para o schema atual.

    Aceita documentos antigos (funcao 'comum'/'admin', excluido, sexo em texto)
    e documentos novos (role, ativo, sexo 1/0).
    """
    usuario = dict(dados or {})
    for campo_antigo in ("id", "funcao", "excluido", "peso", "foto_perfil"):
        usuario.pop(campo_antigo, None)

    usuario["user_id"] = str(doc_id)

    papel = (dados or {}).get("role") or (dados or {}).get("funcao")
    usuario["role"] = "admin" if papel == "admin" else "user"

    if "ativo" in (dados or {}):
        usuario["ativo"] = bool(dados["ativo"])
    else:
        usuario["ativo"] = not (dados or {}).get("excluido", False)

    sexo = usuario.get("sexo")
    if isinstance(sexo, str):
        usuario["sexo"] = saude_service.SEXOS.get(sexo.strip().lower(), 0)

    for campo in ("idade", "altura", "sexo", "nome", "email"):
        usuario.setdefault(campo, None)
    return usuario


def usuario_publico(usuario):
    if not usuario:
        return None
    return {chave: valor for chave, valor in usuario.items() if chave != "senha_hash"}


def buscar_usuario(user_id, incluir_inativos=False):
    if not user_id:
        return None

    documento = _colecao().document(str(user_id)).get()
    if not documento.exists:
        return None

    usuario = normalizar_usuario(documento.id, documento.to_dict())
    if not incluir_inativos and not usuario["ativo"]:
        return None
    return usuario


def buscar_por_email(email, ignorar_id=None):
    email = (email or "").strip().lower()
    if not email:
        return None

    for documento in _colecao().where("email", "==", email).limit(5).stream():
        usuario = normalizar_usuario(documento.id, documento.to_dict())
        if usuario["user_id"] != str(ignorar_id or ""):
            return usuario
    return None


def listar_usuarios():
    usuarios = [normalizar_usuario(d.id, d.to_dict()) for d in _colecao().stream()]
    return sorted(usuarios, key=lambda u: _ordem_id(u["user_id"]))


def proximo_user_id():
    maior = max((_ordem_id(d.id) for d in _colecao().stream()), default=0)
    return f"usr-{maior + 1:03d}"


def criar_usuario(nome, email, senha, role="user", idade=None, sexo=None, altura=None):
    user_id = proximo_user_id()
    dados = {
        "user_id": user_id,
        "nome": nome,
        "email": email.strip().lower(),
        "senha_hash": gerar_hash(senha),
        "role": role,
        "ativo": True,
        "idade": idade,
        "sexo": sexo,
        "altura": altura,
        "data_cadastro": agora_texto(),
    }
    _colecao().document(user_id).set(dados)
    return normalizar_usuario(user_id, dados)


def atualizar_usuario(user_id, **campos):
    _colecao().document(str(user_id)).update(campos)


def validar_dados_pessoais(nome, email, senha=None, idade=None, sexo=None, altura=None,
                           exigir_senha=False):
    """Retorna a mensagem de erro (ou None) para os dados de cadastro/perfil."""
    if not nome or not email:
        return "Nome e e-mail são obrigatórios."
    if not _REGEX_EMAIL.match(email):
        return "Informe um e-mail válido."
    if exigir_senha and not senha:
        return "Informe uma senha."
    if senha and len(senha) < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    try:
        saude_service.ler_biometria(idade, sexo, altura)
    except ValueError as erro:
        return str(erro)
    return None


def autenticar(email, senha):
    usuario = buscar_por_email(email)
    if not usuario or not usuario["ativo"]:
        return None
    if not check_password_hash(usuario.get("senha_hash", ""), senha or ""):
        return None
    return usuario


def iniciar_sessao(usuario, lembrar=False):
    session.clear()
    session["user_id"] = usuario["user_id"]
    session["nome"] = usuario["nome"]
    session["email"] = usuario["email"]
    session["role"] = usuario["role"]
    session.permanent = lembrar


def usuario_atual():
    """Usuário da sessão ativa, ou None. O resultado é guardado por requisição."""
    cache = getattr(g, "_usuario_atual", _NAO_CARREGADO)
    if cache is not _NAO_CARREGADO:
        return cache

    user_id = session.get("user_id")
    usuario = buscar_usuario(user_id) if user_id else None
    if user_id and usuario is None:
        session.clear()

    g._usuario_atual = usuario
    return usuario


def criar_administrador_inicial():
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    senha = os.getenv("ADMIN_PASSWORD", "")
    if not email or not senha:
        return
    if any(u["role"] == "admin" for u in listar_usuarios()):
        return
    if buscar_por_email(email):
        return

    criar_usuario(
        os.getenv("ADMIN_NAME", "Administrador"), email, senha, role="admin"
    )


def migrar_legado_se_necessario(caminho=None):
    """Importa data/database.json para o Firestore, apenas se a coleção estiver vazia."""
    caminho = caminho or settings.ARQUIVO_LEGADO_JSON
    if next(_colecao().limit(1).stream(), None) is not None:
        return 0
    if not caminho.exists():
        return 0

    with caminho.open(encoding="utf-8") as arquivo:
        registros = json.load(arquivo)
    if not isinstance(registros, list) or not registros:
        return 0

    lote = get_db().batch()
    for registro in registros:
        doc_id = str(registro.get("user_id") or registro.get("id"))
        lote.set(_colecao().document(doc_id), normalizar_usuario(doc_id, registro))
    lote.commit()
    return len(registros)
