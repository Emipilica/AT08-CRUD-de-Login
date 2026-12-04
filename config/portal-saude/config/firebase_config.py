"""Inicialização do Firebase Admin e acesso ao Firestore.

A credencial é lida, nesta ordem:
1. FIREBASE_CREDENTIALS_JSON (conteúdo do JSON como variável de ambiente;
   usada em Render/Vercel);
2. FIREBASE_CREDENTIALS (caminho do arquivo JSON);
3. serviceAccountKey.json na raiz do projeto (uso local).
"""
import json
import os
from pathlib import Path

import firebase_admin
from firebase_admin import credentials, firestore

from config.settings import BASE_DIR

_db = None


def _inicializar_firebase():
    if firebase_admin._apps:
        return

    credencial_json = os.getenv("FIREBASE_CREDENTIALS_JSON")
    if credencial_json:
        credencial = credentials.Certificate(json.loads(credencial_json))
    else:
        caminho = Path(os.getenv("FIREBASE_CREDENTIALS", BASE_DIR / "serviceAccountKey.json"))
        if not caminho.is_absolute():
            caminho = BASE_DIR / caminho
        if not caminho.is_file():
            raise RuntimeError(
                "Credencial do Firebase não encontrada. Defina FIREBASE_CREDENTIALS_JSON "
                "ou coloque serviceAccountKey.json na raiz do projeto."
            )
        credencial = credentials.Certificate(str(caminho))

    firebase_admin.initialize_app(credencial)


def get_db():
    """Retorna o cliente do Firestore (criado uma única vez)."""
    global _db
    if _db is None:
        _inicializar_firebase()
        _db = firestore.client()
    return _db
