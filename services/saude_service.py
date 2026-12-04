"""Cálculos de saúde: IMC, peso ideal, Deurenberg e progresso das metas.

Convenções:
- peso em quilogramas, altura em metros, idade em anos;
- sexo armazenado como 1 (masculino) ou 0 (feminino), como exigido pela
  fórmula de Deurenberg.
"""

LIMITES_PESO = (20.0, 300.0)
LIMITES_ALTURA = (0.5, 2.5)
LIMITES_IDADE = (1, 120)
LIMITES_GORDURA_META = (1.0, 60.0)
LIMITES_PESO_META = (20.0, 300.0)

# Valores aceitos vindos de formulário -> valor armazenado
SEXOS = {"1": 1, "masculino": 1, "0": 0, "feminino": 0}

# Faixas de percentual de gordura (limite superior exclusivo) por sexo
LIMITES_GORDURA = {
    1: [(2, "Essencial"), (6, "Atlético"), (14, "Fitness"), (25, "Aceitável")],
    0: [(10, "Essencial"), (14, "Atlético"), (21, "Fitness"), (32, "Aceitável")],
}

RECOMENDACOES = {
    "Essencial": "Essa faixa representa uma quantidade mínima de gordura corporal necessária para o funcionamento do organismo.",
    "Atlético": "A estimativa está na faixa classificada como atlética pela referência utilizada.",
    "Fitness": "A estimativa está na faixa classificada como fitness pela referência utilizada.",
    "Aceitável": "A estimativa está dentro da faixa considerada aceitável pela referência utilizada.",
    "Obesidade": "A estimativa está acima da faixa considerada aceitável. Para uma avaliação real, procure orientação profissional.",
}


def ler_numero(valor, nome, minimo, maximo):
    """Converte um valor de formulário em número (aceita vírgula) e valida a faixa."""
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"Informe um valor válido para {nome}.")

    if not minimo <= numero <= maximo:
        raise ValueError(f"{nome} deve estar entre {minimo:g} e {maximo:g}.")
    return numero


def ler_biometria(idade, sexo, altura):
    """Valida idade, sexo e altura. Retorna (idade:int, sexo:int, altura:float)."""
    idade_valida = int(ler_numero(idade, "Idade", *LIMITES_IDADE))

    sexo_valido = SEXOS.get(str(sexo).strip().lower())
    if sexo_valido is None:
        raise ValueError("Selecione o sexo.")

    altura_valida = ler_numero(altura, "Altura (m)", *LIMITES_ALTURA)
    return idade_valida, sexo_valido, altura_valida


def calcular_imc(peso, altura):
    return round(peso / altura ** 2, 2)


def classificar_imc(imc):
    """Classificação da OMS para adultos."""
    if imc < 18.5:
        return "Magreza"
    if imc < 25:
        return "Normal"
    if imc < 30:
        return "Sobrepeso"
    return "Obesidade"


def faixa_peso_ideal(altura):
    """Faixa de peso correspondente ao IMC entre 18,5 e 24,9."""
    return round(18.5 * altura ** 2, 1), round(24.9 * altura ** 2, 1)


def calcular_percentual_gordura(imc, idade, sexo):
    """Fórmula de Deurenberg: (1,20 x IMC) + (0,23 x idade) - (10,8 x sexo) - 5,4."""
    return round(1.20 * imc + 0.23 * idade - 10.8 * sexo - 5.4, 1)


def classificar_gordura(percentual, sexo):
    for limite, nome in LIMITES_GORDURA[sexo]:
        if percentual < limite:
            return nome
    return "Obesidade"


def calcular_metricas(peso, altura, idade, sexo):
    imc = calcular_imc(peso, altura)
    gordura = calcular_percentual_gordura(imc, idade, sexo)
    classificacao_gordura = classificar_gordura(gordura, sexo)
    peso_minimo, peso_maximo = faixa_peso_ideal(altura)

    return {
        "imc": imc,
        "classificacao_imc": classificar_imc(imc),
        "percentual_gordura": gordura,
        "classificacao_gordura": classificacao_gordura,
        "peso_minimo": peso_minimo,
        "peso_maximo": peso_maximo,
        "recomendacao": RECOMENDACOES[classificacao_gordura],
    }


def avaliar_meta(meta, valor_atual):
    """Retorna (progresso entre 0 e 100, meta_atingida).

    O progresso é medido a partir do valor inicial registrado quando a meta
    foi criada, até o valor alvo. Funciona para metas de redução (ex.: chegar
    a 18% de gordura) e de ganho (ex.: chegar a 70 kg).
    """
    inicial = meta.get("valor_inicial")
    if valor_atual is None or inicial is None:
        return 0.0, False

    alvo = float(meta["valor_alvo"])
    inicial = float(inicial)
    distancia_total = inicial - alvo
    if distancia_total == 0:
        return 100.0, True

    percentual = (inicial - float(valor_atual)) / distancia_total * 100
    percentual = max(0.0, min(100.0, percentual))
    return round(percentual, 1), percentual >= 100
