"""Rotas públicas: início, sobre e calculadora rápida (sem persistência)."""
from flask import Blueprint, render_template, request

from services import saude_service

bp = Blueprint("public", __name__)


@bp.route("/")
def index():
    return render_template("index.html", resultado=None, valores={}, erro=None)


@bp.route("/sobre")
def sobre():
    return render_template("sobre.html")


@bp.route("/calcular", methods=["POST"])
def calcular():
    """Calcula IMC e % de gordura na tela. Nada é gravado no Firestore."""
    valores = {
        "peso": request.form.get("peso", ""),
        "altura": request.form.get("altura", ""),
        "idade": request.form.get("idade", ""),
        "sexo": request.form.get("sexo", ""),
    }

    try:
        peso = saude_service.ler_numero(valores["peso"], "Peso", *saude_service.LIMITES_PESO)
        idade, sexo, altura = saude_service.ler_biometria(
            valores["idade"], valores["sexo"], valores["altura"]
        )
    except ValueError as erro:
        return render_template("index.html", resultado=None, valores=valores, erro=str(erro)), 400

    resultado = saude_service.calcular_metricas(peso, altura, idade, sexo)
    return render_template("index.html", resultado=resultado, valores=valores, erro=None)
