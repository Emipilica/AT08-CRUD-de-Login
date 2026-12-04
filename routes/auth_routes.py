"""Autenticação: cadastro, login e logout."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from services import auth_service, saude_service

bp = Blueprint("auth", __name__)


def _valores_formulario():
    return {
        "nome": request.form.get("nome", "").strip(),
        "email": request.form.get("email", "").strip().lower(),
        "idade": request.form.get("idade", "").strip(),
        "sexo": request.form.get("sexo", "").strip(),
        "altura": request.form.get("altura", "").strip(),
    }


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", erro=None, valores={})

    valores = _valores_formulario()
    senha = request.form.get("senha", "")
    confirmar = request.form.get("confirmar_senha", "")

    erro = auth_service.validar_dados_pessoais(
        valores["nome"], valores["email"], senha=senha,
        idade=valores["idade"], sexo=valores["sexo"], altura=valores["altura"],
        exigir_senha=True,
    )
    if not erro and senha != confirmar:
        erro = "As senhas não coincidem."
    if not erro and auth_service.buscar_por_email(valores["email"]):
        erro = "E-mail já cadastrado."

    if erro:
        return render_template("register.html", erro=erro, valores=valores), 400

    idade, sexo, altura = saude_service.ler_biometria(
        valores["idade"], valores["sexo"], valores["altura"]
    )
    auth_service.criar_usuario(
        valores["nome"], valores["email"], senha,
        idade=idade, sexo=sexo, altura=altura,
    )
    flash("Cadastro realizado. Faça login para continuar.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if auth_service.usuario_atual():
            return redirect(url_for("user.dashboard"))
        return render_template("login.html", erro=None, aviso=None, email="")

    email = request.form.get("email", "").strip().lower()
    senha = request.form.get("senha", "")
    usuario = auth_service.autenticar(email, senha)

    if not usuario:
        return render_template(
            "login.html", erro="E-mail ou senha incorretos.", aviso=None, email=email
        ), 401

    auth_service.iniciar_sessao(usuario, lembrar=bool(request.form.get("lembrar")))
    flash("Login realizado com sucesso.", "success")
    return redirect(url_for("user.dashboard"))


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("public.index"))
