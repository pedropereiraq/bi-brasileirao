"""Os clubes brasileiros em cada Copa Libertadores de 2001 a 2012.

De 2001 a 2012 o clube que disputava a Libertadores não entrava na Copa do
Brasil, e a CBF lhe dava no ranking os pontos das quartas de final. Para
aplicar essa regra falta uma coisa só: saber quem esteve na Libertadores em
cada um desses anos. É o que este coletor faz.

Fonte: a seção "Equipes classificadas" do artigo de cada edição na Wikipédia.
A tabela é a mesma nas doze edições — uma linha por clube, com a bandeira do
país em célula de `rowspan` — e o HTML renderizado pela API normaliza as
diferenças de escrita entre os anos.

Saída: `libertadores_br.csv` com ano, clube, artigo, uf.

Uso:
    python libertadores.py          # as doze edições
    python libertadores.py 2005     # só uma, para conferir
"""
import csv
import re
import sys
import unicodedata

import lxml.html

sys.path.insert(0, ".")
import pathlib as _pathlib  # noqa: E402

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
from wiki_api import html_do_artigo  # noqa: E402

DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# A isenção vigorou de 2001 a 2012, e em 2013 alcançou um último clube: ver
# ANOS_DA_ISENCAO em bi/ranking.py. Antes e depois disso o clube da Libertadores
# jogava a Copa do Brasil, e não há nada a coletar. Quem decide se a linha
# rende pontos é o copa.py, que só credita quem não aparece na copa do ano.
ANOS = range(2001, 2014)
NIVEL = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
COLUNAS = ["ano", "clube", "artigo", "uf"]


def limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "")
                   if unicodedata.category(c) != "Mn")


def tabelas_das_equipes(html: str):
    """As tabelas-folha da seção "Equipes classificadas"."""
    arvore = lxml.html.fromstring(html)
    dentro, nivel, achadas = False, 99, []
    for elemento in arvore.iter():
        marca = elemento.tag.lower() if isinstance(elemento.tag, str) else ""
        if marca in NIVEL:
            titulo = sem_acento(limpo(elemento.text_content())).lower()
            if "equipes" in titulo and "classificad" in titulo:
                dentro, nivel = True, NIVEL[marca]
            elif dentro and NIVEL[marca] <= nivel:
                dentro = False
        elif dentro and marca == "table" and not elemento.xpath(".//table"):
            achadas.append(elemento)
    return achadas


def e_do_brasil(celula) -> bool:
    """A célula de país é a do Brasil? Vale a bandeira e vale o texto.

    O `{{BRA}}` renderiza bandeira mais link para Brasil; em alguns anos a
    célula traz só o nome. O "(5 vagas)" em letra miúda vem no mesmo td, por
    isso a comparação é por conteúdo, não por igualdade.
    """
    if celula.xpath('.//a[@href="/wiki/Brasil"]'):
        return True
    if celula.xpath('.//img[contains(@alt,"Brazil") or contains(@alt,"Brasil")]'):
        return True
    return "brasil" in sem_acento(limpo(celula.text_content())).lower()


def artigo_do_clube(celula):
    """(artigo, nome exibido) do primeiro link de clube da célula."""
    for ligacao in celula.xpath(".//a[@href]"):
        destino = ligacao.get("href", "")
        if "/wiki/" not in destino or "redlink" in destino:
            continue
        artigo = ligacao.get("title") or limpo(ligacao.text_content())
        nome = limpo(ligacao.text_content()) or artigo
        if artigo and "Ficheiro:" not in artigo and "Arquivo:" not in artigo:
            return artigo, nome
    return "", ""


def brasileiros_da_edicao(ano: int):
    """(artigo, nome) de cada clube brasileiro da edição, e os avisos."""
    html = html_do_artigo(f"Copa Libertadores da América de {ano}")
    saida, avisos = [], []
    for tabela in tabelas_das_equipes(html):
        # A célula de país manda em várias linhas pelo rowspan: enquanto ela
        # vale, a linha começa já na coluna do clube.
        restam, do_brasil = 0, False
        for linha in tabela.xpath(".//tr"):
            celulas = linha.xpath("./td|./th")
            if not celulas:
                continue
            if restam == 0:
                if len(celulas) < 2:
                    continue
                do_brasil = e_do_brasil(celulas[0])
                restam = int(celulas[0].get("rowspan") or 1)
                celula_do_clube = celulas[1]
            else:
                celula_do_clube = celulas[0]
            restam -= 1
            if not do_brasil:
                continue
            artigo, nome = artigo_do_clube(celula_do_clube)
            if artigo:
                saida.append((artigo, nome))
            else:
                avisos.append(f"{ano}: linha sem clube — "
                              f"{limpo(celula_do_clube.text_content())[:40]!r}")
    vistos, unicos = set(), []
    for artigo, nome in saida:
        if artigo not in vistos:
            vistos.add(artigo)
            unicos.append((artigo, nome))
    return unicos, avisos


def uf_dos_artigos():
    with open(dado("clubes.csv"), encoding="utf-8") as f:
        return {l["artigo"]: l["uf"] for l in csv.DictReader(f)}


def main():
    pedidos = [int(a) for a in sys.argv[1:]] or list(ANOS)
    uf_de = uf_dos_artigos()
    linhas, avisos = [], []
    for ano in pedidos:
        clubes, problemas = brasileiros_da_edicao(ano)
        avisos += problemas
        for artigo, nome in clubes:
            uf = uf_de.get(artigo, "")
            if not uf:
                avisos.append(f"{ano}: sem UF para {artigo!r}")
            linhas.append({"ano": ano, "clube": nome, "artigo": artigo,
                           "uf": uf})
        print(f"  {ano}  {len(clubes):2} clubes  "
              f"{', '.join(n for _, n in clubes)}")

    with open(dado("libertadores_br.csv"), "w", encoding="utf-8",
              newline="") as f:
        e = csv.DictWriter(f, fieldnames=COLUNAS)
        e.writeheader()
        e.writerows(linhas)
    anos = sorted({l["ano"] for l in linhas})
    print(f"libertadores_br.csv: {len(linhas)} linhas, {len(anos)} edições "
          f"({anos[0]}–{anos[-1]})" if anos else "nada coletado")
    for aviso in avisos:
        print("  aviso:", aviso)


if __name__ == "__main__":
    main()
