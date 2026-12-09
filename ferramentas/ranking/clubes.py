# -*- coding: utf-8 -*-
"""Identidade dos clubes: a UF de cada artigo de clube da Wikipédia.

É a ponte que faltava entre as três fontes. A Wikipédia nomeia o clube no texto
da tabela ("Botafogo-PB", "América de Natal", "Gazin Porto Velho"), a CBF nomeia
no ranking ("Botafogo" PB, "América" RN, "Porto Velho" RO) e o BI nomeia em
caixa alta com a UF. Sem a UF, homônimo cola com homônimo: o Botafogo da Paraíba
somava com o do Rio, e o ranking recalculado dava 15.698 onde o oficial diz
2.529.

A UF sai das **categorias** do artigo, e não da ficha dele. Ler a ficha custa um
pedido por clube, e a API começa a devolver 429 muito antes dos quase
quinhentos clubes; as categorias vêm cinquenta títulos por pedido, o que faz a
coleta inteira em uma dúzia de chamadas. Quase todo artigo de clube brasileiro
carrega uma categoria de fundação ("Fundações em Minas Gerais em 1908") e uma de
localidade ("Clubes de futebol da Paraíba"), e as duas nomeiam o estado.

Saída: `clubes.csv` com artigo, uf, de_onde.
"""
import csv
import re
import sys
import unicodedata

sys.path.insert(0, ".")
from wiki_api import api  # noqa: E402

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UF_DO_ESTADO = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM",
    "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "espirito santo": "ES", "goias": "GO", "maranhao": "MA",
    "mato grosso do sul": "MS", "mato grosso": "MT", "minas gerais": "MG",
    "paraiba": "PB", "parana": "PR", "pernambuco": "PE", "piaui": "PI",
    "para": "PA", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR",
    "santa catarina": "SC", "sao paulo": "SP", "sergipe": "SE",
    "tocantins": "TO",
}
# Do nome mais longo para o mais curto: "Mato Grosso do Sul" tem de ser testado
# antes de "Mato Grosso", e "Rio Grande do Norte" antes de "Rio Grande do Sul"
# não resolveria nada, mas "Pará" dentro de "Paraíba" resolveria errado.
ESTADOS = sorted(UF_DO_ESTADO, key=len, reverse=True)

# As categorias que de fato localizam o clube, em ordem de confiança. A de
# fundação é a mais presente; a de localidade é a mais direta.
PADROES = (
    ("localidade", r"^clubes? (?:e sociedades )?(?:de|do) futebol d[aeo]s? (.+)$"),
    ("fundacao", r"^funda[cç][oõ]es (?:em|n[ao]s?) (.+?)(?: (?:em|na d[eé]cada)\b.*)?$"),
    ("outra", r"^.*\b(?:de|do|da|em|no|na) (.+)$"),
)


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "")
                   if unicodedata.category(c) != "Mn")


def estado_no_texto(texto: str) -> str:
    for estado in ESTADOS:
        if re.search(r"\b" + re.escape(estado) + r"\b", texto):
            return UF_DO_ESTADO[estado]
    return ""


def estado_no_fim(texto: str) -> str:
    """A UF quando o estado está no fim do que a categoria localiza.

    "Clubes de futebol da Paraíba" e "Fundações no interior de São Paulo" dizem
    o estado. "Clubes de futebol de Ji-Paraná" diz a cidade, e "Clubes de
    futebol da Região Metropolitana do Vale do Paraíba e Litoral Norte" diz a
    região — e cada um carrega por acidente o nome de outro estado: era assim
    que o Ji-Paraná, de Rondônia, virava clube do Paraná, e o São José de São
    José dos Campos virava da Paraíba. Exigir o estado no fim, sozinho ou
    depois de um espaço, separa os dois casos: cidade e região vêm com mais
    coisa atrás.

    O parêntese do fim é desambiguação da Wikipédia e conta das duas formas:
    em "Clubes de futebol do Distrito Federal (Brasil)" o estado está antes
    dele, e em "Clubes de futebol de Campo Grande (Mato Grosso do Sul)" é ele.
    """
    entre_parenteses = re.search(r"\(([^)]*)\)\s*$", texto)
    candidatos = [texto, re.sub(r"\s*\([^)]*\)\s*$", "", texto)]
    if entre_parenteses:
        candidatos.append(entre_parenteses[1].strip())
    for estado in ESTADOS:
        for candidato in candidatos:
            if candidato == estado or candidato.endswith(" " + estado):
                return UF_DO_ESTADO[estado]
    return ""


# Mato Grosso do Sul existe desde 11 de outubro de 1977. Antes disso Campo
# Grande e Dourados eram Mato Grosso, e é isso que a categoria de fundação de um
# clube antigo de lá diz: "Fundações em Mato Grosso em 1938" é verdade sobre o
# Operário de Campo Grande e não decide entre MT e MS. Então não vale como
# fonte, e o clube segue para a ficha, para a cidade ou para a mão.
ANO_DA_DIVISAO_DE_MATO_GROSSO = 1977


def fundacao_nao_decide(uf: str, texto: str) -> bool:
    ano = re.search(r"\b(1[6-9][0-9][0-9]|20[0-9][0-9])\b", texto)
    return bool(uf == "MT" and ano
                and int(ano[1]) <= ANO_DA_DIVISAO_DE_MATO_GROSSO)


def uf_das_categorias(categorias) -> tuple[str, str]:
    """(UF, de qual categoria veio). A ordem de PADROES é a de confiança."""
    limpas = []
    for titulo in categorias:
        texto = sem_acento(titulo).lower()
        texto = re.sub(r"^categoria:\s*", "", texto)
        if texto.startswith("!"):
            continue  # categoria de manutenção da Wikipédia, não de conteúdo
        limpas.append(texto)
    for de_onde, padrao in PADROES:
        for texto in limpas:
            achado = re.match(padrao, texto)
            if not achado:
                continue
            # A de "outra" é a categoria menos confiável e já é a última a ser
            # tentada: nela o estado pode estar em qualquer lugar do texto.
            uf = (estado_no_texto(achado[1]) if de_onde == "outra"
                  else estado_no_fim(achado[1]))
            if uf and de_onde == "fundacao" and fundacao_nao_decide(uf, texto):
                continue
            if uf:
                return uf, de_onde
    return "", ""


def categorias_em_lote(titulos):
    """{título pedido: [categorias]}, cinquenta títulos por pedido."""
    saida = {}
    for i in range(0, len(titulos), 50):
        lote = titulos[i:i + 50]
        de_para, por_titulo, adiante = {}, {}, {}
        # `cllimit=max` vale para o pedido inteiro, não por página: com
        # cinquenta títulos a lista corta no meio e a API devolve de onde
        # continuar. Sem seguir a continuação, as páginas do fim do lote
        # chegavam com uma categoria só — o Corinthians ficava sem estado.
        while True:
            resposta = api(action="query", prop="categories", cllimit="max",
                           redirects=1, titles="|".join(lote), **adiante)
            consulta = resposta["query"]
            de_para.update({d["from"]: d["to"]
                            for d in consulta.get("redirects", [])})
            de_para.update({n["from"]: n["to"]
                            for n in consulta.get("normalized", [])})
            for p in consulta.get("pages", []):
                por_titulo.setdefault(p["title"], []).extend(
                    c["title"] for c in p.get("categories", []))
            adiante = resposta.get("continue", {})
            if not adiante:
                break
        # `redirects=1` devolve o título de destino, não o pedido: sem desfazer
        # o desvio, "Gazin Porto Velho Esporte Clube" não encontra as
        # categorias de "Porto Velho Esporte Clube".
        for titulo in lote:
            alvo = titulo
            for _ in range(3):  # normalização e desvio podem se encadear
                alvo = de_para.get(alvo, alvo)
            saida[titulo] = por_titulo.get(alvo, [])
    return saida


def uf_da_ficha(artigo: str) -> str:
    """A UF pelo campo `local` da ficha do artigo: "cidade, estado, Brasil".

    Custa um pedido por clube, e por isso só vale para os que as categorias não
    resolveram — um bom terço dos artigos só tem categoria de cidade ("Clubes
    de futebol de Joinville") ou de fundação no país ("Fundações no Brasil em
    1943"), e nenhuma das duas nomeia o estado.
    """
    resposta = api(action="parse", page=artigo, prop="wikitext", section=0,
                   redirects=1)
    if "parse" not in resposta:
        return ""
    bruto = resposta["parse"]["wikitext"]
    achado = re.search(r"\|\s*local\s*=(.*)", bruto)
    if not achado:
        return ""
    texto = re.sub(r"\[\[([^\]|]*\|)?", "", achado[1]).replace("]]", "")
    return estado_no_texto(sem_acento(texto).lower())


# Alguns artigos não dizem onde o clube fica em lugar nenhum que a API alcance:
# não têm categoria de localidade nem de fundação no estado, e a ficha também
# não traz o campo `local`. O do Corinthians é o caso mais surpreendente. São
# poucos e são fatos simples, então ficam escritos aqui.
UF_A_MAO = {
    # A tabela da Série C de 1998 liga o "América-RJ" a uma página de
    # desambiguação, e não ao artigo do America Football Club. É a única linha
    # que usa esse título, e o clube que jogou foi o do Rio.
    "América Football Club": "RJ",
    "América Futebol Clube (Sergipe)": "SE",
    "Clube 15 de Novembro": "RS",               # de Campo Bom
    "Vilavelhense Futebol Clube": "ES",         # de Vila Velha
    "Votoraty Futebol Clube": "SP",             # de Votorantim
    "Centro Educativo Recreativo Associação Atlética São Mateus": "ES",
    "Centro Sportivo Capelense": "AL",
    "Cianorte Futebol Clube": "PR",
    "Club Sportivo Sergipe": "SE",
    "Clube Atlético Itapemirim": "ES",
    "Clube Atlético Votuporanguense": "SP",
    "Clube Sociedade Esportiva": "AL",          # o CSE, de Palmeira dos Índios
    "Cristal Atlético Clube": "AP",
    "Estanciano Esporte Clube": "SE",
    "Estrela do Norte Futebol Clube": "ES",
    "Interporto Futebol Clube": "TO",
    "Itumbiara Esporte Clube": "GO",
    "Manchete Futebol Clube do Recife": "PE",
    "Rio Branco Atlético Clube": "ES",
    "Rio Branco Sport Club": "PR",
    "Sociedade Esportiva Vila Aurora": "MT",
    "Sport Club Corinthians Paulista": "SP",
    "Tupynambás Futebol Clube": "MG",
    "União Esporte Clube": "MT",                # o União de Rondonópolis
    "União Esporte Clube (Rondonópolis)": "MT",  # o mesmo, por outro título
    # Fundados em Dourados antes de 11 de outubro de 1977, quando Dourados
    # ainda era Mato Grosso: a categoria de fundação diz "Mato Grosso" e está
    # certa sobre a época, mas os dois clubes são de Mato Grosso do Sul.
    "Clube Atlético Douradense": "MS",
    "Ubiratan Esporte Clube": "MS",
    # Ligação errada na fonte: numa tabela da Wikipédia o "Vasco da Gama" da
    # Copa do Brasil aponta para o clube de remo de Porto Alegre, e não para o
    # Club de Regatas Vasco da Gama. Quem jogou foi o do Rio.
    "Clube de Regatas Vasco da Gama": "RJ",
}

# Onde a categoria da Wikipédia está errada, e não só ausente. Aqui a mão
# vence a categoria, então cada linha tem de dizer quem desempatou — e quem
# desempata é o ranking da CBF, que é a autoridade sobre a federação do clube.
UF_ERRADA_NA_WIKI = {
    # O Porto é de Caruaru, Pernambuco: o artigo o diz no texto e a infobox o
    # chama de "Porto-PE". A categoria "Fundações no Paraná em 1993" é erro da
    # Wikipédia, e era a única pista de lugar que o artigo dava. O ranking de
    # 2017 da CBF o lista como Porto (PE).
    "Clube Atlético do Porto": "PE",
}

CIDADE_NA_CATEGORIA = (
    r"^clubes? (?:e sociedades )?(?:de|do) futebol (?:de|do|da) (.+)$",
    r"^esporte (?:de|em|no|na) (.+)$",
    r"^clubes? (?:de|do|da) (.+)$",
)
CIDADE_NO_TITULO = r"\(([^)]+)\)\s*$"


def pela_cidade(pendentes, por_titulo):
    """Última tentativa: achar o estado pelo artigo do município do clube.

    Sobram os clubes cuja única pista de lugar é a cidade — "Clubes de futebol
    de Joinville", "Comercial Futebol Clube (Ribeirão Preto)". O artigo do
    município diz o estado nas próprias categorias ("Municípios de Santa
    Catarina"), e todos eles cabem num pedido em lote.
    """
    candidata = {}
    for linha in pendentes:
        nomes = []
        for titulo in por_titulo.get(linha["artigo"], []):
            texto = re.sub(r"^Categoria:\s*", "", titulo)
            if texto.startswith("!"):
                continue
            for padrao in CIDADE_NA_CATEGORIA:
                achado = re.match(padrao, sem_acento(texto).lower())
                if achado and "futebol" not in achado[1]:
                    nomes.append(texto[-len(achado[1]):])
                    break
        achado = re.search(CIDADE_NO_TITULO, linha["artigo"])
        if achado:
            nomes.append(achado[1])
        if nomes:
            candidata[linha["artigo"]] = nomes

    cidades = sorted({c for nomes in candidata.values() for c in nomes})
    if not cidades:
        return
    categorias = categorias_em_lote(cidades)
    uf_da_cidade = {}
    for cidade, titulos in categorias.items():
        uf, _ = uf_das_categorias(titulos)
        if uf:
            uf_da_cidade[cidade] = uf

    for linha in pendentes:
        for cidade in candidata.get(linha["artigo"], []):
            uf = uf_da_cidade.get(cidade)
            if uf:
                linha["uf"], linha["de_onde"] = uf, "cidade"
                break


def artigos_das_fontes() -> list[str]:
    """Todo artigo de clube que a coleta citou, das duas fontes que o fazem.

    A classificação final nomeia o artigo na coluna `clube_wiki`. O
    `fases_copa.csv` o nomeia dentro da identidade, como `wiki:<artigo>` — e
    são 41 clubes que só aparecem lá, porque entraram na Copa do Brasil sem
    nunca ter tido posição final em Série nenhuma: sem ler os dois arquivos,
    eles ficavam sem UF e o `validar.py` tinha de ignorá-los.

    O `fases_copa.csv` é escrito pelo `copa.py`, que lê o `clubes.csv` que este
    arquivo escreve. Então a primeira passada vê só a classificação, e é a
    segunda — depois de um `copa.py` — que alcança os clubes de copa. Duas
    passadas bastam, e a ordem está no LEIA.md.
    """
    artigos = set()
    with open(dado("classificacao_final.csv"), encoding="utf-8") as f:
        artigos |= {l["clube_wiki"] for l in csv.DictReader(f)
                    if l["clube_wiki"]}
    copa = _pathlib.Path(dado("fases_copa.csv"))
    if copa.exists():
        with copa.open(encoding="utf-8") as f:
            for l in csv.DictReader(f):
                fonte, _, artigo = l["identidade"].partition(":")
                if fonte == "wiki" and artigo:
                    artigos.add(artigo)
    return sorted(artigos)


def main():
    artigos = artigos_das_fontes()
    print(f"{len(artigos)} artigos de clube, "
          f"{(len(artigos) + 49) // 50} pedidos")

    por_titulo = categorias_em_lote(artigos)
    linhas, pendentes = [], []
    for artigo in artigos:
        uf, de_onde = uf_das_categorias(por_titulo.get(artigo, []))
        linhas.append({"artigo": artigo, "uf": uf, "de_onde": de_onde})
        if not uf:
            pendentes.append(linhas[-1])

    print(f"categorias resolveram {len(artigos) - len(pendentes)}; "
          f"lendo a ficha de {len(pendentes)}")
    for n, linha in enumerate(pendentes, 1):
        uf = uf_da_ficha(linha["artigo"])
        if uf:
            linha["uf"], linha["de_onde"] = uf, "ficha"
        if n % 25 == 0:
            print(f"  ficha {n}/{len(pendentes)}", flush=True)
    pendentes = [l for l in linhas if not l["uf"]]
    print(f"resolvendo pela cidade: {len(pendentes)}")
    pela_cidade(pendentes, por_titulo)
    for linha in linhas:
        if not linha["uf"] and linha["artigo"] in UF_A_MAO:
            linha["uf"], linha["de_onde"] = UF_A_MAO[linha["artigo"]], "a mão"
        if linha["artigo"] in UF_ERRADA_NA_WIKI:
            linha["uf"] = UF_ERRADA_NA_WIKI[linha["artigo"]]
            linha["de_onde"] = "a mão (categoria errada)"
    sem_uf = [l["artigo"] for l in linhas if not l["uf"]]

    with open(dado("clubes.csv"), "w", encoding="utf-8", newline="") as f:
        e = csv.DictWriter(f, fieldnames=["artigo", "uf", "de_onde"])
        e.writeheader()
        e.writerows(linhas)

    de_onde = {}
    for l in linhas:
        de_onde[l["de_onde"] or "(nenhuma)"] = de_onde.get(l["de_onde"] or "(nenhuma)", 0) + 1
    print(f"clubes.csv: {len(linhas)} clubes, {len(sem_uf)} sem UF")
    print("  origem da UF:", de_onde)
    for a in sem_uf[:30]:
        print("   sem UF:", a)


if __name__ == "__main__":
    main()
