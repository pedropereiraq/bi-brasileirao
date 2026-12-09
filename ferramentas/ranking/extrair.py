# -*- coding: utf-8 -*-
"""Extrai a classificação final de cada edição de Série C, Série D e Copa do Brasil.

A fonte é o HTML já renderizado da Wikipédia em português: renderizado, e não o
wikitexto, porque ao longo de quarenta anos as tabelas foram escritas de três
maneiras diferentes (wikitable à mão, `{{col-begin}}` com duas metades e o módulo
`Sports table`) e todas elas desembocam no mesmo HTML — uma tabela com uma linha
por clube. Um extrator só, então, em vez de três.

Saída: `classificacao_final.csv`, uma linha por clube por edição.
"""
import csv
import re
import sys
import unicodedata

import lxml.html

sys.path.insert(0, ".")
from wiki_api import edicoes, html_do_artigo  # noqa: E402

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# "geral" ou "final" tem de vir logo depois de "classificação": a Série D de
# 2014 e de 2015 tem duas seções que uma busca solta pegaria juntas —
# "Classificação para a fase final", que numera os primeiros de grupo de 1 a 8 e
# os segundos de 9 em diante, e a "Classificação geral", que é a que vale. As
# duas somadas davam dois clubes em cada posição.
_GERAL_OU_FINAL = re.compile(r"classifica\S*\s+(geral|final)\b")

# A seção chamada só "Classificação", sem adjetivo nenhum, também serve — é
# assim que as Séries A de 2003 a 2005 publicam a tabela única dos pontos
# corridos. Mas só vale em nível de artigo (h2): dentro de uma fase de grupos,
# cada grupo tem a sua "Classificação" em h3 ou h4, e aceitá-las traria a
# edição inteira repartida em pedaços, com um primeiro colocado por grupo.
_SO_CLASSIFICACAO = "classificacao"
NIVEL_DE_ARTIGO = 2

NIVEL = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
COLUNAS = ["competicao", "ano", "posicao", "clube_wiki", "clube_exibido",
           "fase", "pts", "j", "v", "e", "d", "gp", "gc", "artigo"]


def limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def secao_de_classificacao(html: str):
    """As tabelas-folha da seção de classificação geral/final do artigo.

    Tabela-folha é tabela que não contém outra: é o que descarta o invólucro de
    duas colunas do `{{col-begin}}`, que de outro modo entregaria cada clube
    duas vezes.
    """
    arvore = lxml.html.fromstring(html)
    dentro, nivel_secao, tabelas = False, 99, []
    for elemento in arvore.iter():
        marca = elemento.tag.lower() if isinstance(elemento.tag, str) else ""
        if marca in NIVEL:
            titulo = sem_acento(limpo(elemento.text_content())).lower()
            e_alvo = bool(_GERAL_OU_FINAL.match(titulo)) or (
                titulo == _SO_CLASSIFICACAO and NIVEL[marca] <= NIVEL_DE_ARTIGO)
            if e_alvo:
                dentro, nivel_secao = True, NIVEL[marca]
            elif dentro and NIVEL[marca] <= nivel_secao:
                dentro = False
        elif dentro and marca == "table" and not elemento.xpath(".//table"):
            tabelas.append(elemento)
    return tabelas


def numero(texto: str):
    texto = limpo(texto).replace("−", "-").replace("º", "").replace(".", "")
    m = re.match(r"^[+-]?\d+$", texto)
    return int(texto) if m else None


def clube_da_celula(celula):
    """O artigo do clube e o nome exibido. O artigo é a chave estável."""
    for ligacao in celula.xpath(".//a[@href]"):
        destino = ligacao.get("href", "")
        if "/wiki/" not in destino or "redlink" in destino:
            continue
        titulo = ligacao.get("title") or ""
        if titulo.startswith(("Ficheiro:", "Arquivo:", "Imagem:", "File:")):
            continue
        texto = limpo(ligacao.text_content())
        if texto:
            return titulo or texto, texto
    texto = limpo(celula.text_content())
    texto = re.sub(r"\s*\((?:C|R|P|A|M|E)\)\s*$", "", texto)
    return "", texto


def linhas_da_edicao(comp: str, ano: int, titulo: str):
    """Uma linha por clube. Posição empatada entra repetida, como na fonte.

    Clube que divide a colocação com outro aparece na Wikipédia como uma célula
    de posição com `rowspan` — a linha de baixo vem sem a coluna da posição. Sem
    tratar isso, metade dos eliminados nas fases iniciais da Copa do Brasil se
    perdia em silêncio.
    """
    tabelas = secao_de_classificacao(html_do_artigo(titulo))
    fase, vistos, saida = "", set(), []

    for n_tabela, tabela in enumerate(tabelas):
        herdada, devendo = None, 0
        for linha in tabela.xpath(".//tr"):
            celulas = linha.xpath("./th|./td")
            if not celulas:
                continue
            # Linha de um só vão largo: é o rótulo da fase que vem abaixo.
            if len(celulas) == 1 and int(celulas[0].get("colspan") or 1) > 1:
                rotulo = limpo(celulas[0].text_content())
                if rotulo and not re.match(r"(?i)classifica", rotulo):
                    fase = rotulo
                devendo = 0
                continue

            pos = numero(celulas[0].text_content())
            if pos is not None and pos >= 1:
                devendo = int(celulas[0].get("rowspan") or 1) - 1
                herdada = pos
                coluna_clube = 1
            elif devendo > 0 and herdada is not None:
                devendo -= 1
                pos, coluna_clube = herdada, 0
            else:
                continue
            if len(celulas) <= coluna_clube:
                continue

            artigo_clube, exibido = clube_da_celula(celulas[coluna_clube])
            exibido = re.sub(r"\s*\((?:C|R|P|A|M|E)\)\s*$", "", exibido)
            if not exibido:
                continue
            chave = (pos, sem_acento(exibido).lower())
            if chave in vistos:
                continue
            vistos.add(chave)

            numeros = [numero(c.text_content())
                       for c in celulas[coluna_clube + 1:coluna_clube + 8]]
            numeros += [None] * (7 - len(numeros))
            saida.append({
                "competicao": comp, "ano": ano, "posicao": pos,
                "clube_wiki": artigo_clube, "clube_exibido": exibido,
                "fase": fase,
                "pts": numeros[0], "j": numeros[1], "v": numeros[2],
                "e": numeros[3], "d": numeros[4], "gp": numeros[5],
                "gc": numeros[6], "artigo": titulo,
                "_tabela": n_tabela,
            })
    return uma_tabela_so(comp, saida)


def uma_tabela_so(comp: str, linhas):
    """Quando as tabelas da seção não formam uma lista limpa, fica uma só.

    Alguns artigos têm duas seções "Classificação" no mesmo nível — a da fase e
    a geral — e somá-las dá a mesma edição em dobro. A escolha fica com a
    **maior** tabela, que é a que tem cara de classificação da edição, e só se
    ela, sozinha, formar as posições de 1 a N sem repetir.

    Ser a maior é o que importa, e não ser a maior entre as limpas: na Série B
    de 2001 as duas tabelas limpas são os grupos de 14, e a da edição inteira —
    com 28 clubes — é a que a extração não consegue ler. Ficar com um grupo
    seria dar a um 7º de grupo os pontos de um 7º do Brasil.
    """
    def sem_marca(ls):
        return [{k: v for k, v in l.items() if k != "_tabela"} for l in ls]

    if comp not in POR_POSICAO or lista_limpa(linhas):
        return sem_marca(linhas)

    por_tabela = [[l for l in linhas if l["_tabela"] == n]
                  for n in sorted({l["_tabela"] for l in linhas})]
    maior = max(por_tabela, key=len)
    if lista_limpa(maior):
        return sem_marca(maior)
    return sem_marca(linhas)   # o main() descarta e anota o motivo


# A tabela de pontos do Brasileirão é por posição, então a classificação só
# serve se for uma lista limpa: as posições de 1 a N, cada uma uma vez. Artigo
# com duas seções "Classificação" (fase e geral), ou artigo compartilhado por
# duas séries — a Copa João Havelange de 2000 é A, B e C ao mesmo tempo —
# entrega a mesma edição em dobro, e meia edição é pior que nenhuma: some com o
# dobro e fica a lacuna, que está anotada no LEIA.md.
# Na Copa do Brasil é diferente: lá o que pontua é a fase, e a posição que a
# Wikipédia publica empata de propósito, então ela passa como está.
POR_POSICAO = ("A", "B", "C", "D")


def lista_limpa(linhas) -> bool:
    posicoes = sorted(l["posicao"] for l in linhas)
    clubes = {l["clube_wiki"] for l in linhas}
    return (posicoes == list(range(1, len(linhas) + 1))
            and len(clubes) == len(linhas))


def main():
    todas, resumo = [], []
    for comp, ano, titulo in edicoes():
        linhas = linhas_da_edicao(comp, ano, titulo)
        posicoes = sorted(l["posicao"] for l in linhas)
        # Invariante da colocação com empate: antes da posição p há p-1 clubes.
        # Vale com ou sem empate, e é o que pega linha perdida no meio.
        buraco = ""
        for i, p in enumerate(posicoes):
            if i and p != posicoes[i - 1] and p != i + 1:
                buraco = f"salto em {p} (esperado {i + 1})"
                break
        if linhas and comp in POR_POSICAO and not lista_limpa(linhas):
            buraco = (buraco or f"{len(linhas)} linhas para "
                      f"{len({l['clube_wiki'] for l in linhas})} clubes") \
                + " — descartada"
            linhas = []
        resumo.append((comp, ano, len(linhas), buraco))
        todas.extend(linhas)

    with open(dado("classificacao_final.csv"), "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUNAS)
        escritor.writeheader()
        escritor.writerows(todas)

    print(f"{len(todas)} linhas em {len(resumo)} edições\n")
    print(f"{'ed':>8} {'clubes':>7}  observação")
    for comp, ano, n, buraco in resumo:
        if n == 0 or buraco:
            print(f"{comp+str(ano):>8} {n:>7}  {buraco or 'SEM TABELA'}")
    print("\nedições sem problema aparente:",
          sum(1 for _, _, n, b in resumo if n and not b))


if __name__ == "__main__":
    main()
