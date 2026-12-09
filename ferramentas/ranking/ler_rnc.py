# -*- coding: utf-8 -*-
"""Lê o PDF oficial do RNC (Ranking Nacional dos Clubes) numa tabela.

O PDF traz duas metades por página, lado a lado, cada uma com as colunas
Pos. / Clube / Fed. / Pontos / Dif. / Var. A leitura é por **caractere e
coordenada**, e não por palavra: quando o nome do clube transborda na coluna da
federação, a extração por palavra devolve coisas como `Red Bull BragantinoSP` e
`Princesa do SolimõeAsM` (nome e UF intercalados letra a letra). Pela coluna em
que cada caractere está, nome e UF saem inteiros.

Saída: `rnc_<ano>.csv` com posicao, clube, uf, pontos.
"""
import csv
import re
import sys

import pdfplumber

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COLUNAS = ["pos", "clube", "fed", "pontos", "dif", "var"]


def inteiro(texto):
    texto = re.sub(r"[^\d-]", "", texto or "")
    return int(texto) if re.match(r"^-?\d+$", texto) else None


UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
       "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
       "SE", "SP", "TO"}


def nome_e_uf(coluna_nome: str, coluna_fed: str):
    """Separa nome e UF mesmo quando o nome transborda na coluna da federação.

    `Princesa do Solimões` com `AM` sai do PDF como nome `Princesa do Solimõ` e
    federação `eAsM`: as letras das duas colunas se alternam na mesma faixa de
    x. As maiúsculas da sobra são a UF; o resto é o fim do nome, na ordem em que
    estava.
    """
    nome = re.sub(r"\s+", " ", coluna_nome).strip()
    fed = coluna_fed.strip()
    if fed in UFS:
        return nome, fed
    sigla = "".join(c for c in fed if c.isupper())
    if sigla in UFS:
        resto = "".join(c for c in fed if not c.isupper())
        return re.sub(r"\s+", " ", nome + resto).strip(), sigla
    return nome, ""


def gabaritos(documento):
    """Para cada metade: onde começa o nome, e onde fica a coluna da federação.

    Sai do próprio documento. Os números são alinhados à direita, então o começo
    das colunas do cabeçalho não serve de fronteira para eles — mas serve para o
    nome, e a coluna da federação se revela sozinha: é onde moram as siglas de
    duas letras. Medir em vez de supor evita acertar na mão uma coordenada que o
    próximo PDF muda.
    """
    posicoes, ufs = [], []
    for pagina in documento.pages:
        palavras = pagina.extract_words()
        titulos = sorted((p for p in palavras if p["text"] == "Pos."),
                         key=lambda p: p["x0"])
        if len(titulos) == 2:
            posicoes.append(titulos)
        ufs += [p for p in palavras if re.fullmatch(r"[A-Z]{2}", p["text"])]
    if not posicoes or not ufs:
        return []

    # O cabeçalho "Pos." delimita a coluna da colocação; o nome do clube começa
    # logo depois dela. O cabeçalho "Clube" não serve: ele é recuado em relação
    # ao texto que encabeça, e cortaria as primeiras letras de cada nome.
    saida = []
    for lado in (0, 1):
        de = min(p[lado]["x0"] for p in posicoes) - 6
        ate = max(p[lado]["x1"] for p in posicoes) + 3
        saida.append({"de": de, "nome": ate})
    for lado in (0, 1):
        proximos = [p for p in ufs if (p["x0"] > saida[1]["de"]) == bool(lado)]
        if not proximos:
            return []
        # Nome de clube também pode ser duas maiúsculas, e uma sigla dessas
        # perdida na coluna do nome puxaria a fronteira para a esquerda. A
        # coluna verdadeira é onde está a maioria: fica o que cai perto da
        # mediana.
        meio = sorted(p["x0"] for p in proximos)[len(proximos) // 2]
        proximos = [p for p in proximos if abs(p["x0"] - meio) <= 6]
        saida[lado]["fed_de"] = min(p["x0"] for p in proximos) - 2
        saida[lado]["fed_ate"] = max(p["x1"] for p in proximos) + 2
    return saida


# A colocação, o nome e a diferença nem sempre são desenhados na mesma altura:
# nos PDFs de 2017 a colocação cai ~1,5 pt abaixo do nome. Arredondar o `top`
# por uma grade fixa (`round(top / 4)`) às vezes cortava a linha no meio dessa
# folga, e o clube saía sem colocação. Então as linhas vêm do próprio desenho:
# alturas vizinhas até FOLGA_DA_LINHA pt são a mesma linha.
FOLGA_DA_LINHA = 4


def linhas_da_pagina(pagina):
    """Devolve uma função que diz em que linha mora cada altura da página."""
    alturas = sorted({round(c["top"], 2) for c in pagina.chars})
    grupos, atual = [], []
    for altura in alturas:
        if atual and altura - atual[-1] > FOLGA_DA_LINHA:
            grupos.append(atual)
            atual = []
        atual.append(altura)
    if atual:
        grupos.append(atual)
    de_para = {altura: i for i, grupo in enumerate(grupos) for altura in grupo}
    centros = [sum(g) / len(g) for g in grupos]

    def linha_de(top):
        chave = round(top, 2)
        if chave in de_para:
            return de_para[chave]
        # Uma palavra pode ter `top` próprio, fora da lista dos caracteres:
        # fica na linha de centro mais perto.
        return min(range(len(centros)), key=lambda i: abs(centros[i] - chave))

    return linha_de


def linhas_do_pdf(caminho):
    """Uma linha por clube: (posicao, clube, uf, pontos)."""
    saida = []
    with pdfplumber.open(caminho) as documento:
        gabarito = gabaritos(documento)
        if not gabarito:
            raise RuntimeError("não reconheci o desenho do PDF do RNC")
        for pagina in documento.pages:
            linha_de = linhas_da_pagina(pagina)
            por_linha = {}
            for c in pagina.chars:
                por_linha.setdefault(linha_de(c["top"]), []).append(c)
            palavras_por_linha = {}
            for p in pagina.extract_words():
                palavras_por_linha.setdefault(linha_de(p["top"]), []).append(p)

            for chave in sorted(por_linha):
                for lado, medida in enumerate(gabarito):
                    limite = gabarito[1]["de"] if lado == 0 else 10_000
                    comeco = medida["de"]
                    def no_lado(x):
                        return comeco <= x < limite
                    pedacos = {"pos": "", "clube": "", "fed": ""}
                    for c in sorted(por_linha[chave], key=lambda c: c["x0"]):
                        centro = (c["x0"] + c["x1"]) / 2
                        if not no_lado(centro):
                            continue
                        if centro < medida["nome"]:
                            pedacos["pos"] += c["text"]
                        elif centro < medida["fed_de"]:
                            pedacos["clube"] += c["text"]
                        elif centro < medida["fed_ate"]:
                            pedacos["fed"] += c["text"]
                    # Os pontos vêm da palavra, não da coluna: alinhados à
                    # direita, eles atravessariam qualquer fronteira fixa.
                    numeros = [p["text"] for p in
                               sorted(palavras_por_linha.get(chave, []),
                                      key=lambda p: p["x0"])
                               if medida["fed_ate"] <= p["x0"] and no_lado(p["x0"])]
                    posicao = inteiro(pedacos["pos"])
                    clube, fed = nome_e_uf(pedacos["clube"], pedacos["fed"])
                    valor = inteiro(numeros[0]) if numeros else None
                    if posicao is None or valor is None or not clube or not fed:
                        continue
                    saida.append((posicao, clube, fed, valor))
    return saida


def main():
    caminho = sys.argv[1] if len(sys.argv) > 1 else (
        "pdf/RNC_Ranking_Nacional_dos_Clubes_2026_27e24418e7.pdf")
    ano = (re.search(r"(20\d\d)", caminho) or ["", "2026"])[1]
    linhas = sorted(linhas_do_pdf(caminho), key=lambda l: (l[0], l[1]))
    destino = dado(f"rnc_{ano}.csv")
    with open(destino, "w", encoding="utf-8", newline="") as f:
        e = csv.writer(f)
        e.writerow(["posicao", "clube", "uf", "pontos"])
        e.writerows(linhas)

    posicoes = [l[0] for l in linhas]
    saltos = [(i + 1, p) for i, p in enumerate(posicoes)
              if i and p != posicoes[i - 1] and p != i + 1]
    print(f"{destino}: {len(linhas)} clubes, posição máxima {max(posicoes)}")
    print("primeiros:", linhas[:3])
    print("últimos:", linhas[-3:])
    print("saltos na colocação:", saltos[:6] or "nenhum")


if __name__ == "__main__":
    main()
