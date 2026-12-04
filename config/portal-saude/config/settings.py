"""Configurações centrais do Portal Saúde & Bem-Estar.

Valores sensíveis (SECRET_KEY, credenciais do Firebase) vêm de variáveis de
ambiente, carregadas a partir do arquivo .env em app.py.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Segurança e sessão
SECRET_KEY = os.getenv("SECRET_KEY")
SESSAO_MINUTOS = 30
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"

# Uploads: as fotos ficam em static/uploads/evolucao/<user_id>/<historico_id>.<ext>
# Por isso a pasta precisa estar dentro de static/ para ser servida pelo Flask.
UPLOAD_BASE_DIR = BASE_DIR / "static" / "uploads" / "evolucao"
EXTENSOES_PERMITIDAS = ("png", "jpg", "jpeg", "webp")
TAMANHO_MAX_UPLOAD = 5 * 1024 * 1024  # 5 MB

# Coleções de nível raiz no Firestore (relacionadas pelo campo user_id)
COLECAO_USUARIOS = "usuarios"
COLECAO_HISTORICO = "historico_medidas"
COLECAO_METAS = "metas"

# Dados legados (migração única, caso a coleção esteja vazia)
ARQUIVO_LEGADO_JSON = BASE_DIR / "data" / "database.json"

AVATAR_PADRAO = "images/default_avatar.png"

PERIODICIDADES = [
    ("diario", "Diário"),
    ("semanal", "Semanal"),
    ("quinzenal", "Quinzenal"),
    ("mensal", "Mensal"),
]

TIPOS_META = [
    ("gordura", "Percentual de gordura (%)"),
    ("peso", "Peso (kg)"),
]
