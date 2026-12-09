# -*- coding: utf-8 -*-
"""A série oficial do ranking, ano a ano, do que a CBF publicou.

Para os gráficos de evolução, a fonte certa não é o ranking recalculado: é o que
a CBF publicou em cada dezembro. Só o de 2026 veio em PDF da própria CBF; dos
anteriores não achei o arquivo oficial (as federações estaduais espelham alguns,
o Internet Archive está fora do ar e os endereços das notícias antigas da CBF
não são adivinháveis). A Wikipédia mantém os vinte primeiros de cada ano, com
pontos e UF, e é essa a série que dá para usar hoje — top 20, de 2012 a 2026.

O ranking de 2012 ainda é do sistema antigo (2003–2012), de outra escala; de
2013 em diante é o RNC. A coluna `sistema` marca a diferença.

Saída: `rnc_oficial.csv` com ano, posicao, clube, uf, pontos, sistema.
"""
import csv
import re
import sys

import lxml.html

sys.path.insert(0, ".")
from wiki_api import html_do_artigo  # noqa: E402

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ARTIGO = ("Lista dos 20 primeiros colocados do Ranking Nacional de Clubes "
          "por ano")
UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
       "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
       "SE", "SP", "TO"}
NIVEL = ("h1", "h2", "h3", "h4", "h5", "h6")


def limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def inteiro(texto: str):
    texto = re.sub(r"[^\d]", "", limpo(texto))
    return int(texto) if texto else None


def partes_uf(celula: str):
    """As UFs da célula, ou nada se a célula não for de UF.

    Empate no topo vem numa linha só: em 2018, Palmeiras e Cruzeiro dividiram o
    1º lugar com 15.288 pontos cada, e a Wikipédia escreveu "Palmeiras e
    Cruzeiro" / "SP e MG" na mesma linha. Quem lê só uma UF por célula perde os
    dois.
    """
    partes = [p.strip() for p in celula.split(" e ")]
    return partes if partes and all(p in UFS for p in partes) else []


def linhas_da_tabela(tabela, ano: int):
    """Uma linha por clube. As colunas se acham pela UF, não pela ordem.

    Nas três primeiras posições a Wikipédia põe uma célula a mais, com o ícone
    da medalha, e a contagem de colunas muda de linha para linha. A UF é a
    âncora: o nome do clube é a célula antes dela, e os pontos vêm depois.
    """
    saida = []
    for linha in tabela.xpath(".//tr"):
        celulas = [limpo(c.text_content()) for c in linha.xpath("./th|./td")]
        onde_uf = next((i for i, c in enumerate(celulas) if partes_uf(c)), None)
        if onde_uf is None or onde_uf == 0:
            continue
        posicao = inteiro(celulas[0])
        ufs = partes_uf(celulas[onde_uf])
        clubes = [c.strip() for c in celulas[onde_uf - 1].split(" e ")]
        pontos = next((inteiro(c) for c in celulas[onde_uf + 1:]
                       if inteiro(c) is not None), None)
        if posicao is None or pontos is None or len(clubes) != len(ufs):
            continue
        for clube, uf in zip(clubes, ufs):
            if not clube:
                continue
            saida.append({"ano": ano, "posicao": posicao, "clube": clube,
                          "uf": uf, "pontos": pontos,
                          "sistema": "RNC" if ano >= 2013
                                     else "ranking 2003-2012"})
    return saida


def main():
    arvore = lxml.html.fromstring(html_do_artigo(ARTIGO))
    ano_atual, todas = None, []
    for elemento in arvore.iter():
        marca = elemento.tag.lower() if isinstance(elemento.tag, str) else ""
        if marca in NIVEL:
            achado = re.search(r"para\s+(20\d\d)", limpo(elemento.text_content()))
            ano_atual = int(achado[1]) if achado else None
        elif (ano_atual and marca == "table"
              and not elemento.xpath(".//table")):
            novas = linhas_da_tabela(elemento, ano_atual)
            if novas:
                todas += novas
                ano_atual = None  # só a primeira tabela da seção é o ranking

    with open(dado("rnc_oficial.csv"), "w", encoding="utf-8", newline="") as f:
        e = csv.DictWriter(f, fieldnames=["ano", "posicao", "clube", "uf",
                                          "pontos", "sistema"])
        e.writeheader()
        e.writerows(todas)

    anos = sorted({l["ano"] for l in todas})
    print(f"rnc_oficial.csv: {len(todas)} linhas, {len(anos)} anos "
          f"({anos[0]}–{anos[-1]})")
    for ano in anos:
        do_ano = [l for l in todas if l["ano"] == ano]
        lider = min(do_ano, key=lambda l: l["posicao"])
        print(f"  {ano}  {len(do_ano):>2} clubes  líder: "
              f"{lider['clube']} ({lider['uf']}) {lider['pontos']}")


if __name__ == "__main__":
    main()
