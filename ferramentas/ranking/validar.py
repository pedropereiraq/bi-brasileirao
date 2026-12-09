# -*- coding: utf-8 -*-
"""Confere o RNC recalculado contra o que a CBF publicou.

É o teste que diz se os dados obtidos servem. Duas conferências:

  * cada ranking de que se tem o PDF da CBF, inteiro, clube por clube
    (2017, 2021, 2022, 2023, 2025 e 2026);
  * os vinte primeiros de cada ano, contra a série que a Wikipédia mantém do
    que a CBF publicou (`rnc_oficial.csv`), com o PDF substituindo a série
    linha por linha onde há PDF.

Quem monta as campanhas e soma os rankings é `bi/rnc.py`, e quem sabe quanto
vale cada campanha é `bi/ranking.py`: aqui só se compara. A montagem mora no
pacote, e não nesta ferramenta, para que o site e esta conferência partam do
mesmo lugar — com ela aqui, o site podia publicar um ranking que a conferência
nunca viu.

    python validar.py
"""
import collections
import csv
import sys

import pathlib as _pathlib
sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))
from bi import ranking as pontos  # noqa: E402  a convenção de pontos
from bi.rnc import (  # noqa: E402  a montagem das campanhas e dos rankings
    DADOS, OUTRO_NOME, PDFS_OFICIAIS, anos_de_cada_nome, campanhas, casar,
    chave, chaves_de_2026, ler, montar, nomes_da_cbf, nomes_por_identidade,
    ranking, rebatizados, resolver,
)


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def conferir_pdf(total, ano: int):
    oficial = {}
    for linha in ler(PDFS_OFICIAIS[ano]):
        oficial[chave(linha["clube"], linha["uf"])] = (
            linha["clube"], linha["uf"], int(linha["pontos"]),
            int(linha["posicao"]))

    # Cada PDF é de um ano, e o nome que ele usa tem de cair na chave deste
    # recálculo antes da comparação — senão o mesmo clube aparece dos dois
    # lados, como se fossem dois.
    encaixados, _ = casar(set(oficial), set(total))

    def traduzido(k):
        # Uma entrada com o ano vale só nele: nomes como "Betim" voltam a ser
        # de outro clube em rankings posteriores.
        if (*k, ano) in OUTRO_NOME:
            return OUTRO_NOME[(*k, ano)]
        return OUTRO_NOME.get(k, encaixados.get(k, k))

    oficial = {traduzido(k): v for k, v in oficial.items()}

    batem, erram, so_meus = [], [], []
    for k, soma in total.items():
        if k not in oficial:
            so_meus.append((soma, k))
        elif oficial[k][2] == soma:
            batem.append(k)
        else:
            erram.append((oficial[k][3], oficial[k][0], oficial[k][1],
                          oficial[k][2], soma))
    so_oficiais = [v for k, v in oficial.items() if k not in total]

    print(f"\n=== RNC {ano} inteiro, contra o PDF da CBF ===")
    print(f"oficial: {len(oficial)} clubes | calculado: {len(total)}")
    print(f"batem exato: {len(batem)}  divergem: {len(erram)}  "
          f"só meu: {len(so_meus)}  só oficial: {len(so_oficiais)}")
    for pos, nome, uf, of, meu in sorted(erram)[:25]:
        print(f"  {pos:>4} {nome:<24} {uf}  oficial {of:>6}  meu {meu:>6}  "
              f"dif {meu - of:>+7}")
    for soma, k in sorted(so_meus, reverse=True)[:12]:
        print(f"  só meu:     {soma:>7}  {k}")
    for nome, uf, pts, pos in sorted(so_oficiais, key=lambda x: x[3])[:12]:
        print(f"  só oficial: {pts:>7}  {nome} ({uf}) — {pos}º")


def conferir_top20(todas, de_para_oficial):
    # Um PDF antigo escreve o nome antigo ("Vasco", "Bragantino"); o recálculo
    # usa o nome do ranking mais recente. Sem esta tradução o clube aparecia
    # como faltando no ano do PDF antigo.
    de_para_oficial = dict(de_para_oficial)
    de_para_oficial.update(rebatizados(anos_de_cada_nome()))
    oficial = collections.defaultdict(dict)
    for linha in ler("rnc_oficial.csv"):
        if linha["sistema"] != "RNC":
            continue
        k = chave(linha["clube"], linha["uf"])
        k = de_para_oficial.get(k, k)
        oficial[int(linha["ano"])][k] = (
            int(linha["pontos"]), int(linha["posicao"]), linha["clube"])
    # Onde há PDF, ele substitui a série da Wikipédia linha por linha.
    for ano, arquivo in PDFS_OFICIAIS.items():
        do_pdf = {}
        for linha in ler(arquivo):
            if int(linha["posicao"]) > 20:
                continue
            k = chave(linha["clube"], linha["uf"])
            do_pdf[de_para_oficial.get(k, k)] = (
                int(linha["pontos"]), int(linha["posicao"]), linha["clube"])
        oficial[ano] = do_pdf

    print("\n=== vinte primeiros de cada ano, contra o publicado ===")
    print(f"{'ano':>5} {'batem':>6} {'erram':>6} {'faltam':>7}   piores")
    for ano in sorted(oficial):
        total = ranking(todas, ano)
        batem, erram, faltam = 0, [], []
        for k, (pts, pos, nome) in oficial[ano].items():
            meu = total.get(k)
            if meu is None:
                faltam.append(nome)
            elif meu == pts:
                batem += 1
            else:
                erram.append((abs(meu - pts), nome, pts, meu))
        piores = "; ".join(f"{n} {o}->{m}"
                           for _, n, o, m in sorted(erram, reverse=True)[:3])
        print(f"{ano:>5} {batem:>6} {len(erram):>6} {len(faltam):>7}   "
              f"{piores}{' | faltam: ' + ', '.join(faltam[:3]) if faltam else ''}")


def main():
    todas, nomes, de_para, ambiguos, sem_uf = montar()
    print(f"campanhas pontuadas: {len(todas)}")
    if sem_uf:
        print(f"sem UF (ignoradas): {sum(sem_uf.values())} linhas, "
              f"{len(sem_uf)} clubes: {list(sem_uf)[:6]}")

    oficiais = chaves_de_2026()
    fora = sum(1 for k in de_para.values() if k not in oficiais)
    print(f"identidades: {len(nomes)} | fora do ranking de 2026: {fora}"
          f"{f' | ambíguas: {len(ambiguos)}' if ambiguos else ''}")
    for nome, uf, candidatos in ambiguos[:10]:
        print(f"  ambígua: {nome} ({uf}) -> {candidatos}")

    escrever_de_para(nomes, de_para, oficiais)

    # A série por ano também precisa cair na identidade oficial.
    de_para_oficial, _ = casar(
        {chave(l["clube"], l["uf"]) for l in ler("rnc_oficial.csv")}, oficiais)
    for ano in sorted(PDFS_OFICIAIS):
        conferir_pdf(ranking(todas, ano), ano)
    conferir_top20(todas, de_para_oficial)


def escrever_de_para(nomes, de_para, oficiais):
    """O de/para de identidades, para conferir à mão.

    O nome como a CBF o escreve vai na planilha porque a chave é o nome
    reduzido, e quem for conferir quer ver "Vitória da Conquista", não
    "vitoria conquista".
    """
    exibido = {chave(l["clube"], l["uf"]): l["clube"]
               for l in ler("rnc_2026.csv")}
    with open(dado("de_para_ranking.csv"), "w", encoding="utf-8",
              newline="") as f:
        e = csv.writer(f)
        e.writerow(["fonte", "identidade", "nome_fonte", "uf", "nome_cbf",
                    "chave_cbf", "no_ranking_de_2026"])
        for identidade, (nome, uf) in sorted(nomes.items()):
            alvo = de_para[identidade]
            e.writerow([identidade[0], identidade[1], nome, uf,
                        exibido.get(alvo, ""), alvo[0],
                        "sim" if alvo in oficiais else "nao"])


def detalhar(alvo: str, uf_alvo: str, ano_do_ranking: int):
    """Abre as campanhas de um clube, para conferir à mão contra o publicado."""
    linhas, _ = campanhas()
    de_para, _ = resolver(nomes_por_identidade(linhas), chaves_de_2026(),
                          nomes_da_cbf())
    soma = 0
    for identidade, nome, uf, ano, comp, valor in sorted(
            linhas, key=lambda l: (l[3], l[4])):
        if de_para[identidade] != (alvo, uf_alvo):
            continue
        p = pontos.peso(ano_do_ranking, ano)
        if not p:
            continue
        soma += valor * p
        print(f"  {comp}{ano}  {nome:<24} {uf}  {valor:>4} x{p} = "
              f"{valor * p:>5}   [{identidade[1][:38]}]")
    print(f"  total {soma}")


if __name__ == "__main__":
    main()
