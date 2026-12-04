"""Operações nas coleções 'historico_medidas' e 'metas' do Firestore.

Todas as consultas usam apenas where('user_id') e a ordenação é feita em
Python, evitando índices compostos no Firestore.
"""
import uuid
from datetime import datetime

from werkzeug.utils import secure_filename

from config import settings
from config.firebase_config import get_db
from services import saude_service
from services.auth_service import agora_texto

PERIODICIDADES_VALIDAS = {codigo: rotulo for codigo, rotulo in settings.PERIODICIDADES}
TIPOS_META_VALIDOS = {codigo for codigo, _ in settings.TIPOS_META}
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"


def _historico():
    return get_db().collection(settings.COLECAO_HISTORICO)


def _metas():
    return get_db().collection(settings.COLECAO_METAS)


def _formatar_data(texto):
    try:
        return datetime.strptime(texto, FORMATO_DATA).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return texto or ""


# FOTOS -------------------------------------------------------------

def _assinatura_valida(cabecalho, extensao):
    if extensao == "png":
        return cabecalho.startswith(b"\x89PNG\r\n\x1a\n")
    if extensao in ("jpg", "jpeg"):
        return cabecalho.startswith(b"\xff\xd8\xff")
    if extensao == "webp":
        return cabecalho[:4] == b"RIFF" and cabecalho[8:12] == b"WEBP"
    return False


def salvar_foto(arquivo, user_id, historico_id):
    """Salva a foto em static/uploads/evolucao/<user_id>/<historico_id>.<ext>.

    Retorna o caminho relativo a static/ (campo url_foto).
    """
    if not arquivo or not arquivo.filename:
        raise ValueError("Envie a foto corporal desta medição.")

    nome = secure_filename(arquivo.filename)
    if "." not in nome:
        raise ValueError("Use uma imagem PNG, JPG ou WEBP.")

    extensao = nome.rsplit(".", 1)[1].lower()
    if extensao not in settings.EXTENSOES_PERMITIDAS:
        raise ValueError("Use uma imagem PNG, JPG ou WEBP.")

    cabecalho = arquivo.stream.read(12)
    arquivo.stream.seek(0)
    if not _assinatura_valida(cabecalho, extensao):
        raise ValueError("O arquivo enviado não é uma imagem válida.")

    pasta = settings.UPLOAD_BASE_DIR / str(user_id)
    pasta.mkdir(parents=True, exist_ok=True)
    nome_final = f"{historico_id}.{extensao}"
    arquivo.save(pasta / nome_final)
    return f"uploads/evolucao/{user_id}/{nome_final}"


# MEDIÇÕES ----------------------------------------------------------

def listar_medicoes(user_id):
    """Medições do usuário, da mais antiga para a mais recente."""
    registros = [d.to_dict() for d in _historico().where("user_id", "==", str(user_id)).stream()]
    return sorted(registros, key=lambda r: r.get("data_registro", ""))


def ultima_medicao(user_id):
    medicoes = listar_medicoes(user_id)
    return medicoes[-1] if medicoes else None


def registrar_medicao(usuario, peso, periodicidade, observacoes, arquivo):
    user_id = usuario["user_id"]

    if usuario.get("idade") is None or usuario.get("sexo") is None or usuario.get("altura") is None:
        raise ValueError("Complete idade, sexo e altura no seu perfil antes de registrar medições.")
    if periodicidade not in PERIODICIDADES_VALIDAS:
        raise ValueError("Selecione uma periodicidade válida.")

    peso_valido = saude_service.ler_numero(peso, "Peso", *saude_service.LIMITES_PESO)
    observacoes = (observacoes or "").strip()[:300]

    metricas = saude_service.calcular_metricas(
        peso_valido, usuario["altura"], usuario["idade"], usuario["sexo"]
    )

    historico_id = f"hist_{user_id}_{datetime.now():%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}"
    url_foto = salvar_foto(arquivo, user_id, historico_id)

    registro = {
        "historico_id": historico_id,
        "user_id": user_id,
        "peso": peso_valido,
        "altura": usuario["altura"],
        "imc": metricas["imc"],
        "classificacao_imc": metricas["classificacao_imc"],
        "percentual_gordura": metricas["percentual_gordura"],
        "classificacao_gordura": metricas["classificacao_gordura"],
        "periodicidade": periodicidade,
        "url_foto": url_foto,
        "observacoes": observacoes,
        "data_registro": agora_texto(),
    }
    _historico().document(historico_id).set(registro)

    _preencher_linha_de_base(user_id, peso_valido, metricas["percentual_gordura"])
    return registro


def _preencher_linha_de_base(user_id, peso, gordura):
    """Metas criadas antes da primeira medição recebem o primeiro valor como ponto de partida."""
    for documento in _metas().where("user_id", "==", str(user_id)).stream():
        dados = documento.to_dict()
        if dados.get("valor_inicial") is None:
            valor = peso if dados.get("tipo") == "peso" else gordura
            _metas().document(documento.id).update({"valor_inicial": valor})


def estatisticas_gerais():
    """Total de medições e data da última medição por usuário (painel admin)."""
    total = 0
    ultimas = {}
    for documento in _historico().stream():
        dados = documento.to_dict()
        total += 1
        user_id = dados.get("user_id")
        data = dados.get("data_registro", "")
        if data > ultimas.get(user_id, ""):
            ultimas[user_id] = data
    return {"total_medicoes": total, "ultima_por_usuario": ultimas}


# METAS -------------------------------------------------------------

def listar_metas(user_id):
    registros = [d.to_dict() for d in _metas().where("user_id", "==", str(user_id)).stream()]
    return sorted(registros, key=lambda m: m.get("data_criacao", ""))


def criar_meta(user_id, titulo, tipo, valor_alvo, prazo=""):
    titulo = (titulo or "").strip()
    if not titulo or len(titulo) > 80:
        raise ValueError("Informe um título com até 80 caracteres.")
    if tipo not in TIPOS_META_VALIDOS:
        raise ValueError("Selecione o tipo da meta.")

    faixa = saude_service.LIMITES_PESO_META if tipo == "peso" else saude_service.LIMITES_GORDURA_META
    alvo = saude_service.ler_numero(valor_alvo, "Valor alvo", *faixa)

    prazo = (prazo or "").strip() or None
    if prazo:
        try:
            datetime.strptime(prazo, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Informe um prazo válido.")

    ultima = ultima_medicao(user_id)
    valor_inicial = None
    if ultima:
        valor_inicial = ultima["peso"] if tipo == "peso" else ultima["percentual_gordura"]

    meta_id = f"meta_{uuid.uuid4().hex[:8]}"
    registro = {
        "meta_id": meta_id,
        "user_id": str(user_id),
        "titulo": titulo,
        "tipo": tipo,
        "valor_alvo": alvo,
        "valor_inicial": valor_inicial,
        "prazo": prazo,
        "concluida": False,
        "data_criacao": agora_texto(),
    }
    _metas().document(meta_id).set(registro)
    return registro


def _meta_do_usuario(user_id, meta_id):
    documento = _metas().document(meta_id).get()
    if not documento.exists or documento.to_dict().get("user_id") != str(user_id):
        raise LookupError("Meta não encontrada.")
    return documento


def alternar_concluida(user_id, meta_id):
    documento = _meta_do_usuario(user_id, meta_id)
    nova_situacao = not bool(documento.to_dict().get("concluida"))
    _metas().document(meta_id).update({"concluida": nova_situacao})
    return nova_situacao


def excluir_meta(user_id, meta_id):
    _meta_do_usuario(user_id, meta_id)
    _metas().document(meta_id).delete()


# PAINEL ------------------------------------------------------------

def _valor_da_meta(meta, medicao):
    if medicao is None:
        return None
    return medicao["peso"] if meta["tipo"] == "peso" else medicao["percentual_gordura"]


def montar_painel(usuario):
    user_id = usuario["user_id"]
    medicoes = listar_medicoes(user_id)
    ultima = medicoes[-1] if medicoes else None

    metas = []
    for meta in listar_metas(user_id):
        valor_atual = _valor_da_meta(meta, ultima)
        progresso, atingida = saude_service.avaliar_meta(meta, valor_atual)
        metas.append({
            **meta,
            "progresso": round(progresso),
            "valor_atual": valor_atual,
            "atingida": atingida,
            "unidade": "kg" if meta["tipo"] == "peso" else "%",
        })

    medicoes_formatadas = [
        {
            **m,
            "data_formatada": _formatar_data(m.get("data_registro")),
            "periodicidade_label": PERIODICIDADES_VALIDAS.get(m.get("periodicidade"), ""),
        }
        for m in medicoes
    ]

    grafico = {
        "medicoes": [
            {
                "rotulo": m["data_formatada"],
                "periodicidade": m["periodicidade"],
                "peso": m["peso"],
                "gordura": m["percentual_gordura"],
            }
            for m in medicoes_formatadas
        ],
        "metas": [
            {"titulo": m["titulo"], "tipo": m["tipo"], "valor": m["valor_alvo"]}
            for m in metas
            if not m.get("concluida")
        ],
    }

    return {
        "medicoes": medicoes_formatadas,
        "medicoes_recentes_primeiro": list(reversed(medicoes_formatadas)),
        "ultima": ultima,
        "metas": metas,
        "grafico": grafico,
    }
