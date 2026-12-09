# -*- coding: utf-8 -*-
"""Lê a fase alcançada por cada clube na chave de mata-mata da Copa do Brasil.

As edições de 2009 a 2014 (e as mais antigas) não têm seção de classificação
geral no artigo: só a seção "Confrontos", com a chave desenhada numa tabela
larga. A fase de cada clube sai da geometria: a chave põe cada rodada numa faixa
de colunas, e o cabeçalho diz qual rodada é cada faixa. A fase em que o clube
caiu é, então, a faixa mais à direita em que o nome dele aparece — quem perdeu
na segunda fase não aparece nas oitavas.

Para isso a tabela tem de ser remontada em grade: as células da chave usam
`colspan` e `rowspan` à larga, e a posição de uma célula na linha do HTML não é
a coluna dela na tela.
"""
import re
import sys

import lxml.html

sys.path.insert(0, ".")
from wiki_api import html_do_artigo  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

NIVEL = ("h1", "h2", "h3", "h4", "h5", "h6")
# Da esquerda para a direita, como a chave desenha. O rótulo da Wikipédia varia
# ("Oitavas-de-final", "Oitavas de final"), a ordem não.
FASES_DA_CHAVE = (
    (r"\b(primeira|1\s*[ª°a])\s*fase", "f1"),
    (r"\b(segunda|2\s*[ª°a])\s*fase", "f2"),
    (r"\b(terceira|3\s*[ª°a])\s*fase", "f3"),
    (r"\b(quarta|4\s*[ª°a])\s*fase", "f4"),
    (r"\b(quinta|5\s*[ª°a])\s*fase", "f5"),
    (r"oitavas", "oitavas"),
    (r"quartas", "quartas"),
    (r"semi", "semi"),
    # "Finais", no plural, não contém "final": o cabeçalho da última faixa
    # escapava, e os dois finalistas caíam na faixa das semifinais.
    (r"fina", "final"),
)


def limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def sem_acento(texto: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texto or "")
                   if unicodedata.category(c) != "Mn")


def grade(tabela):
    """A tabela remontada: lista de linhas, cada uma com (coluna, célula).

    É o algoritmo normal de grade de tabela HTML. Sem ele, `rowspan` desloca
    tudo que vem abaixo e a coluna lida não é a coluna real.
    """
    pendentes, saida = {}, []
    for numero, linha in enumerate(tabela.xpath(".//tr")):
        ocupadas = {c for c, (ate, _) in pendentes.items() if ate > numero}
        atual, coluna = [], 0
        for celula in linha.xpath("./th|./td"):
            while coluna in ocupadas:
                coluna += 1
            largura = int(celula.get("colspan") or 1)
            altura = int(celula.get("rowspan") or 1)
            atual.append((coluna, celula))
            for c in range(coluna, coluna + largura):
                ocupadas.add(c)
                if altura > 1:
                    pendentes[c] = (numero + altura, celula)
            coluna += largura
        saida.append(atual)
    return saida


def faixas_do_cabecalho(linhas):
    """(coluna inicial, fase) de cada faixa da chave, lido do cabeçalho.

    O cabeçalho é a primeira linha em que duas ou mais células nomeiam fases da
    chave — nenhum outro trecho da tabela faz isso.
    """
    for numero, atual in enumerate(linhas):
        achadas = []
        for coluna, celula in atual:
            texto = sem_acento(limpo(celula.text_content())).lower()
            if not texto:
                continue
            for padrao, chave in FASES_DA_CHAVE:
                if re.search(padrao, texto):
                    achadas.append((coluna, chave))
                    break
        if len(achadas) >= 3:
            return sorted(achadas), numero
    return [], -1


def fase_da_coluna(faixas, coluna: int) -> str:
    atual = ""
    for inicio, chave in faixas:
        if coluna >= inicio:
            atual = chave
        else:
            break
    return atual


def clube_da_celula(celula):
    """(artigo, nome) se a célula nomeia um clube; nada se for placar ou vazia."""
    texto = limpo(celula.text_content())
    texto = re.sub(r"\s*\(\s*[\dp.·]*\s*\)\s*$", "", texto).strip()
    if not texto or re.fullmatch(r"[\d\s–\-x×:().]+", texto):
        return None
    for ligacao in celula.xpath(".//a[@href]"):
        destino = ligacao.get("href", "")
        if "/wiki/" in destino and "redlink" not in destino:
            titulo = ligacao.get("title") or ""
            if titulo.startswith(("Ficheiro:", "Arquivo:", "Imagem:", "File:")):
                continue
            nome = limpo(ligacao.text_content())
            if nome:
                return titulo or nome, nome
    return "", texto


def chave_do_artigo(titulo: str):
    """A tabela da chave: a maior tabela-folha da seção de confrontos."""
    arvore = lxml.html.fromstring(html_do_artigo(titulo))
    dentro, candidatas = False, []
    for elemento in arvore.iter():
        marca = elemento.tag.lower() if isinstance(elemento.tag, str) else ""
        if marca in NIVEL:
            texto = sem_acento(limpo(elemento.text_content())).lower()
            dentro = bool(re.search(r"confronto|chave|fase final|mata",
                                    texto))
        elif dentro and marca == "table" and not elemento.xpath(".//table"):
            candidatas.append(elemento)
    if not candidatas:
        return None
    return max(candidatas, key=lambda t: len(t.xpath(".//tr")))


def fases_dos_clubes(titulo: str):
    """{nome do clube: (artigo, fase mais à direita em que aparece)}."""
    tabela = chave_do_artigo(titulo)
    if tabela is None:
        return {}, []
    linhas = grade(tabela)
    faixas, cabecalho = faixas_do_cabecalho(linhas)
    if not faixas:
        return {}, []
    ordem = [chave for _, chave in faixas]
    alcance = {}
    # A linha do cabeçalho e o que vem antes dela não têm clube: ler "1ª fase"
    # como se fosse um time somava seis clubes inexistentes por edição.
    for atual in linhas[cabecalho + 1:]:
        for coluna, celula in atual:
            achado = clube_da_celula(celula)
            if not achado:
                continue
            artigo, nome = achado
            fase = fase_da_coluna(faixas, coluna)
            if not fase:
                continue
            anterior = alcance.get(nome)
            if anterior is None or ordem.index(fase) > ordem.index(anterior[1]):
                alcance[nome] = (artigo or (anterior[0] if anterior else ""),
                                 fase)
            elif artigo and not anterior[0]:
                alcance[nome] = (artigo, anterior[1])
    return alcance, ordem


def main():
    for ano in [int(a) for a in sys.argv[1:]] or list(range(2009, 2015)):
        titulo = f"Copa do Brasil de Futebol de {ano}"
        alcance, ordem = fases_dos_clubes(titulo)
        if not alcance:
            print(f"CDB{ano}: não achei a chave")
            continue
        contagem = {}
        for _, fase in alcance.values():
            contagem[fase] = contagem.get(fase, 0) + 1
        print(f"CDB{ano}: {len(alcance)} clubes | faixas {ordem}")
        print("        ", {f: contagem.get(f, 0) for f in ordem})


if __name__ == "__main__":
    main()
