"""Decoradores de proteção de rotas.

- @login_required: sem sessão ativa -> HTTP 401 com a tela de login.
- @admin_required: sessão válida, mas sem função 'admin' -> HTTP 403.
"""
from functools import wraps

from flask import render_template

from services.auth_service import usuario_atual


def login_required(funcao):
    @wraps(funcao)
    def verificar(*args, **kwargs):
        if usuario_atual() is None:
            return render_template(
                "login.html",
                erro=None,
                aviso="Acesso restrito: faça login para acessar seu painel.",
                email="",
            ), 401
        return funcao(*args, **kwargs)
    return verificar


def admin_required(funcao):
    @wraps(funcao)
    @login_required
    def verificar(*args, **kwargs):
        if usuario_atual().get("role") != "admin":
            return render_template(
                "error.html",
                codigo=403,
                titulo="Acesso negado",
                mensagem="Permissão insuficiente: esta área é restrita a administradores.",
            ), 403
        return funcao(*args, **kwargs)
    return verificar
