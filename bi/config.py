"""Caminhos, constantes e parâmetros de fonte. Único lugar com valor mágico."""
from __future__ import annotations

import os
from datetime import timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------- caminhos
RAIZ = Path(os.environ.get("BI_RAIZ", Path(__file__).resolve().parent.parent))

FONTES = RAIZ / "fontes"
DADOS = RAIZ / "dados"
BRUTO = DADOS / "bruto" / "sofascore"
CANONICO = DADOS / "canonico"
DERIVADO = DADOS / "derivado"

EXCEL_HISTORICO = Path(
    os.environ.get("BI_EXCEL", FONTES / "Histórico Campeonato Brasileiro.xlsx")
)
DE_PARA_CLUBES = FONTES / "de_para_clubes.csv"

# A planilha histórica do Pedro, no Google Drive: tem a Série C desde 1981 e a
# Série D desde 2009, que o Excel do repositório não cobre. Ela é editada à mão
# e o runner da nuvem não a alcança, então quem a lê é
# `ferramentas/historico/extrair_planilha.py`, na máquina dele; o que o banco lê
# são os dois extratos versionados abaixo. Nunca gravar nela por fora do Excel.
PLANILHA_HISTORICA = Path(os.environ.get(
    "BI_PLANILHA",
    Path.home() / "Meu Drive (pedro@pqdata.com.br)" / "Podcast45"
    / "Novo BI Brasileirão" / "Campeonato Brasileiro - Histórico.xlsx",
))
JOGOS_C_D = FONTES / "jogos_c_d.csv"
CLUBES_NOVOS = FONTES / "clubes_novos.csv"

# Jogos coletados da edição corrente, um arquivo por série/ano.
def caminho_jogos_corrente(serie: str, ano: int) -> Path:
    return DADOS / "corrente" / f"jogos_{serie}{ano}.csv"


def garantir_pastas() -> None:
    for p in (BRUTO, CANONICO, DERIVADO, DADOS / "corrente"):
        p.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- domínio
FUSO = timezone(timedelta(hours=-3))  # America/Sao_Paulo, sem horário de verão

# O BI trabalha só com a era dos pontos corridos com 20 clubes.
# A camada canônica guarda desde 1937; as derivadas começam aqui.
ANO_INICIO_BI = 2006
FASE_UNICA = "Única"
RODADAS = 38
CLUBES_POR_SERIE = 20

SERIES = ("A", "B")

# Dimensões de variação das tabelas derivadas (colunas, não tabelas).
ORDENS = ("rodada", "data")
CRITERIOS = ("ST", "CT")  # ST = sem tapetão, CT = com tapetão
LOCAIS = ("todos", "casa", "fora")

# Critérios de desempate, nesta ordem. O último é a ordem alfabética do nome
# do clube — determinístico e documentado no site (docs/decisoes.md).
DESEMPATE = ("pts", "v", "sg_ac", "gp_ac", "equipe")

# Desempates que a base não tem como calcular. Depois de gols pró, a CBF decide
# por confronto direto, cartões e sorteio — e nada disso está nos dados. O motor
# cai então na ordem alfabética, que é determinística e, quando a competição
# usou um desses critérios, errada.
#
# Cada regra aqui é um resultado oficial declarado como fato, e não um cálculo.
# Ela vale num ponto só: a tabela cheia da edição nomeada, na etapa nomeada, com
# os dois clubes tendo disputado todos os jogos dela (`etapa` é ao mesmo tempo a
# rodada e o número de jogos exigido, o que exclui recorte por mando, por
# intervalo de rodadas e por últimos N). Precisa também de empate absoluto nos
# critérios calculáveis, e troca de lugar apenas o par — nenhuma outra linha se
# move. Em todo o resto segue valendo a ordem alfabética, porque fora da tabela
# final não existe critério oficial a que apelar.
#
# Espelhada em site/public/js/motor.js: os dois motores têm de ordenar igual.
DESEMPATE_DECLARADO = (
    {
        "ano": 2026, "serie": "A", "etapa": RODADAS,
        "frente": "MIRASSOL (SP)", "atras": "GRÊMIO (RS)",
        "motivo": "cartões amarelos, 96 do Mirassol contra 97 do Grêmio",
        "fonte": "classificação final da Série A de 2026",
    },
)

# Estados de um jogo.
STATUS_REALIZADO = "realizado"
STATUS_AGENDADO = "agendado"
STATUS_ADIADO = "adiado"
STATUS_CANCELADO = "cancelado"
# Jogo que a competição deu por encerrado sem ser disputado e sem placar
# atribuído: gera etapa, não conta como jogo, não altera acumulados.
# Caso conhecido: 2016, Série A, rodada 38, Chapecoense x Atlético-MG.
STATUS_NAO_REALIZADO = "nao_realizado"

# ---------------------------------------------------------------- sofascore
SOFASCORE_BASE = "https://api.sofascore.com/api/v1"

TORNEIOS = {"A": 325, "B": 390}

# Os torneios de que o ranking da CBF precisa e que o BI ainda não coleta. Não
# entram em TORNEIOS de propósito: o motor é feito para pontos corridos, e a
# Copa do Brasil é mata-mata. Ficam registrados aqui porque estes ids não se
# descobrem sem navegador — a API recusa o IP de casa.
TORNEIOS_RANKING = {"C": 1281, "D": 10326, "CDB": 373}

# Cache de ids de temporada já conferidos. Ano ausente cai em descobrir_temporada().
TEMPORADAS = {
    ("A", 2026): 87678,
    ("B", 2026): 89840,
    ("A", 2025): 72034,
    ("B", 2025): 72603,
    ("C", 2026): 90642,
    ("D", 2026): 92447,
    ("CDB", 2026): 89353,
}

# A API rejeita cliente que não tenha assinatura TLS de navegador (403 seco em
# requests, curl e qualquer combinação de cabeçalhos). curl_cffi resolve.
IMPERSONACAO = os.environ.get("BI_IMPERSONACAO", "chrome")
PAUSA_ENTRE_REQUISICOES = float(os.environ.get("BI_PAUSA", "0.4"))
