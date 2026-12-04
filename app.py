"""Ponto de entrada do Portal Saúde & Bem-Estar (monólito Flask).

Execução local:  flask --debug run
Produção:        gunicorn app:app
"""
from dotenv import load_dotenv

# Precisa rodar antes de importar config.settings, que lê as variáveis de ambiente.
load_dotenv()

import os  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402

from flask import Flask, render_template, session  # noqa: E402
from flask_wtf.csrf import CSRFProtect  # noqa: E402

from config import settings  # noqa: E402
from config.firebase_config import get_db  # noqa: E402
from routes.admin_routes import bp as admin_bp  # noqa: E402
from routes.auth_routes import bp as auth_bp  # noqa: E402
from routes.public_routes import bp as public_bp  # noqa: E402
from routes.user_routes import bp as user_bp  # noqa: E402
from services import auth_service  # noqa: E402

csrf = CSRFProtect()


def _pagina_erro(codigo, titulo, mensagem):
    return render_template("error.html", codigo=codigo, titulo=titulo, mensagem=mensagem), codigo


def create_app():
    if not settings.SECRET_KEY:
        raise RuntimeError("Configure SECRET_KEY no arquivo .env.")

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=settings.SECRET_KEY,
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=settings.SESSAO_MINUTOS),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.COOKIE_SECURE,
        WTF_CSRF_TIME_LIMIT=3600,
        WTF_CSRF_ENABLED=os.getenv("WTF_CSRF_ENABLED", "1") == "1",
        MAX_CONTENT_LENGTH=settings.TAMANHO_MAX_UPLOAD,
    )

    csrf.init_app(app)

    for bp in (public_bp, auth_bp, user_bp, admin_bp):
        app.register_blueprint(bp)

    @app.context_processor
    def dados_globais():
        return {
            "usuario_logado": auth_service.usuario_publico(auth_service.usuario_atual()),
            "ano_atual": datetime.now().year,
        }

    @app.after_request
    def impedir_cache_privado(resposta):
        if session.get("user_id"):
            resposta.headers["Cache-Control"] = "no-store"
        return resposta

    @app.route("/favicon.ico")
    def favicon():
        return app.send_static_file("icons/favicon.ico")

    @app.errorhandler(401)
    def nao_autorizado(_erro):
        return _pagina_erro(401, "Não autorizado", "Entre na sua conta para acessar esta página.")

    @app.errorhandler(403)
    def acesso_negado(_erro):
        return _pagina_erro(403, "Acesso negado", "Você não tem permissão para acessar esta página.")

    @app.errorhandler(404)
    def pagina_nao_encontrada(_erro):
        return _pagina_erro(404, "Página não encontrada", "A página solicitada não existe.")

    @app.errorhandler(413)
    def arquivo_muito_grande(_erro):
        return _pagina_erro(413, "Arquivo muito grande", "A imagem deve ter no máximo 5 MB.")

    # Inicialização: Firestore, pasta de uploads, migração legada e administrador inicial.
    settings.UPLOAD_BASE_DIR.mkdir(parents=True, exist_ok=True)
    get_db()
    if os.getenv("MIGRAR_JSON_LEGADO", "1") == "1":
        auth_service.migrar_legado_se_necessario()
    auth_service.criar_administrador_inicial()

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")
