# -*- coding: utf-8 -*-
"""O Ranking Nacional de Clubes da CBF: a convenção de pontos e a soma.

Fonte: "Convenção de Pontos do Ranking Nacional de Clubes", CBF, Rev. 080 de
23/12/2025 — `ferramentas/ranking/` guarda o PDF de onde estes números saíram.
A Wikipédia reproduz as mesmas tabelas, mas com pelo menos um erro de
digitação (428 onde o oficial diz 424), então a convenção é que vale.

O ranking de um ano olha os cinco anos anteriores, com peso decrescente, e
soma três coisas: a posição final em cada Série do Brasileirão, a posição final
na Série C e na Série D, e a fase alcançada na Copa do Brasil. Nada mais.

Este módulo é só a conta. Quem junta os dados de entrada é
`ferramentas/ranking/`, e o resultado versionado está em `dados/ranking/`.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

# ---------------------------------------------------------------- Tabela 1 ---
# Brasileirão. O 1º leva a pontuação cheia da série; o 2º leva 80%, o 3º 75%, o
# 4º 70%, e do 5º em diante cai um ponto percentual por posição, até 51% no
# 23º. Do 24º em diante repete o 23º — o que importa para a Série D, que tem
# mais de sessenta clubes.
BASE_SERIE = {"A": 800, "B": 400, "C": 200, "D": 100}
FRACAO_FIXA = {1: 1.00, 2: 0.80, 3: 0.75, 4: 0.70}
ULTIMA_POSICAO_QUE_CAI = 23


def fracao(posicao: int) -> float:
    if posicao in FRACAO_FIXA:
        return FRACAO_FIXA[posicao]
    return 0.70 - 0.01 * (min(posicao, ULTIMA_POSICAO_QUE_CAI) - 4)


def pontos_brasileirao(serie: str, posicao: int) -> int:
    """Pontos de uma campanha de Série A, B, C ou D pela posição final."""
    if serie not in BASE_SERIE:
        raise ValueError(f"série fora da convenção: {serie!r}")
    if posicao < 1:
        raise ValueError(f"posição inválida: {posicao!r}")
    return round(BASE_SERIE[serie] * fracao(posicao))


# ---------------------------------------------------------------- Tabela 2 ---
# Copa do Brasil, por fase alcançada. A competição mudou de formato várias
# vezes, e a convenção acompanha: a coluna de 2021 a 2025 tem sete fases, e a
# de 2026 em diante tem nove, com as iniciais valendo outra coisa.
COPA_DE_2026 = {"campeao": 600, "vice": 480, "semi": 450, "quartas": 400,
                "oitavas": 300, "f5": 200, "f4": 100, "f3": 50, "f2": 25,
                "f1": 10}
COPA_2021_2025 = {"campeao": 600, "vice": 480, "semi": 450, "quartas": 400,
                  "oitavas": 200, "f3": 100, "f2": 50, "f1": 25}
# As duas de baixo são as colunas da **Rev. 050 de 01/03/21**, que a CBF
# publicou junto com o ranking de 2023 e que a revisão atual não repete: a
# coluna 1 vale de 2017 a 2020 e a coluna 2 "de 2013 a 2016 e a partir de
# 2021". As observações j), k) e l) de lá explicam a troca — em 2017 a Copa do
# Brasil passou a ter oito fases e a primeira caiu para 15 pontos; em 2021
# voltou a sete e a primeira voltou a 25.
COPA_2017_2020 = {"campeao": 600, "vice": 480, "semi": 450, "quartas": 400,
                  "oitavas": 200, "f4": 100, "f3": 50, "f2": 25, "f1": 15}
COPA_ATE_2016 = {"campeao": 600, "vice": 480, "semi": 450, "quartas": 400,
                 "oitavas": 200, "f3": 100, "f2": 50, "f1": 25}
# Observação i) da Rev. 050: de 2013 a 2015 a Copa do Brasil teve uma fase
# preliminar (Acre x Espírito Santo), e quem foi eliminado nela ganhou 10
# pontos. Não é a primeira fase, que vale 25 — são duas coisas diferentes, e
# por isso a fase preliminar tem rótulo próprio e fica fora da tabela: em ano
# que não teve preliminar, ela não vale nada e tem de aparecer como erro.
ANOS_COM_PRELIMINAR_DA_COPA = (2013, 2014, 2015)
PONTOS_PRELIMINAR_DA_COPA = 10


def tabela_da_copa(ano: int) -> dict[str, int]:
    if ano >= 2026:
        return COPA_DE_2026
    if ano >= 2021:
        return COPA_2021_2025
    if ano >= 2017:
        return COPA_2017_2020
    return COPA_ATE_2016


def fases_iniciais(fases) -> list[str]:
    """As fases anteriores às oitavas, da mais funda para a mais rasa."""
    return sorted((f for f in fases if re.fullmatch(r"f\d+", f)),
                  key=lambda f: int(f[1:]), reverse=True)


def referencia_alinhada(ano: int, chave: str, fases_da_edicao) -> str:
    """A referência da convenção que uma fase inicial leva.

    A convenção numera as fases iniciais a partir do começo, e em cada era o
    número delas é o da própria competição: três de 2013 a 2016 e de 2021 a
    2025, quatro de 2017 a 2020, cinco em 2026. Numa edição com menos fases
    iniciais do que a era documenta, são as referências **de baixo** que ficam
    vazias — as de cima, encostadas nas oitavas, continuam valendo. As edições
    de 64 clubes (1999 a 2012) têm duas fases antes das oitavas, e elas valem
    100 e 50; não 25 e 50.

    Quem diz isso é a aritmética dos rankings publicados: no de 2013, que só
    olha edições de 64 clubes, as dez divergências do top 20 — de 25 a 450
    pontos — somem todas, exatas, com esse alinhamento. No de 2016, as quatro.
    E alinhar pelo fim reproduz as quatro colunas que a convenção documenta,
    sem mexer em nenhuma delas.
    """
    da_tabela = fases_iniciais(tabela_da_copa(ano))
    da_edicao = fases_iniciais(fases_da_edicao)
    if (chave not in da_edicao or len(da_edicao) >= len(da_tabela)):
        return chave
    return da_tabela[da_edicao.index(chave)]


# ---------------------------------------------------------------- Tabela 3 ---
# Pesos. Só os cinco últimos anos contam.
PESO_MAIOR = 5
ANOS_QUE_CONTAM = 5


def peso(ano_do_ranking: int, ano_da_edicao: int) -> int:
    """O peso de uma edição no ranking de um ano.

    O ranking publicado para o ano N usa as competições de N-1 (peso 5) a N-5
    (peso 1): o RNC de 2026 vai de 2025 a 2021.
    """
    atraso = ano_do_ranking - 1 - ano_da_edicao
    if 0 <= atraso < ANOS_QUE_CONTAM:
        return PESO_MAIOR - atraso
    return 0


def anos_que_pesam(ano_do_ranking: int) -> range:
    return range(ano_do_ranking - ANOS_QUE_CONTAM, ano_do_ranking)


# ------------------------------------------------------------- Observações ---
# Observação h) da convenção: em 2020 e 2021, e só neles, os quatro clubes
# eliminados na fase preliminar da Série D ganham 10 pontos.
ANOS_COM_PRELIMINAR_DA_D = (2020, 2021)
PONTOS_PRELIMINAR_DA_D = 10

# Os dois bônus da Tabela 3. A revisão atual da convenção não os traz — eles
# morreram em 2016 e ela só documenta o que ainda vale —, mas a **Rev. 050 de
# 01/03/21**, que a CBF publicou junto com o ranking de 2023, os registra assim,
# palavra por palavra:
#
#   "Para os clubes da Copa Libertadores (não participantes da Copa do Brasil)
#    - até 2012 .................................................. 400 pontos"
#   "Para o clube campeão da Copa Sul-Americana (não participante da Copa do
#    Brasil) - até 2016 .......................................... 280 pontos"
#
# O primeiro foi deduzido do próprio recálculo antes de a revisão aparecer, e a
# aritmética batia exata: para cada clube do top 20, a diferença entre o
# publicado e a reconstrução era 400 × a soma dos pesos dos anos em que ele
# esteve na Libertadores e fora da Copa do Brasil. Corinthians e Internacional
# no ranking de 2013 estavam fora das edições de 2010, 2011 e 2012 (pesos 3, 4
# e 5): 400 × 12 = 4.800, que é a diferença dos dois.
#
# O segundo explicou o único buraco que sobrava de 2014 a 2018: o São Paulo,
# campeão da Sul-Americana de 2012, não disputou a Copa do Brasil de 2013 e
# recebeu 280 pontos por isso. É o único caso da série inteira — o
# Internacional, campeão de 2008, jogou a Copa do Brasil nos dois anos
# seguintes, e a Chapecoense, campeã de 2016, está fora do alcance da regra.
ANOS_DA_ISENCAO = range(2001, 2013)
PONTOS_DE_QUEM_FOI_A_LIBERTADORES = COPA_2021_2025["quartas"]
FASE_DA_ISENCAO = "libertadores"

ANOS_DO_BONUS_DA_SULAMERICANA = range(2001, 2017)
PONTOS_DO_CAMPEAO_DA_SULAMERICANA = 280
FASE_DA_SULAMERICANA = "sulamericana"


def pontos_sem_copa_por_libertadores(ano: int) -> int:
    """Os pontos de copa de quem ficou fora dela por causa da Libertadores."""
    return PONTOS_DE_QUEM_FOI_A_LIBERTADORES if ano in ANOS_DA_ISENCAO else 0


def pontos_do_campeao_da_sulamericana(ano: int) -> int:
    """Os pontos de copa do campeão da Sul-Americana que não a disputou."""
    return (PONTOS_DO_CAMPEAO_DA_SULAMERICANA
            if ano in ANOS_DO_BONUS_DA_SULAMERICANA else 0)


# O RNC só passou a ter este formato — cinco anos, pesos 5 a 1 — em 2003. O
# ranking de 2012, o primeiro que a CBF publicou com todos os clubes, ainda era
# o acumulado de 2003 a 2012; reconstruir ano anterior a 2003 não faz sentido.
PRIMEIRO_ANO_DO_RANKING = 2003


# ------------------------------------------------------------------- Fases ---
# A ordem importa: "Vice-campeão" também contém "campeão", e a primeira regra
# que casar é a que vale.
FASES = (
    (r"vice", "vice"),
    (r"campe[aã]o", "campeao"),
    (r"semifina", "semi"),
    (r"quartas", "quartas"),
    (r"oitavas", "oitavas"),
    (r"quinta fase", "f5"),
    (r"quarta fase", "f4"),
    (r"terceira fase", "f3"),
    (r"segunda fase", "f2"),
    (r"primeira fase", "f1"),
    (r"preliminar", "preliminar"),
)


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "")
                   if unicodedata.category(c) != "Mn")


def fase(rotulo: str) -> str:
    """O rótulo da fonte reduzido à chave da tabela de pontos.

    "Eliminados nas oitavas de final" e "Campeão e classificado para a Copa
    Libertadores de 2026" dizem o mesmo que `oitavas` e `campeao`: o rótulo
    muda de ano para ano, a fase não.
    """
    texto = sem_acento(rotulo).lower()
    for padrao, chave in FASES:
        if re.search(padrao, texto):
            return chave
    return ""


def pontos_da_copa(ano: int, rotulo_ou_fase: str,
                   fases_da_edicao=()) -> int | None:
    """Os pontos de uma campanha de Copa do Brasil.

    `fases_da_edicao` são as fases que aquela edição teve — dado da edição, não
    da convenção, e é o que permite alinhar as fases iniciais pelo fim (ver
    `referencia_alinhada`). Sem ele, cada rótulo vale o que a tabela da era diz.
    """
    # Os dois bônus da Tabela 3 entram por aqui, e não como fase: nenhum dos
    # dois clubes jogou a competição, e fingir uma fase esconderia isso.
    if rotulo_ou_fase == FASE_DA_ISENCAO:
        return pontos_sem_copa_por_libertadores(ano)
    if rotulo_ou_fase == FASE_DA_SULAMERICANA:
        return pontos_do_campeao_da_sulamericana(ano)
    chave = rotulo_ou_fase if rotulo_ou_fase in tabela_da_copa(ano) \
        else fase(rotulo_ou_fase)
    if chave == "preliminar":
        return (PONTOS_PRELIMINAR_DA_COPA
                if ano in ANOS_COM_PRELIMINAR_DA_COPA else None)
    if fases_da_edicao:
        chave = referencia_alinhada(ano, chave, fases_da_edicao)
    return tabela_da_copa(ano).get(chave)


# ---------------------------------------------------------------- A campanha -
@dataclass(frozen=True)
class Campanha:
    """Uma participação pontuável: um clube, num ano, numa competição."""
    clube: str
    ano: int
    competicao: str          # "A", "B", "C", "D" ou "CDB"
    posicao: int | None = None   # Brasileirão
    fase: str = ""               # Copa do Brasil

    def pontos(self) -> int:
        if self.competicao == "CDB":
            valor = pontos_da_copa(self.ano, self.fase)
            if valor is None:
                raise ValueError(
                    f"fase sem pontuação: {self.ano} {self.fase!r}")
            return valor
        if (self.competicao == "D" and self.ano in ANOS_COM_PRELIMINAR_DA_D
                and fase(self.fase) == "preliminar"):
            return PONTOS_PRELIMINAR_DA_D
        if self.posicao is None:
            raise ValueError(f"campanha de {self.competicao} sem posição")
        return pontos_brasileirao(self.competicao, self.posicao)


def ranking(campanhas, ano_do_ranking: int) -> list[tuple[int, str, int]]:
    """(posição, clube, pontos) do ranking de um ano, do primeiro ao último.

    Empate em pontos divide a colocação, como a CBF publica: em 2018 Palmeiras
    e Cruzeiro terminaram juntos no 1º lugar e o Grêmio ficou com o 3º.
    """
    total: Counter[str] = Counter()
    for campanha in campanhas:
        p = peso(ano_do_ranking, campanha.ano)
        if p:
            total[campanha.clube] += campanha.pontos() * p

    saida, posicao = [], 0
    anteriores = None
    for n, (clube, pontos) in enumerate(
            sorted(total.items(), key=lambda kv: (-kv[1], kv[0])), start=1):
        if pontos != anteriores:
            posicao, anteriores = n, pontos
        saida.append((posicao, clube, pontos))
    return saida
