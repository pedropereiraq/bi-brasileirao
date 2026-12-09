# -*- coding: utf-8 -*-
"""As campanhas e os rankings do RNC, montadas dos CSVs de `dados/ranking`.

`bi/ranking.py` é a **convenção**: quanto vale cada campanha e quanto pesa cada
ano. Este módulo é a **montagem**: ler as fontes coletadas, decidir quem é quem
e somar o ranking de um ano.

Ele existe para que a conferência (`ferramentas/ranking/validar.py`) e a
publicação (`bi/publicacao.py`) partam do mesmo lugar. Com a montagem dentro da
ferramenta, o site podia mostrar um ranking que a conferência nunca viu — e a
divergência só apareceria depois de publicada.

Entradas, todas em `dados/ranking`:
  ab_todos.csv            posições finais de Série A e B, do canônico do BI
  classificacao_final.csv Série C, Série D e as Séries A e B de 1998 a 2005
  fases_copa.csv          fase alcançada na Copa do Brasil
  clubes.csv              a UF de cada artigo de clube
  rnc_<ano>.csv           os rankings oficiais de que se tem o PDF da CBF
"""
from __future__ import annotations

import collections
import csv
import itertools
import re
from pathlib import Path

from . import config as cfg
from . import ranking as pontos

DADOS = cfg.RAIZ / "dados" / "ranking"

# O primeiro ranking no formato que esta convenção descreve. Antes dele a CBF
# usava outro sistema — a própria série da Wikipédia o chama de "ranking
# 2003-2012", com outras tabelas de pontos —, e recalcular 2003 a 2012 com a
# convenção de hoje daria um número que nunca existiu.
PRIMEIRO_ANO = 2013


def ler(nome: str) -> list[dict]:
    with (DADOS / nome).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def existe(nome: str) -> bool:
    return (DADOS / nome).exists()


# ------------------------------------------------------------- identidade ---
GENERICO = (r"\b(futebol|clube|esporte|esportivo|associacao|atletica|"
            r"sociedade|recreativa|regatas|e|de|do|da|dos|das|ec|fc|sc|"
            r"ac|aa|sa|ltda)\b")


def chave(nome: str, uf: str) -> tuple[str, str]:
    """A identidade comparável do clube: nome reduzido mais UF.

    As três fontes escrevem o mesmo clube de três jeitos — a CBF abrevia
    ("Botafogo"), a Wikipédia desambigua ("Botafogo-PB") e o BI usa caixa alta
    com a UF. Tirar acento, caixa, sufixo de UF e genérico de razão social
    aproxima os três. A UF é o que separa homônimo de homônimo: sem ela, o
    Botafogo da Paraíba somava com o do Rio.
    """
    texto = pontos.sem_acento(nome).lower()
    # O sufixo de UF sai: "Botafogo-PB" e "BOTAFOGO (PB)" são o Botafogo da
    # Paraíba, que a CBF escreve "Botafogo" com a UF na coluna ao lado. Mas só
    # sai se for a UF da própria linha — a CBF também abrevia a cidade em duas
    # letras quando dois clubes dividem o estado ("Democrata GV" e "Democrata
    # SL" em Minas, "Rio Branco" e "Rio Branco VN" no Espírito Santo), e aí as
    # duas letras são justamente o que separa um do outro.
    if uf:
        texto = re.sub(r"[\s-]*\(?\b" + uf.lower() + r"\)?\s*$", " ", texto)
    texto = re.sub(r"[^a-z0-9 ]", " ", texto)
    texto = re.sub(GENERICO, " ", texto)
    # O clube de Curitiba trocou de grafia em 2018: a Wikipédia tem artigos e
    # tabelas com "Atlético Paranaense" e com "Athletico", e o BI usa
    # "ATHLETICO (PR)". É o mesmo clube, e sem isto a Copa do Brasil dele ia
    # para um segundo Athletico.
    texto = re.sub(r"\bathletico\b", "atletico", texto)
    return re.sub(r"\s+", " ", texto).strip(), uf


NUMERAL = {"4": "quatro", "7": "sete", "9": "nove", "15": "quinze"}


def tokens(nome: str) -> list[str]:
    return [NUMERAL.get(t, t) for t in nome.split()]


def encaixa(a: str, b: str) -> bool:
    """Se um nome é o começo ou o fim do outro, contado em palavras.

    A CBF abrevia o nome para caber na coluna do PDF: o "Atlético Mineiro" da
    Wikipédia é "Atlético" no ranking, o "Ypiranga de Erechim" é "Ypiranga", o
    "Gazin Porto Velho" é "Porto Velho". Comparar palavra por palavra — e não
    letra por letra — evita casar "Brasil" com "Brasiliense".
    """
    x, y = tokens(a), tokens(b)
    if not x or not y:
        return False
    if len(x) > len(y):
        x, y = y, x
    return y[:len(x)] == x or y[-len(x):] == x


def casar(meus, oficiais):
    """{minha chave: chave oficial} para o que não casou de primeira.

    O ranking da CBF é a autoridade sobre quem é quem: cada nome meu procura
    um só candidato oficial, na mesma UF. Dois candidatos significa que o
    encaixe não decide, e aí nada é casado — melhor uma linha a conferir do que
    dois clubes somados por engano.
    """
    por_uf = collections.defaultdict(list)
    for nome, uf in oficiais:
        por_uf[uf].append(nome)

    de_para, ambiguos = {}, []
    for nome, uf in meus:
        if (nome, uf) in oficiais:
            continue
        candidatos = [o for o in por_uf.get(uf, []) if encaixa(nome, o)]
        if len(candidatos) == 1:
            de_para[(nome, uf)] = (candidatos[0], uf)
        elif candidatos:
            ambiguos.append((nome, uf, candidatos))
    return de_para, ambiguos


# Onze clubes que nem o nome reduzido nem o encaixe alcançam, porque a CBF os
# chama de outra coisa: um trocou de nome, outros a CBF abrevia de um jeito que
# não é começo nem fim do nome da fonte. São fatos simples, um por linha, da
# identidade da fonte para o nome como a CBF o escreve.
NOME_NA_CBF = {
    # O Ituiutaba virou Boa Esporte em 2010, mudou-se para Varginha e é um
    # clube só: as tabelas antigas o chamam Ituiutaba, a CBF o chama Boa
    # Esporte, e os pontos das duas épocas são do mesmo clube.
    "Boa Esporte Clube": ("Boa Esporte", "MG"),
    "Associação Desportiva Freipaulistano": ("Frei Paulistano", "SE"),
    "Esporte Clube Internacional (Lages)": ("Internacional", "SC"),
    "Independente Futebol São Joseense": ("Sãojoseense", "PR"),
    "Foz do Iguaçu Futebol Clube": ("Foz", "PR"),
    "Atlético Cajazeirense de Desportos": ("Atlético", "PB"),
    "Real Ariquemes Esporte Clube": ("Real Ariquemes", "RO"),
    "Democrata Futebol Clube": ("Democrata SL", "MG"),      # Sete Lagoas
    "Esporte Clube Democrata": ("Democrata GV", "MG"),      # Gov. Valadares
    # O ogol escreve "JMalucelli", sem o ponto, e o nome reduzido vira uma
    # palavra só: sem isto as campanhas do mesmo clube iam para duas chaves.
    "jmalucelli": ("J. Malucelli", "PR"),
    # O artigo é o do Sobradinho Esporte Clube; a tabela da Série C de 1996 o
    # chama de "Botafogo Sobradinho", e é esse nome que a identidade pegou.
    "Sobradinho Esporte Clube": ("Sobradinho", "DF"),
}


# As campanhas em que a tabela da Wikipédia escreve o clube sem link nenhum:
# não há artigo, e portanto não há categoria de onde ler a UF. A do Itaporã é a
# única que pesa num ranking publicado — a CBF o lista como Itaporã (MS), 182º
# em 2017 —, e por isso é a única escrita aqui.
UF_SEM_ARTIGO = {
    "Itaporã": "MS",
}


# A CBF troca de abreviação de um ranking para outro, e às vezes de nome. O
# encaixe por palavra resolve quase todos; estes não têm palavra em comum, ou
# mudam de federação, e ficam escritos aqui — da grafia de um ranking para a
# chave que este recálculo usa. Com um ano na chave, a entrada vale só nele.
OUTRO_NOME = {
    ("real desportivo", "RO"): ("real ariquemes", "RO"),
    ("novoperario", "MS"): ("novo", "MS"),
    # O nome reduzido já tirou o "de": "Sete de Setembro" vira "sete setembro".
    ("sete setembro", "MS"): ("dourados", "MS"),
    # Em São Paulo o encaixe não decide entre o Red Bull Brasil e o Red Bull
    # Bragantino, e os dois estão no ranking: o "Red Bull" de 127 pontos em
    # 2021 é o de Campinas.
    ("red bull", "SP"): ("red bull brasil", "SP"),
    # A UF da CBF é a federação, não a geografia: Luziânia é cidade de Goiás e
    # o clube está no ranking como do Distrito Federal.
    ("luziania", "DF"): ("luziania", "GO"),
    # O Uniclinic é o Atlético Cearense: o patrocinador deu nome ao clube até
    # 2019. A ficha do clube no ogol confirma — o slug "uniclinic" abre a
    # página do Futebol Clube Atlético Cearense.
    ("uniclinic", "CE"): ("atletico", "CE"),
    # O Luminense comprou o CNPJ do Santa Quitéria, e o ranking da CBF segue o
    # CNPJ: a campanha da Copa do Brasil de 2012 do Santa Quitéria é dele. A
    # Wikipédia faz o mesmo, num artigo só.
    ("santa quiteria", "MA"): ("luminense", "MA"),
    # Só em 2017: o Ipatinga mudou-se para Betim em 2013, voltou depois, e no
    # ranking de 2017 está como "Betim". O de/para vale apenas neste ano
    # porque existe outro clube, o Betim Futebol, que nasceu depois e entra nos
    # rankings de 2027 em diante.
    ("betim", "MG", 2017): ("ipatinga", "MG"),
}


# Os rankings de que se tem o PDF da CBF. Onde há PDF, é ele que vale: a série
# por ano da Wikipédia tem erro de digitação (duas linhas em 2026, três em 2023
# e quatro em 2017, todas confirmadas erradas contra o PDF).
PDFS_OFICIAIS = {2017: "rnc_2017.csv", 2021: "rnc_2021.csv",
                 2022: "rnc_2022.csv", 2023: "rnc_2023.csv",
                 2025: "rnc_2025.csv", 2026: "rnc_2026.csv"}


def anos_de_cada_nome() -> dict[tuple[str, str], set[int]]:
    """{chave oficial: anos de ranking em que a CBF a escreveu}."""
    anos = collections.defaultdict(set)
    for ano, arquivo in PDFS_OFICIAIS.items():
        for l in ler(arquivo):
            anos[chave(l["clube"], l["uf"])].add(ano)
    return anos


def rebatizados(anos) -> dict:
    """{chave antiga da CBF: chave que o ranking mais recente usa}.

    A CBF escreve "Bragantino" em 2017 e "Red Bull Bragantino" de 2021 em
    diante; "Vasco" e depois "Vasco da Gama". São dois nomes de um clube, e
    nenhum dos dois pode vetar o encaixe do outro.

    Dois nomes da mesma UF que se encaixam são o mesmo clube **só se nunca
    apareceram juntos num ranking**: o Vitória e o Vitória da Conquista estão
    lado a lado no de 2021, então são dois clubes, e o veto continua valendo.
    """
    por_uf = collections.defaultdict(list)
    for nome, uf in anos:
        por_uf[uf].append(nome)
    saida = {}
    for uf, nomes in por_uf.items():
        for a, b in itertools.combinations(sorted(nomes), 2):
            if anos[(a, uf)] & anos[(b, uf)]:
                continue
            if not encaixa(a, b):
                continue
            # Do nome antigo para o novo: vale o do ranking mais recente.
            antes, depois = sorted(((a, uf), (b, uf)),
                                   key=lambda k: max(anos[k]))
            saida[antes] = depois
    return saida


def nomes_da_cbf() -> set[tuple[str, str]]:
    """Toda chave que a CBF escreveu em algum ranking publicado.

    O ranking de 2026 não lista quem saiu dele: o Vitória da Conquista estava
    no de 2021 e sumiu depois. Juntar os PDFs dá a lista de quem é clube com
    nome próprio — é o que impede o encaixe de fundir dois.

    Só os PDFs da CBF. A série por ano da Wikipédia escreve o nome inteiro
    ("Atlético Mineiro" onde o PDF escreve "Atlético"), e aqui ela vetaria
    justamente os encaixes que existem para resolver a abreviação da CBF.

    Fora os rebatizados: um nome que a própria CBF trocou não é clube à parte,
    e vetar o encaixe dele deixaria o clube de fora do ranking do ano.
    """
    anos = anos_de_cada_nome()
    trocados = rebatizados(anos)
    return set(anos) - set(trocados) - set(trocados.values())


def resolver(nomes_por_identidade, oficiais, conhecidos=frozenset()):
    """{identidade: chave oficial}, pelo nome exato e depois pelo encaixe.

    O ranking oficial da CBF é a autoridade sobre quem é quem. A série por ano
    não serve para isso: ela escreve "Atlético Mineiro" onde o ranking escreve
    "Atlético", e tomá-la como autoridade criava um segundo clube em Minas.

    `conhecidos` são todos os nomes que a CBF já escreveu em algum ranking, e
    servem de veto ao encaixe: o Vitória da Conquista não está no ranking de
    2026, então o encaixe o dava ao Vitória, único candidato na Bahia — e os
    533 pontos de um iam para o outro. Quem a CBF já nomeou é clube próprio, e
    fica com a chave que tem, mesmo sem casar com o ranking do ano.
    """
    de_para, pendentes = {}, {}
    for identidade, (nome, uf) in nomes_por_identidade.items():
        if identidade[1] in NOME_NA_CBF:
            nome, uf = NOME_NA_CBF[identidade[1]]
        k = chave(nome, uf)
        if k in oficiais or k in conhecidos:
            de_para[identidade] = k
        else:
            pendentes[identidade] = k
    achados, ambiguos = casar(set(pendentes.values()), oficiais)
    for identidade, k in pendentes.items():
        de_para[identidade] = achados.get(k, k)
    return de_para, ambiguos


# --------------------------------------------------------------- campanhas ---
def uf_dos_artigos() -> dict[str, str]:
    return {l["artigo"]: l["uf"] for l in ler("clubes.csv")}


def campanhas():
    """(identidade, nome, uf, ano, competição, pontos) de cada campanha.

    A identidade é o artigo da Wikipédia, ou o nome do BI — e não o nome
    reduzido. Dois clubes diferentes podem reduzir ao mesmo nome na mesma UF
    (há dois Rio Branco no Espírito Santo e dois Democrata em Minas), e somar
    os dois por isso seria um erro silencioso.
    """
    uf_de = uf_dos_artigos()
    saida, sem_uf = [], collections.Counter()
    do_bi = set()

    for linha in ler("ab_todos.csv"):
        do_bi.add((linha["serie"], int(linha["ano"])))
        # No BI o clube já vem com a UF no nome: "FLAMENGO (RJ)".
        achado = re.search(r"\(([A-Z]{2})\)\s*$", linha["equipe"])
        if not achado:
            sem_uf[linha["equipe"]] += 1
            continue
        saida.append((("bi", linha["equipe"]), linha["equipe"], achado[1],
                      int(linha["ano"]), linha["serie"],
                      pontos.pontos_brasileirao(linha["serie"],
                                                int(linha["pos_fim"]))))

    for linha in ler("classificacao_final.csv"):
        comp = linha["competicao"]
        if comp not in ("A", "B", "C", "D"):
            continue  # a Copa do Brasil entra pelo fases_copa.csv, mais abaixo
        ano = int(linha["ano"])
        # Série A e B saem da Wikipédia só onde o BI não chega: a camada
        # derivada começa em 2006 e o ranking de 2003 já precisa de 1998. Onde
        # o BI tem a edição, é ele quem manda — e assim ninguém conta duas vezes.
        if (comp, ano) in do_bi:
            continue
        uf = uf_de.get(linha["clube_wiki"], "")
        identidade = ("wiki", linha["clube_wiki"])
        if not uf and not linha["clube_wiki"]:
            # Sem link não há artigo, e sem artigo não há categoria de onde
            # ler a UF: só uma dessas campanhas pesa em ranking publicado, e
            # para ela a UF sai do próprio ranking da CBF.
            uf = UF_SEM_ARTIGO.get(linha["clube_exibido"], "")
            identidade = ("exibido", linha["clube_exibido"])
        if not uf:
            sem_uf[linha["clube_exibido"]] += 1
            continue
        posicao = int(linha["posicao"])
        if (comp == "D" and ano in pontos.ANOS_COM_PRELIMINAR_DA_D
                and pontos.fase(linha["fase"]) == "preliminar"):
            valor = pontos.PONTOS_PRELIMINAR_DA_D
        else:
            valor = pontos.pontos_brasileirao(comp, posicao)
        saida.append((identidade, linha["clube_exibido"],
                      uf, ano, comp, valor))

    # A Copa do Brasil já vem com a UF e com a identidade resolvidas pelo
    # copa.py, que mistura Wikipédia e ogol: aqui só se lê o que ele decidiu.
    da_copa = ler("fases_copa.csv")
    # Quantas fases iniciais cada edição teve é dado da edição, e é o que diz
    # qual referência da convenção cada fase leva: numa edição de 64 clubes,
    # com duas fases antes das oitavas, elas valem 100 e 50.
    fases_por_ano = collections.defaultdict(set)
    for linha in da_copa:
        fases_por_ano[int(linha["ano"])].add(linha["fase"])
    for linha in da_copa:
        if not linha["uf"]:
            sem_uf[linha["clube"]] += 1
            continue
        ano = int(linha["ano"])
        # pontos_da_copa, e não a tabela crua: é ele que sabe da isenção da
        # Libertadores, que não é fase nenhuma da competição.
        valor = pontos.pontos_da_copa(ano, linha["fase"],
                                      fases_por_ano[ano])
        if valor is None:
            continue
        fonte, _, chave_da_fonte = linha["identidade"].partition(":")
        saida.append(((fonte, chave_da_fonte), linha["clube"],
                      linha["uf"], ano, "CDB", valor))

    return saida, sem_uf


def nomes_por_identidade(linhas) -> dict:
    """{identidade: (nome, uf)} — o primeiro nome que cada identidade usou."""
    nomes = {}
    for identidade, nome, uf, *_ in linhas:
        nomes.setdefault(identidade, (nome, uf))
    return nomes


def chaves_de_2026() -> set[tuple[str, str]]:
    """As identidades do ranking mais recente, que é a autoridade do de/para."""
    return {chave(l["clube"], l["uf"]) for l in ler("rnc_2026.csv")}


def montar():
    """O recálculo inteiro: campanhas por chave oficial, e o que ficou de fora.

    Devolve `(todas, nomes, de_para, ambiguos, sem_uf)`, em que `todas` é a
    lista `(chave, ano, pontos)` que o `ranking` soma.
    """
    linhas, sem_uf = campanhas()
    nomes = nomes_por_identidade(linhas)
    de_para, ambiguos = resolver(nomes, chaves_de_2026(), nomes_da_cbf())
    todas = [(de_para[identidade], ano, valor)
             for identidade, _, _, ano, _, valor in linhas]
    return todas, nomes, de_para, ambiguos, sem_uf


# ----------------------------------------------------------------- ranking ---
def ranking(todas, ano_do_ranking: int) -> collections.Counter:
    """{chave oficial: pontos} do ranking de um ano, pelos pesos da convenção."""
    total = collections.Counter()
    for k, ano, valor in todas:
        p = pontos.peso(ano_do_ranking, ano)
        if p:
            total[k] += valor * p
    return total


def classificar(total) -> list[tuple[int, tuple[str, str], int]]:
    """(posição, chave, pontos) do primeiro ao último.

    Empate em pontos divide a colocação, como a CBF publica: em 2018 Palmeiras
    e Cruzeiro terminaram juntos no 1º lugar e o Grêmio ficou com o 3º.
    """
    saida, posicao, anteriores = [], 0, None
    for n, (k, pts) in enumerate(
            sorted(total.items(), key=lambda kv: (-kv[1], kv[0])), start=1):
        if pts != anteriores:
            posicao, anteriores = n, pts
        saida.append((posicao, k, pts))
    return saida


def oficial_do_ano(ano: int, do_recalculo=frozenset()):
    """O ranking publicado de um ano, com as chaves deste recálculo.

    `None` quando não se tem o PDF daquele ano. O nome que o PDF usa tem de
    cair na chave do recálculo antes de qualquer comparação — senão o mesmo
    clube aparece dos dois lados, como se fossem dois.
    """
    if ano not in PDFS_OFICIAIS:
        return None
    bruto = {}
    for linha in ler(PDFS_OFICIAIS[ano]):
        bruto[chave(linha["clube"], linha["uf"])] = (
            linha["clube"], linha["uf"], int(linha["pontos"]),
            int(linha["posicao"]))

    encaixados, _ = casar(set(bruto), set(do_recalculo))

    def traduzido(k):
        # Uma entrada com o ano vale só nele: nomes como "Betim" voltam a ser
        # de outro clube em rankings posteriores.
        if (*k, ano) in OUTRO_NOME:
            return OUTRO_NOME[(*k, ano)]
        return OUTRO_NOME.get(k, encaixados.get(k, k))

    return {traduzido(k): v for k, v in bruto.items()}


def ultimo_ano(todas) -> int:
    """O ranking mais recente que os dados fecham.

    O RNC de um ano usa as competições do ano anterior: com 2026 encerrado, o
    de 2027 já está determinado pela convenção — a CBF só não o publicou
    ainda.
    """
    return max(ano for _, ano, _ in todas) + 1


def anos(todas) -> list[int]:
    return list(range(PRIMEIRO_ANO, ultimo_ano(todas) + 1))


# ---------------------------------------------------------------- rótulos ---
# A UF da CBF é a **federação**, não a geografia: o Luziânia, de Luziânia (GO),
# está no ranking como do Distrito Federal. Por isso o nome aqui é o da
# federação, e a região é a dela.
NOME_DA_UF = {
    "AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
    "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão",
    "MG": "Minas Gerais", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso",
    "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco", "PI": "Piauí",
    "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RO": "Rondônia", "RR": "Roraima", "RS": "Rio Grande do Sul",
    "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo",
    "TO": "Tocantins",
}

REGIAO_DA_UF = {
    "AC": "Norte", "AM": "Norte", "AP": "Norte", "PA": "Norte",
    "RO": "Norte", "RR": "Norte", "TO": "Norte",
    "AL": "Nordeste", "BA": "Nordeste", "CE": "Nordeste", "MA": "Nordeste",
    "PB": "Nordeste", "PE": "Nordeste", "PI": "Nordeste", "RN": "Nordeste",
    "SE": "Nordeste",
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MS": "Centro-Oeste",
    "MT": "Centro-Oeste",
    "ES": "Sudeste", "MG": "Sudeste", "RJ": "Sudeste", "SP": "Sudeste",
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
}

# A ordem em que as regiões aparecem nos filtros: do Norte ao Sul, como o IBGE
# as numera. Alfabética poria o Centro-Oeste antes do Nordeste sem motivo.
REGIOES = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]


def nomes_que_a_cbf_escreve() -> dict[tuple[str, str], str]:
    """{chave: nome como a CBF escreve}, do ranking mais recente que o traz.

    A chave é o nome reduzido ("vitoria conquista"); quem lê o site quer ver
    "Vitória da Conquista". O ranking mais novo manda, porque é a grafia atual.
    """
    saida = {}
    for ano in sorted(PDFS_OFICIAIS):
        for linha in ler(PDFS_OFICIAIS[ano]):
            saida[chave(linha["clube"], linha["uf"])] = nome_bonito(linha["clube"])
    # Um nome que a CBF trocou aponta para a grafia nova, que já está acima.
    for antes, depois in rebatizados(anos_de_cada_nome()).items():
        if depois in saida:
            saida[antes] = saida[depois]
    return saida


# Nome de clube em caixa alta e baixa, igual ao `nomes.js` do site: o BI guarda
# "VASCO DA GAMA (RJ)" e o title case ingênuo devolveria "Vasco Da Gama".
SIGLAS = {"ABC", "ASA", "CRB", "CSA", "XV", "URT", "CRAC", "CSE", "SERC",
          "CENE", "CEOV", "PSTC", "GAS", "JV", "RS", "AD", "EC", "FC"}
CONECTIVOS = {"de", "da", "do", "das", "dos", "e"}


def nome_bonito(nome: str) -> str:
    """`VASCO DA GAMA (RJ)` -> `Vasco da Gama`; `ipatinga` -> `Ipatinga`.

    A caixa toda baixa entra aqui pelo mesmo caminho da caixa toda alta: o PDF
    de 2025 e o de 2026 escrevem "ipatinga" em minúscula, sozinho entre
    duzentos e trinta e cinco nomes. É digitação da CBF, e não grafia do clube.
    """
    nu = re.sub(r"\s*\([A-Z]{2}\)\s*$", "", nome).strip()
    if not (nu.isupper() or nu.islower()):
        return nu  # já vem da Wikipédia ou da CBF em caixa mista
    palavras = []
    for i, palavra in enumerate(nu.split()):
        if palavra in SIGLAS:
            palavras.append(palavra)
            continue
        baixa = palavra.lower()
        palavras.append(baixa if i and baixa in CONECTIVOS
                        else baixa[:1].upper() + baixa[1:])
    return " ".join(palavras)


def nome_para_exibir(nomes, de_para) -> dict[tuple[str, str], str]:
    """{chave: nome legível}, a CBF primeiro e a fonte da campanha depois.

    A CBF é a autoridade sobre a grafia de quem está no ranking dela. Quem
    nunca apareceu num ranking publicado — porque saiu antes de 2017 — fica com
    o nome da fonte da campanha, e aí a Wikipédia é melhor que o BI: ela
    escreve "Ipatinga" onde o BI escreve "IPATINGA (MG)".
    """
    saida = dict(nomes_que_a_cbf_escreve())
    prioridade = {"wiki": 0, "exibido": 1, "ogol": 2, "bi": 3}
    melhor = {}
    for identidade, (nome, _uf) in nomes.items():
        k = de_para[identidade]
        peso_da_fonte = prioridade.get(identidade[0], 9)
        if k not in melhor or peso_da_fonte < melhor[k][0]:
            melhor[k] = (peso_da_fonte, nome)
    for k, (_, nome) in melhor.items():
        saida.setdefault(k, nome_bonito(nome))
    return saida
