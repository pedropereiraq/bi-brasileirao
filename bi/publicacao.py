"""
Gera os arquivos que o site consome.

Decisão que sustenta as páginas: **o navegador recebe a lista de jogos e calcula
a tabela.** Não recebe tabelas prontas.

O motivo é o filtro. "Classificação nas rodadas 10 a 20", "nos últimos 5 jogos",
"só em casa", "entre duas datas" — isso é um número infinito de recortes, e
nenhum conjunto de tabelas pré-calculadas cobre todos. A partir dos jogos,
qualquer recorte é exato.

O custo é ter um segundo motor, em JavaScript. O preço se paga com
`testes/test_motor_navegador.py`, que gera o gabarito a partir do motor Python
— o que reproduz a matriz do Excel — e um teste em Node prova que o motor do
navegador devolve exatamente o mesmo, em toda edição, etapa e mando.

As tabelas derivadas continuam servindo às páginas históricas, que cruzam 20
edições e não caberiam no navegador.
"""
from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from . import canonico
from . import config as cfg
from . import rnc

DESTINO = cfg.RAIZ / "site" / "public" / "dados"

# Campos de um jogo, na ordem em que vão para o array. Formato posicional em vez
# de objeto: são 380 jogos por edição, e nome de campo repetido 380 vezes é puro
# peso. O motor do navegador conhece esta ordem.
CAMPOS_JOGO = ["rodada", "data", "mandante", "visitante", "gols_m", "gols_v", "status"]


def _recorte_bi(jogos: pd.DataFrame) -> pd.DataFrame:
    return jogos[
        (jogos["ano"] >= cfg.ANO_INICIO_BI)
        & (jogos["serie"].isin(cfg.SERIES))
        & (jogos["fase"] == cfg.FASE_UNICA)
    ]


ESCUDOS = cfg.RAIZ / "site" / "public" / "escudos"


def baixar_escudos(clubes: pd.DataFrame) -> dict[str, str]:
    """
    Traz os escudos para dentro do site e devolve o caminho local de cada um.

    Dois motivos, e o segundo é o que obriga. O primeiro é não depender do CDN
    da globo a cada visita. O segundo é o card: imagem de outra origem
    **contamina o canvas**, e canvas contaminado não exporta PNG — o botão de
    gerar card simplesmente não funcionaria.

    Baixa só o que falta, e falha macio: sem rede, o site cai no escudo remoto.
    Os arquivos ficam versionados, então em uso normal nada é baixado.
    """
    from curl_cffi import requests

    ESCUDOS.mkdir(parents=True, exist_ok=True)
    locais: dict[str, str] = {}
    baixados = 0

    for linha in clubes.itertuples():
        if not isinstance(linha.escudo, str) or not linha.escudo:
            continue
        extensao = ".svg" if linha.escudo.lower().endswith(".svg") else ".png"
        # O nome do arquivo sai do nome canônico, não da sigla: sigla repete.
        apelido = linha.equipe.replace(" ", "_").replace("(", "").replace(")", "")
        destino = ESCUDOS / f"{apelido}{extensao}"

        if not destino.exists():
            try:
                resposta = requests.get(linha.escudo, timeout=30, impersonate="chrome")
                if resposta.ok and resposta.content:
                    destino.write_bytes(resposta.content)
                    baixados += 1
            except Exception as e:  # noqa: BLE001 — sem rede, segue com o remoto
                print(f"  escudo de {linha.equipe} não baixou ({type(e).__name__})")

        if destino.exists():
            locais[linha.equipe] = f"/escudos/{destino.name}"

    if baixados:
        print(f"  {baixados} escudos baixados")
    return locais


def publicar_clubes(jogos: pd.DataFrame, clubes: pd.DataFrame) -> dict:
    """Só os clubes que aparecem em alguma edição do recorte."""
    presentes = set(jogos["mandante"]) | set(jogos["visitante"])
    sub = clubes[clubes["equipe"].isin(presentes)]
    locais = baixar_escudos(sub)
    return {
        linha.equipe: {
            "sigla": linha.sigla,
            # Local quando existe; o remoto fica como reserva declarada.
            "escudo": locais.get(linha.equipe)
                      or (linha.escudo if isinstance(linha.escudo, str) else None),
            "estado": linha.estado,
            "regiao": linha.regiao,
            "cidade": linha.cidade,
        }
        for linha in sub.itertuples()
    }


def publicar_edicao(jogos: pd.DataFrame) -> list[list]:
    """
    Uma edição como lista de listas, na ordem de CAMPOS_JOGO.

    Jogo não realizado com data no passado não é um jogo de ontem que ninguém
    registrou: é jogo **sem data marcada**. A federação mantém a data original
    no calendário até remarcar, e publicá-la faria o site ordenar o jogo entre
    os de julho e anunciá-lo como "a jogar" numa data que já passou.

    Ele vai para o último dia do ano da edição, que é a convenção de "ainda sem
    data": fica no fim de qualquer ordenação por data e não se confunde com
    jogo de verdade. O status continua o que era — "adiado" é o registro
    correto, e é a data que estava mentindo.
    """
    normalizados = jogos.copy()
    hoje = pd.Timestamp(datetime.date.today())
    sem_data = (normalizados["status"] != cfg.STATUS_REALIZADO) & (
        normalizados["data"] < hoje
    )
    if sem_data.any():
        normalizados.loc[sem_data, "data"] = [
            pd.Timestamp(int(ano), 12, 31)
            for ano in normalizados.loc[sem_data, "ano"]
        ]

    ordenados = normalizados.sort_values(["rodada", "data", "mandante"])
    linhas = []
    for j in ordenados.itertuples():
        linhas.append([
            int(j.rodada),
            j.data.strftime("%Y-%m-%d"),
            j.mandante,
            j.visitante,
            None if pd.isna(j.gols_m) else int(j.gols_m),
            None if pd.isna(j.gols_v) else int(j.gols_v),
            j.status,
        ])
    return linhas


def resumir_edicao(jogos: pd.DataFrame) -> dict:
    """Metadados que o seletor de edição precisa antes de baixar os jogos."""
    realizados = jogos[jogos["status"] == cfg.STATUS_REALIZADO]
    return {
        "jogos": len(jogos),
        "realizados": len(realizados),
        "rodada_atual": int(realizados["rodada"].max()) if len(realizados) else 0,
        "rodadas": int(jogos["rodada"].max()),
        "primeira_data": jogos["data"].min().strftime("%Y-%m-%d"),
        "ultima_data": realizados["data"].max().strftime("%Y-%m-%d")
        if len(realizados) else None,
        "encerrada": len(realizados) == len(jogos),
    }


# ---------------------------------------------- referências por posição
def referencias_por_posicao(jogos: pd.DataFrame) -> dict:
    """
    Quantos pontos costuma fazer quem termina em cada posição.

    É o que permite comparar uma campanha em curso com um objetivo — o ritmo de
    quem termina em 4º, o ritmo de quem escapa em 16º — em vez de com outro
    clube. A média divide por 38 e vira uma reta: não é a campanha de ninguém,
    é o ritmo que aquela posição costuma exigir.

    Entram só as edições **encerradas**. Uma em andamento não tem posição final
    e entraria na conta como se tivesse, puxando toda a régua para baixo.
    "Encerrada" aqui é o critério do histórico de pontuação: sem jogo pendente.
    O 2016 de Chapecoense x Atlético-MG conta como encerrado — o jogo não foi
    disputado, mas o campeonato terminou.

    Vai para o site pronto, e não como jogos: são 20 edições por série, e o
    navegador teria de baixar meio megabyte para calcular vinte números.
    """
    from . import derivadas, motor

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)
    chaves = list(zip(recorte["ano"].tolist(), recorte["serie"].tolist()))
    fechadas = recorte[[c in completas for c in chaves]]
    if fechadas.empty:
        return {}

    # Com tapetão e na ordem da rodada: é a tabela como ela ficou, que é a
    # mesma conta que o motor do navegador faz por padrão.
    final = motor.campanha(fechadas, ordem="rodada", criterio="CT", local="todos")
    ultima = final.groupby(["ano", "serie"])["etapa"].transform("max")
    tabela = final[final["etapa"] == ultima]

    saida = {}
    for serie, grupo in tabela.groupby("serie", observed=True):
        medias = grupo.groupby("pos")["pts"].mean().round(2)
        saida[str(serie)] = {
            "edicoes": int(grupo["ano"].nunique()),
            "ano_primeiro": int(grupo["ano"].min()),
            "ano_ultimo": int(grupo["ano"].max()),
            "rodadas": int(grupo["etapa"].max()),
            "media": {str(int(pos)): float(v) for pos, v in medias.items()},
        }
    return saida


# ------------------------------------------------- campanhas semelhantes
def campanhas_por_jogo(jogos: pd.DataFrame, criterio: str = "CT") -> dict:
    """
    A pontuação acumulada de cada campanha, jogo a jogo.

    Serve à pergunta "quem já esteve nesta situação e o que aconteceu com
    eles": 46 pontos em 27 jogos é um ponto que dezenas de campanhas já
    ocuparam, e o desfecho delas é a única resposta honesta sobre o que essa
    pontuação costuma valer.

    Vai pronto para o site pelo mesmo motivo da régua por posição: responder
    isso no navegador exigiria baixar as 21 edições da série inteira, meio
    megabyte, para depois jogar fora 95% do que veio.

    O índice é o **jogo**, não a rodada. Comparar campanhas de anos diferentes
    só faz sentido pelo n-ésimo jogo disputado: rodada não é tempo, e um jogo
    adiado deslocaria a comparação inteira.

    `pos_fim` é `None` na edição em andamento. Ela entra no arquivo porque é
    dela que sai o ponto de partida — a situação de hoje de um clube —, mas não
    pode entrar na resposta: uma campanha sem desfecho não conta o que
    aconteceu com ela.
    """
    from . import derivadas, motor

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)
    tabela = motor.campanha(recorte, ordem="data", criterio=criterio,
                            local="todos")

    # A grade é preenchida para a frente, então um clube com menos jogos que a
    # edição repete o último acumulado nas etapas que faltam. `j == etapa`
    # devolve só os jogos que existiram de fato.
    reais = tabela[tabela["j"] == tabela["etapa"]].sort_values(
        ["serie", "ano", "equipe", "etapa"]
    )

    series: dict[str, dict[str, list]] = {}
    for (serie, ano, equipe), grupo in reais.groupby(
        ["serie", "ano", "equipe"], sort=True, observed=True
    ):
        encerrada = (ano, serie) in completas
        series.setdefault(str(serie), {}).setdefault(str(int(ano)), []).append([
            equipe,
            int(grupo["pos_fim"].iloc[-1]) if encerrada else None,
            [int(v) for v in grupo["pts"]],
        ])

    return {"campos": ["equipe", "pos_fim", "pontos"], "series": series}


def campanhas_detalhadas(jogos: pd.DataFrame) -> dict:
    """
    A campanha jogo a jogo em vitórias, empates e gols.

    `campanhas.json` traz só o acumulado de pontos, que responde "quem já
    esteve nesta situação". A pergunta de quantos jogos um clube levou para
    chegar a X vitórias — ou a X gols sofridos — precisa das outras contas, e
    precisa delas em todas as edições do clube de uma vez.

    Vão só duas das três colunas de resultado e nenhum ponto: derrota é o
    jogo menos a vitória e o empate, e ponto é três vezes a vitória mais o
    empate. Publicar o que se deduz é pagar duas vezes pelo mesmo número.

    Sem tapetão, de propósito: a pergunta é sobre o que o clube fez em campo,
    e punição de tribunal não é jogo. Quem quiser a tabela como ela ficou tem
    a classificação.

    O índice é o **jogo**, como em `campanhas_por_jogo`: comparar edições pela
    rodada deslocaria tudo no ano em que houve jogo adiado.
    """
    from . import derivadas, motor

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)
    tabela = motor.campanha(recorte, ordem="data", criterio="ST",
                            local="todos")

    reais = tabela[tabela["j"] == tabela["etapa"]].sort_values(
        ["serie", "ano", "equipe", "etapa"]
    )

    series: dict[str, dict[str, list]] = {}
    for (serie, ano, equipe), grupo in reais.groupby(
        ["serie", "ano", "equipe"], sort=True, observed=True
    ):
        encerrada = (ano, serie) in completas
        series.setdefault(str(serie), {}).setdefault(str(int(ano)), []).append([
            equipe,
            int(grupo["pos_fim"].iloc[-1]) if encerrada else None,
            [int(v) for v in grupo["v"]],
            [int(v) for v in grupo["e"]],
            [int(v) for v in grupo["gp_ac"]],
            [int(v) for v in grupo["gc_ac"]],
        ])

    return {
        "campos": ["equipe", "pos_fim", "vitorias", "empates", "gols_pro",
                   "gols_contra"],
        "series": series,
    }


def campanhas_jogo_a_jogo(jogos: pd.DataFrame) -> dict:
    """
    Cada jogo de cada campanha: a rodada, o mando e o que ele rendeu.

    O ranking histórico de campanhas recorta por rodada, por ordem de jogo e
    por mando, e nenhuma base publicada responde às três. `posicoes.json` é
    indexado por rodada e não sabe de mando; `campanhas_detalhe.json` é
    indexado por jogo e também não. Recortar por casa e fora exige o jogo
    cru — é o único lugar onde o mando ainda existe.

    O mando sai como uma letra por jogo e o ponto como um dígito, numa string:
    são duas listas de trinta e oito valores de um caractere por clube, e um
    array de números custaria três vezes isso para dizer o mesmo. A rodada vai
    como número porque ela chega a dois dígitos e é comparada, não lida.

    As duas posições finais vêm junto — com tapetão e sem — para a tela não
    precisar baixar `posicoes.json` inteiro atrás de vinte pares por edição.
    Edição em andamento não tem desfecho: `fim` é `None` e a tela mostra o
    traço, porque campanha em curso não terminou em lugar nenhum.
    """
    from . import derivadas, motor

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)

    longo = motor.formato_longo(recorte)
    longo = longo[longo["contabiliza"]].copy()
    longo["pontos"] = np.where(longo["gp"] > longo["gc"], 3,
                               np.where(longo["gp"] == longo["gc"], 1, 0))
    longo = longo.sort_values(["serie", "ano", "equipe", "data", "rodada"])

    # As duas ordens finais: a tabela como ficou e a que teria ficado sem as
    # punições. Só a última etapa de cada clube interessa aqui.
    com = motor.campanha(recorte, ordem="rodada", criterio="CT", local="todos")
    sem = motor.campanha(recorte, ordem="rodada", criterio="ST", local="todos")

    series: dict[str, dict[str, dict]] = {}
    for (serie, ano), grupo in longo.groupby(["serie", "ano"], sort=True,
                                             observed=True):
        chave_serie, chave_ano = str(serie), str(int(ano))
        encerrada = (ano, serie) in completas
        clubes = sorted(grupo["equipe"].unique())

        edicao = {
            "clubes": clubes,
            "encerrada": encerrada,
            "fim": _desfecho(com, serie, ano, clubes, encerrada),
            "rodadas": [], "mando": [], "pontos": [],
        }
        for clube in clubes:
            do_clube = grupo[grupo["equipe"] == clube]
            edicao["rodadas"].append([int(r) for r in do_clube["rodada"]])
            edicao["mando"].append(
                "".join("C" if m == "casa" else "F" for m in do_clube["mando"]))
            edicao["pontos"].append(
                "".join(str(int(p)) for p in do_clube["pontos"]))

        outro = _desfecho(sem, serie, ano, clubes, encerrada)
        if outro != edicao["fim"]:
            edicao["fim_st"] = outro

        series.setdefault(chave_serie, {})[chave_ano] = edicao

    return {
        "campos": {"mando": "C de casa, F de fora",
                   "pontos": "3, 1 ou 0, um dígito por jogo",
                   "fim": "[posição final, pontos]"},
        "series": series,
    }


def _desfecho(tabela, serie, ano, clubes, encerrada) -> list:
    """A posição e a pontuação final de cada clube, na ordem de `clubes`."""
    if not encerrada:
        return [None] * len(clubes)

    da_edicao = tabela[(tabela["serie"] == serie) & (tabela["ano"] == ano)]
    ultima = da_edicao[da_edicao["etapa"] == int(da_edicao["etapa"].max())]
    por_clube = {l.equipe: [int(l.pos), int(l.pts)] for l in ultima.itertuples()}
    return [por_clube.get(nome) for nome in clubes]


def distribuicao_de_resultados(jogos: pd.DataFrame) -> dict:
    """
    Quantos jogos cada rodada deu ao mandante, ao empate e ao visitante.

    É a pergunta sobre o campeonato, e não sobre um clube: se jogar em casa
    ainda vale o que valia, se a edição de agora está mais ou menos equilibrada
    que as anteriores. Responder isso no navegador exigiria baixar as 21
    edições de uma série inteira — meio megabyte — para contar três números por
    rodada, então os três números vêm prontos.

    `encerrada` vai junto porque a média histórica não pode incluir uma edição
    que ainda está acontecendo: metade de um ano não é um ano.
    """
    from . import derivadas

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)
    feitos = recorte[recorte["status"] == cfg.STATUS_REALIZADO]

    series: dict[str, dict[str, dict]] = {}
    for (ano, serie), grupo in feitos.groupby(["ano", "serie"], sort=True,
                                              observed=True):
        ultima = int(grupo["rodada"].max())
        rodadas = []
        for etapa in range(1, ultima + 1):
            da_rodada = grupo[grupo["rodada"] == etapa]
            casa = int((da_rodada["gols_m"] > da_rodada["gols_v"]).sum())
            empate = int((da_rodada["gols_m"] == da_rodada["gols_v"]).sum())
            fora = int((da_rodada["gols_m"] < da_rodada["gols_v"]).sum())
            rodadas.append([casa, empate, fora])

        total = [sum(linha[i] for linha in rodadas) for i in range(3)]
        series.setdefault(str(serie), {})[str(int(ano))] = {
            "rodadas": rodadas,
            "total": total,
            "encerrada": (ano, serie) in completas,
        }

    return {"campos": ["mandante", "empate", "visitante"], "series": series}


def _fluxo_da_edicao(jogos: pd.DataFrame, ultima: int,
                     punicoes: pd.DataFrame | None = None) -> list[list[int]]:
    """
    Quanto dos pontos em disputa não chegou à tabela, rodada a rodada.

    Toda rodada põe em disputa três pontos por jogo, e a tabela quase nunca
    recebe os três. Três coisas os seguram, e são de naturezas diferentes: o
    **empate** distribui dois e queima o terceiro para sempre, o **jogo por
    disputar** retém os três até acontecer, e o **tapetão** tira da tabela
    pontos que já tinham sido distribuídos em campo. Por isso vão em números
    separados — uma coluna só diria que são a mesma coisa.

    É o que impede de ler uma rodada inteira abaixo da média como campeonato
    fraco: pode ser só ponto que não foi distribuído.

    Acumulado, como a própria tabela: a rodada 10 traz o que o campeonato
    inteiro deixou pelo caminho até ali.
    """
    feito = jogos["status"] == cfg.STATUS_REALIZADO
    empate = feito & (jogos["gols_m"] == jogos["gols_v"])
    tirados = (punicoes if punicoes is not None
               else pd.DataFrame(columns=["rodada", "pontos"]))

    saida = []
    queimados = retidos = tapetao = 0
    for etapa in range(1, ultima + 1):
        da_rodada = jogos["rodada"] == etapa
        queimados += int((empate & da_rodada).sum())
        retidos += int((~feito & da_rodada).sum()) * 3
        if not tirados.empty:
            tapetao += int(-tirados.loc[tirados["rodada"] == etapa,
                                        "pontos"].sum())
        saida.append([queimados, retidos, tapetao])
    return saida


# ------------------------------------------- pontuação por posição e rodada
def posicoes_por_rodada(jogos: pd.DataFrame) -> dict:
    """
    A tabela de cada rodada de cada edição: quem estava em cada posição e com
    quantos pontos.

    O índice aqui é a **rodada**, e não o n-ésimo jogo como em
    `campanhas_por_jogo`. São perguntas diferentes: "como está o campeonato na
    rodada 10" é sobre o campeonato, que anda por rodada, enquanto "o clube
    depois de 10 jogos" é sobre a campanha dele. Um clube com jogo adiado
    aparece na rodada 10 com nove jogos, e é assim que a tabela do dia mostra.

    Vai a ordem inteira, e não só a pontuação, porque a posição entre clubes
    empatados sai do critério de desempate do motor — pontos, triunfos, saldo,
    gols pró e ordem alfabética. Recalcular isso no navegador com vinte edições
    seria refazer o motor pela terceira vez.

    `fim` é `None` na edição em andamento: ela não tem posição nem pontuação
    final. A grade dela entra igual, porque é justamente a edição que se quer
    comparar com a média das outras.

    Junto vai o `fluxo`: o que cada rodada deixou de entregar à tabela. Sai
    daqui, e não do navegador, porque a página cruza vinte edições e só tem em
    mãos a grade de pontos — de onde não se enxerga se o ponto que falta foi
    queimado num empate ou está retido num jogo adiado.
    """
    from . import derivadas, motor

    from . import canonico

    recorte = _recorte_bi(jogos)
    completas = derivadas.edicoes_completas(jogos)
    tapetao = canonico.carregar_tapetao()
    tabela = motor.campanha(recorte, ordem="rodada", criterio="CT", local="todos")
    sem_punicao = motor.campanha(recorte, ordem="rodada", criterio="ST",
                                 local="todos")

    series: dict[str, dict[str, dict]] = {}
    for (serie, ano), grupo in tabela.groupby(["serie", "ano"], sort=True,
                                              observed=True):
        clubes = sorted(grupo["equipe"].unique())
        indice = {nome: i for i, nome in enumerate(clubes)}
        ultima = int(grupo["etapa"].max())
        encerrada = (ano, serie) in completas

        da_edicao = recorte[(recorte["serie"] == serie) & (recorte["ano"] == ano)]
        grade, fim = _grade_e_fim(grupo, clubes, indice, ultima, encerrada)

        edicao = {
            "clubes": clubes,
            "fim": fim,
            "rodadas": ultima,
            "encerrada": encerrada,
            "grade": grade,
            "fluxo": _fluxo_da_edicao(
                da_edicao, ultima,
                tapetao[(tapetao["ano"] == ano) & (tapetao["serie"] == serie)]),
        }

        # A grade sem tapetão só é publicada onde ela difere: são nove edições
        # em quarenta e duas, e carregar a segunda versão de todas custaria um
        # terço do arquivo para dizer duas vezes a mesma coisa.
        outra = sem_punicao[(sem_punicao["ano"] == ano)
                            & (sem_punicao["serie"] == serie)]
        if not outra.empty:
            grade_st, fim_st = _grade_e_fim(outra, clubes, indice, ultima,
                                            encerrada)
            if grade_st != grade or fim_st != fim:
                edicao["grade_st"] = grade_st
                edicao["fim_st"] = fim_st

        series.setdefault(str(serie), {})[str(int(ano))] = edicao

    return {
        "campos": ["indice_do_clube", "pontos"],
        "campos_fluxo": ["queimados_no_empate", "retidos_em_jogo_por_disputar",
                         "tirados_no_tapetao"],
        "series": series,
    }


def _grade_e_fim(grupo, clubes, indice, ultima, encerrada):
    """A grade de uma edição e o desfecho dela, no formato publicado."""
    fim = [None] * len(clubes)
    if encerrada:
        final = grupo[grupo["etapa"] == ultima]
        for linha in final.itertuples():
            fim[indice[linha.equipe]] = [int(linha.pos), int(linha.pts)]

    grade = []
    for etapa in range(1, ultima + 1):
        da_rodada = grupo[grupo["etapa"] == etapa].sort_values("pos")
        grade.append([[indice[l.equipe], int(l.pts)] for l in da_rodada.itertuples()])
    return grade, fim


def pontos_no_tapetao(tapetao: pd.DataFrame) -> dict:
    """
    As punições, para o navegador poder desfazê-las e explicá-las.

    O site calcula a tabela com elas por padrão; quem quiser ver o campeonato
    como ele foi jogado desliga o tapetão, e aí é esta lista que o motor do
    navegador soma de volta.
    """
    series: dict[str, dict[str, list]] = {}
    recorte = tapetao[(tapetao["ano"] >= cfg.ANO_INICIO_BI)
                      & (tapetao["serie"].isin(cfg.SERIES))
                      & (tapetao["fase"] == cfg.FASE_UNICA)]

    for linha in recorte.sort_values(["serie", "ano", "rodada"]).itertuples():
        series.setdefault(str(linha.serie), {}) \
              .setdefault(str(int(linha.ano)), []) \
              .append([linha.equipe, int(linha.rodada), int(linha.pontos)])

    return {"campos": ["equipe", "rodada", "pontos"], "series": series}


def _campanhas_sem_tapetao(jogos: pd.DataFrame) -> dict:
    """Só as edições em que a punição muda alguma campanha."""
    com = campanhas_por_jogo(jogos, criterio="CT")["series"]
    sem = campanhas_por_jogo(jogos, criterio="ST")["series"]

    series: dict[str, dict[str, list]] = {}
    for serie, anos in sem.items():
        for ano, clubes in anos.items():
            if com.get(serie, {}).get(ano) != clubes:
                series.setdefault(serie, {})[ano] = clubes
    return {"campos": ["equipe", "pos_fim", "pontos"], "series": series}



# ----------------------------------------------------------- ranking da CBF ---
# O RNC tem ~250 clubes e quinze anos; nome de campo repetido em cada linha
# seria metade do arquivo. Vai posicional, como os jogos, e o índice do clube
# aponta para a lista `clubes`.
CAMPOS_RNC = ["clube", "posicao", "pontos"]


def _federacoes(linhas) -> list[list]:
    """O RNF a partir do RNC: a federação soma os pontos dos clubes dela.

    Não é suposição: somando o RNC por UF saem **exatamente** os totais que a
    CBF publicou no RNF — 13 de 13 federações em 2022 e 12 de 12 em 2017, sem
    um ponto de diferença. O RNF é o RNC agrupado, e nada mais.
    """
    soma: dict[str, int] = {}
    for _indice, uf, pontos in linhas:
        soma[uf] = soma.get(uf, 0) + pontos
    return [[uf, posicao, pontos] for posicao, uf, pontos
            in _com_posicao(sorted(soma.items(), key=lambda kv: (-kv[1], kv[0])))]


def _com_posicao(pares):
    """(posição, chave, pontos) com empate dividindo a colocação, como a CBF."""
    saida, posicao, anterior = [], 0, None
    for n, (k, pontos) in enumerate(pares, start=1):
        if pontos != anterior:
            posicao, anterior = n, pontos
        saida.append((posicao, k, pontos))
    return saida


def ranking_cbf(dados_clubes: dict | None = None) -> dict:
    """O Ranking Nacional de Clubes, ano a ano, para as telas de ranking.

    Por ano, **o PDF oficial manda**: onde a CBF publicou e o PDF está em
    `dados/ranking`, é ele que vai para o site; nos outros anos vai o
    recálculo pela convenção. É a mesma hierarquia da conferência, e é o que
    põe no ar o número certo em 2017 — onde a série da Wikipédia tem quatro
    erros de digitação que o PDF desmente.

    O último ano é o que os dados fecham, e não o último publicado: com as
    edições de 2026 encerradas, o ranking de 2027 já está determinado pela
    convenção. A CBF só o publica em dezembro.
    """
    todas, nomes, de_para, _ambiguos, _sem_uf = rnc.montar()
    exibir = rnc.nome_para_exibir(nomes, de_para)

    # O escudo só existe para quem jogou Série A ou B no recorte do BI: são os
    # clubes que o `clubes.json` traz. Os outros duzentos saem sem escudo, e o
    # card desenha a inicial no lugar.
    escudos = {}
    for equipe, ficha in (dados_clubes or {}).items():
        if ficha.get("escudo"):
            escudos[rnc.chave(equipe, ficha.get("estado") or "")] = ficha["escudo"]

    anos = rnc.anos(todas)
    por_ano, fontes = {}, {}
    chaves_usadas = set()
    for ano in anos:
        total = rnc.ranking(todas, ano)
        oficial = rnc.oficial_do_ano(ano, set(total))
        if oficial:
            fontes[str(ano)] = "pdf"
            # A ordem é a do PDF, e não a dos pontos: entre dois clubes
            # empatados a CBF escolheu uma ordem, e reordenar por nome os
            # trocaria de lugar sem trocar o número ao lado deles.
            linhas = [(v[3], k, v[2]) for k, v in sorted(
                oficial.items(), key=lambda kv: (kv[1][3], -kv[1][2], kv[0]))]
        else:
            fontes[str(ano)] = "recalculo"
            linhas = rnc.classificar(total)
        por_ano[ano] = linhas
        chaves_usadas.update(k for _, k, _ in linhas)

    # A lista de clubes é a união dos quinze anos, em ordem de nome: o índice
    # dela é o que as linhas de cada ano apontam.
    ordenadas = sorted(chaves_usadas,
                       key=lambda k: (exibir.get(k, k[0]).lower(), k[1]))
    indice = {k: i for i, k in enumerate(ordenadas)}
    clubes = [{"nome": exibir.get(k, k[0]), "uf": k[1],
               "escudo": escudos.get(k)} for k in ordenadas]

    equipes, federacoes = {}, {}
    for ano, linhas in por_ano.items():
        arrumadas = [[indice[k], posicao, pontos]
                     for posicao, k, pontos in linhas]
        equipes[str(ano)] = arrumadas
        federacoes[str(ano)] = _federacoes(
            [(i, clubes[i]["uf"], pontos) for i, _pos, pontos in arrumadas])

    ufs = sorted({c["uf"] for c in clubes})
    return {
        "campos": CAMPOS_RNC,
        "anos": anos,
        "fontes": fontes,
        "regioes": rnc.REGIOES,
        "ufs": {uf: {"nome": rnc.NOME_DA_UF.get(uf, uf),
                     "regiao": rnc.REGIAO_DA_UF.get(uf, "")} for uf in ufs},
        "clubes": clubes,
        "equipes": equipes,
        "federacoes": federacoes,
    }


def construir(jogos: pd.DataFrame | None = None,
              clubes: pd.DataFrame | None = None) -> dict:
    jogos = canonico.carregar_jogos() if jogos is None else jogos
    clubes = canonico.carregar_clubes() if clubes is None else clubes
    recorte = _recorte_bi(jogos)

    if DESTINO.exists():
        shutil.rmtree(DESTINO)
    (DESTINO / "jogos").mkdir(parents=True)

    edicoes = []
    for (ano, serie), grupo in recorte.groupby(["ano", "serie"], sort=True):
        apelido = f"{serie}{ano}"
        _gravar(DESTINO / "jogos" / f"{apelido}.json", publicar_edicao(grupo))
        edicoes.append({"ano": int(ano), "serie": serie, "apelido": apelido,
                        **resumir_edicao(grupo)})

    edicoes.sort(key=lambda e: (-e["ano"], e["serie"]))
    _gravar(DESTINO / "edicoes.json", {
        "campos_jogo": CAMPOS_JOGO,
        "edicoes": edicoes,
    })
    # Uma vez só: `publicar_clubes` baixa escudos, e chamar duas vezes dobraria
    # o trabalho por causa de um número no print.
    dados_clubes = publicar_clubes(recorte, clubes)
    _gravar(DESTINO / "clubes.json", dados_clubes)
    _gravar(DESTINO / "referencias.json", referencias_por_posicao(jogos))
    _gravar(DESTINO / "campanhas.json", campanhas_por_jogo(jogos))
    _gravar(DESTINO / "campanhas_detalhe.json", campanhas_detalhadas(jogos))
    _gravar(DESTINO / "campanhas_jogos.json", campanhas_jogo_a_jogo(jogos))
    _gravar(DESTINO / "resultados.json", distribuicao_de_resultados(jogos))
    _gravar(DESTINO / "posicoes.json", posicoes_por_rodada(jogos))
    _gravar(DESTINO / "tapetao.json",
            pontos_no_tapetao(canonico.carregar_tapetao()))
    # A variante sem tapetão vai em arquivo à parte, e só com as edições em que
    # ela difere: quem desliga a punição baixa um arquivo pequeno, e quem não
    # desliga não baixa nada.
    _gravar(DESTINO / "campanhas_st.json", _campanhas_sem_tapetao(jogos))
    # O ranking da CBF não sai dos jogos: vem dos CSVs de `dados/ranking`, que
    # a coleta de `ferramentas/ranking/` versiona. Sem eles o resto do site
    # continua de pé, e só as telas de ranking ficam sem dado.
    if rnc.existe("rnc_2026.csv"):
        rnc_publicado = ranking_cbf(dados_clubes)
        _gravar(DESTINO / "ranking.json", rnc_publicado)
        print(f"  ranking da CBF: {len(rnc_publicado['clubes'])} clubes em "
              f"{len(rnc_publicado['anos'])} anos "
              f"({rnc_publicado['anos'][0]} a {rnc_publicado['anos'][-1]})")
    else:
        print("  ranking da CBF: dados/ranking vazio, ranking.json não gerado")

    tamanho = sum(p.stat().st_size for p in DESTINO.rglob("*.json"))
    print(f"  {len(edicoes)} edições, {len(dados_clubes)} clubes"
          f" -> {tamanho/1024:.0f} KB em {DESTINO.relative_to(cfg.RAIZ)}")
    return {"edicoes": len(edicoes), "bytes": tamanho}


def _gravar(caminho: Path, conteudo) -> None:
    caminho.write_text(
        json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
