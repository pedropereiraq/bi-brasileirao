# -*- coding: utf-8 -*-
"""Mostra como a seção de classificação de uma edição está montada no HTML."""
import re
import sys

import lxml.html

sys.path.insert(0, ".")
from wiki_api import html_do_artigo, edicoes  # noqa: E402

NIVEL = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}


def secoes(html: str):
    """Pares (título, elementos) de cada seção de nível 2 do artigo."""
    arvore = lxml.html.fromstring(html)
    atual, saida = None, []
    for elemento in arvore.iter():
        marca = elemento.tag.lower() if isinstance(elemento.tag, str) else ""
        if marca in NIVEL:
            titulo = re.sub(r"\s+", " ", elemento.text_content()).strip()
            atual = (titulo, NIVEL[marca], [])
            saida.append(atual)
        elif atual is not None and marca == "table":
            atual[2].append(elemento)
    return saida


def classificacao(html: str):
    """A seção de classificação geral/final, com as tabelas dela."""
    achadas = [s for s in secoes(html)
               if "lassifica" in s[0] and ("eral" in s[0] or "inal" in s[0])]
    return achadas


def mostrar(comp, ano, titulo, limite=14):
    html = html_do_artigo(titulo)
    for nome, nivel, tabelas in classificacao(html):
        print(f"### {comp}{ano} · h{nivel} · {nome} · {len(tabelas)} tabela(s)")
        for t in tabelas[:2]:
            for linha in t.xpath(".//tr")[:limite]:
                celulas = linha.xpath("./th|./td")
                partes = []
                for c in celulas:
                    texto = re.sub(r"\s+", " ", c.text_content()).strip()
                    vao = c.get("colspan")
                    partes.append((f"[{vao}]" if vao else "") + texto[:34])
                print("   ", " | ".join(partes))
            print("   ---")


if __name__ == "__main__":
    alvos = set(sys.argv[1:]) or {"C2025", "D2025", "CDB2025"}
    for comp, ano, titulo in edicoes():
        if f"{comp}{ano}" in alvos:
            mostrar(comp, ano, titulo)
