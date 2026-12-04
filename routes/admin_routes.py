"""Painel administrativo: indicadores e gestão de usuários (@admin_required)."""
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from services import auth_service, saude_service, tracking_service
from services.auth_service import ROLES, usuario_publico
from utils.decorators import admin_required

bp = Blueprint("admin", __name__)


def _valores_usuario(usuario):
    return {
        "nome": usuario.get("nome") or "",
        "email": usuario.get("email") or "",
        "idade": "" if usuario.get("idade") is None else str(usuario["idade"]),
        "sexo": "" if usuario.get("sexo") is None else str(usuario["sexo"]),
        "altura": "" if usuario.get("altura") is None else str(usuario["altura"]),
        "role": usuario.get("role", "user"),
    }


def _valores_formulario():
    return {
        "nome": request.form.get("nome", "").strip(),
        "email": request.form.get("email", "").strip().lower(),
        "idade": request.form.get("idade", "").strip(),
        "sexo": request.form.get("sexo", "").strip(),
        "altura": request.form.get("altura", "").strip(),
        "role": request.form.get("role", "user"),
    }


@bp.route("/admin")
@bp.route("/admin/dashboard")
@admin_required
def dashboard():
    termo = request.args.get("q", "").strip().lower()
    agora = datetime.now()
    limite_novos = (agora - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    limite_recente = (agora - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")

    usuarios = auth_service.listar_usuarios()
    estatisticas = tracking_service.estatisticas_gerais()
    ultimas = estatisticas["ultima_por_usuario"]

    ativos = [u for u in usuarios if u["ativo"]]
    alertas = [
        u for u in ativos
        if not (ultimas.get(u["user_id"]) and ultimas[u["user_id"]] >= limite_recente)
    ]

    filtrados = [
        {**usuario_publico(u), "ultima_medicao": ultimas.get(u["user_id"])}
        for u in usuarios
        if not termo or termo in (u.get("nome") or "").lower() or termo in (u.get("email") or "").lower()
    ]

    return render_template(
        "admin_dashboard.html",
        usuarios=filtrados,
        termo=termo,
        total=len(usuarios),
        ativos=len(ativos),
        administradores=sum(1 for u in ativos if u["role"] == "admin"),
        novos_cadastros=sum(1 for u in usuarios if (u.get("data_cadastro") or "") >= limite_novos),
        alertas=len(alertas),
        total_medicoes=estatisticas["total_medicoes"],
        usuario_atual_id=auth_service.usuario_atual()["user_id"],
    )


@bp.route("/admin/usuario/novo", methods=["GET", "POST"])
@admin_required
def novo_usuario():
    if request.method == "GET":
        return render_template(
            "admin_usuario.html", modo="novo", usuario=None, valores={"role": "user"}, erro=None
        )

    valores = _valores_formulario()
    senha = request.form.get("senha", "")

    erro = auth_service.validar_dados_pessoais(
        valores["nome"], valores["email"], senha=senha, exigir_senha=True,
        idade=valores["idade"], sexo=valores["sexo"], altura=valores["altura"],
    )
    if not erro and valores["role"] not in ROLES:
        erro = "Selecione uma função válida."
    if not erro and auth_service.buscar_por_email(valores["email"]):
        erro = "E-mail já cadastrado."

    if erro:
        return render_template(
            "admin_usuario.html", modo="novo", usuario=None, valores=valores, erro=erro
        ), 400

    idade, sexo, altura = saude_service.ler_biometria(
        valores["idade"], valores["sexo"], valores["altura"]
    )
    auth_service.criar_usuario(
        valores["nome"], valores["email"], senha, role=valores["role"],
        idade=idade, sexo=sexo, altura=altura,
    )
    flash("Usuário criado.", "success")
    return redirect(url_for("admin.dashboard"))


@bp.route("/admin/usuario/<user_id>", methods=["GET", "POST"])
@admin_required
def ver_usuario(user_id):
    alvo = auth_service.buscar_usuario(user_id, incluir_inativos=True)
    if not alvo:
        abort(404)
    atual = auth_service.usuario_atual()

    if request.method == "POST":
        valores = _valores_formulario()
        senha = request.form.get("senha", "")

        erro = auth_service.validar_dados_pessoais(
            valores["nome"], valores["email"], senha=senha,
            idade=valores["idade"], sexo=valores["sexo"], altura=valores["altura"],
        )
        if not erro and valores["role"] not in ROLES:
            erro = "Selecione uma função válida."
        if not erro and user_id == atual["user_id"] and valores["role"] != "admin":
            erro = "Você não pode remover sua própria função administrativa."
        if not erro and auth_service.buscar_por_email(valores["email"], ignorar_id=user_id):
            erro = "E-mail já cadastrado."

        if erro:
            return render_template(
                "admin_usuario.html", modo="editar", usuario=alvo, valores=valores, erro=erro
            ), 400

        idade, sexo, altura = saude_service.ler_biometria(
            valores["idade"], valores["sexo"], valores["altura"]
        )
        campos = {
            "nome": valores["nome"],
            "email": valores["email"],
            "idade": idade,
            "sexo": sexo,
            "altura": altura,
            "role": valores["role"],
        }
        if senha:
            campos["senha_hash"] = auth_service.gerar_hash(senha)

        auth_service.atualizar_usuario(user_id, **campos)
        if user_id == atual["user_id"]:
            session["nome"] = valores["nome"]
            session["email"] = valores["email"]
            session["role"] = valores["role"]

        flash("Dados do usuário atualizados.", "success")
        return redirect(url_for("admin.dashboard"))

    medicoes = tracking_service.listar_medicoes(user_id)
    return render_template(
        "admin_usuario.html",
        modo="editar",
        usuario=alvo,
        valores=_valores_usuario(alvo),
        erro=None,
        total_medicoes=len(medicoes),
        ultima_medicao=medicoes[-1] if medicoes else None,
    )


@bp.route("/admin/usuario/<user_id>/status", methods=["POST"])
@admin_required
def alterar_status(user_id):
    if not auth_service.buscar_usuario(user_id, incluir_inativos=True):
        abort(404)

    ativo = request.form.get("ativo") == "true"
    if user_id == auth_service.usuario_atual()["user_id"] and not ativo:
        flash("Você não pode desativar sua própria conta.", "error")
        return redirect(url_for("admin.dashboard"))

    auth_service.atualizar_usuario(user_id, ativo=ativo)
    flash("Conta atualizada.", "success")
    return redirect(url_for("admin.dashboard"))


@bp.route("/admin/usuario/<user_id>/funcao", methods=["POST"])
@admin_required
def alterar_funcao(user_id):
    funcao = request.form.get("role")
    if funcao not in ROLES:
        abort(400)
    if not auth_service.buscar_usuario(user_id, incluir_inativos=True):
        abort(404)

    atual = auth_service.usuario_atual()
    if user_id == atual["user_id"] and funcao != "admin":
        flash("Você não pode remover sua própria função administrativa.", "error")
        return redirect(url_for("admin.dashboard"))

    auth_service.atualizar_usuario(user_id, role=funcao)
    if user_id == atual["user_id"]:
        session["role"] = funcao
    flash("Função atualizada.", "success")
    return redirect(url_for("admin.dashboard"))
