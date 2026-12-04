"""Rotas do usuário autenticado: painel, medições, metas e perfil."""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from config import settings
from services import auth_service, saude_service, tracking_service
from utils.decorators import login_required

bp = Blueprint("user", __name__)


def _valores_perfil(usuario):
    """Valores do formulário a partir do usuário salvo (sexo 1/0 vira texto)."""
    return {
        "nome": usuario.get("nome") or "",
        "email": usuario.get("email") or "",
        "idade": "" if usuario.get("idade") is None else str(usuario["idade"]),
        "sexo": "" if usuario.get("sexo") is None else str(usuario["sexo"]),
        "altura": "" if usuario.get("altura") is None else str(usuario["altura"]),
    }


def _renderizar_painel(usuario, erro=None, valores=None, status=200):
    painel = tracking_service.montar_painel(usuario)
    return render_template(
        "dashboard.html",
        erro=erro,
        valores=valores or {},
        periodicidades=settings.PERIODICIDADES,
        tipos_meta=settings.TIPOS_META,
        periodicidades_rotulos=dict(settings.PERIODICIDADES),
        **painel,
    ), status


@bp.route("/dashboard")
@login_required
def dashboard():
    return _renderizar_painel(auth_service.usuario_atual())


@bp.route("/historico/novo", methods=["GET", "POST"])
@login_required
def novo_historico():
    usuario = auth_service.usuario_atual()
    if request.method == "GET":
        return redirect(url_for("user.dashboard"))

    valores = {
        "peso": request.form.get("peso", ""),
        "periodicidade": request.form.get("periodicidade", ""),
        "observacoes": request.form.get("observacoes", ""),
    }
    try:
        tracking_service.registrar_medicao(
            usuario,
            valores["peso"],
            valores["periodicidade"],
            valores["observacoes"],
            request.files.get("foto"),
        )
    except ValueError as erro:
        return _renderizar_painel(usuario, erro=str(erro), valores=valores, status=400)

    flash("Medição e foto registradas com sucesso.", "success")
    return redirect(url_for("user.dashboard"))


@bp.route("/metas", methods=["POST"])
@login_required
def nova_meta():
    usuario = auth_service.usuario_atual()
    try:
        tracking_service.criar_meta(
            usuario["user_id"],
            request.form.get("titulo", ""),
            request.form.get("tipo", ""),
            request.form.get("valor_alvo", ""),
            request.form.get("prazo", ""),
        )
    except ValueError as erro:
        flash(str(erro), "error")
    else:
        flash("Meta criada com sucesso.", "success")
    return redirect(url_for("user.dashboard") + "#metas")


@bp.route("/metas/<meta_id>/concluir", methods=["POST"])
@login_required
def alternar_meta(meta_id):
    try:
        tracking_service.alternar_concluida(auth_service.usuario_atual()["user_id"], meta_id)
    except LookupError:
        abort(404)
    return redirect(url_for("user.dashboard") + "#metas")


@bp.route("/metas/<meta_id>/excluir", methods=["POST"])
@login_required
def excluir_meta(meta_id):
    try:
        tracking_service.excluir_meta(auth_service.usuario_atual()["user_id"], meta_id)
    except LookupError:
        abort(404)
    flash("Meta removida.", "success")
    return redirect(url_for("user.dashboard") + "#metas")


@bp.route("/perfil", methods=["GET", "POST"])
@bp.route("/profile", methods=["GET", "POST"])
@login_required
def perfil():
    usuario = auth_service.usuario_atual()

    if request.method == "GET":
        return render_template("profile.html", usuario=usuario, valores=_valores_perfil(usuario), erro=None)

    valores = {
        "nome": request.form.get("nome", "").strip(),
        "email": request.form.get("email", "").strip().lower(),
        "idade": request.form.get("idade", "").strip(),
        "sexo": request.form.get("sexo", "").strip(),
        "altura": request.form.get("altura", "").strip(),
    }
    senha = request.form.get("senha", "")

    erro = auth_service.validar_dados_pessoais(
        valores["nome"], valores["email"], senha=senha,
        idade=valores["idade"], sexo=valores["sexo"], altura=valores["altura"],
    )
    if not erro and auth_service.buscar_por_email(valores["email"], ignorar_id=usuario["user_id"]):
        erro = "E-mail já cadastrado."

    if erro:
        return render_template("profile.html", usuario=usuario, valores=valores, erro=erro), 400

    idade, sexo, altura = saude_service.ler_biometria(
        valores["idade"], valores["sexo"], valores["altura"]
    )
    campos = {
        "nome": valores["nome"],
        "email": valores["email"],
        "idade": idade,
        "sexo": sexo,
        "altura": altura,
    }
    if senha:
        campos["senha_hash"] = auth_service.gerar_hash(senha)

    auth_service.atualizar_usuario(usuario["user_id"], **campos)
    session["nome"] = valores["nome"]
    session["email"] = valores["email"]

    flash("Dados atualizados com sucesso.", "success")
    return redirect(url_for("user.perfil"))


@bp.route("/perfil/desativar", methods=["POST"])
@login_required
def desativar_conta():
    """Soft delete: marca a conta como inativa e encerra a sessão."""
    auth_service.atualizar_usuario(auth_service.usuario_atual()["user_id"], ativo=False)
    session.clear()
    return redirect(url_for("public.index"))
