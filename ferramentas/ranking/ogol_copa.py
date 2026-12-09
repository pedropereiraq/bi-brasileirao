# -*- coding: utf-8 -*-
"""A fase alcançada na Copa do Brasil, edição por edição, pelo ogol.

A Wikipédia deixa buracos: as edições de 1989 a 1994, a de 1999 e as de 2013 e
2014 não têm classificação geral nem chave em tabela que dê para ler. O ogol
tem todas as 38, e cada clube vem com o id dele — identidade estável de
verdade, que não depende de como o nome foi escrito naquele ano.

De onde sai cada coisa:

* **a fase de cada clube** — do calendário filtrado por fase
  (`/calendario?fase_in=<id>`). Filtrar custa um pedido por fase, mas o rótulo
  vem escrito por extenso ("Oitavas de final"); o calendário inteiro traz só um
  código abreviado, e "1/16" quer dizer 2ª fase numa edição de 64 clubes e
  oitavas numa de 32. Rótulo por extenso não tem essa dúvida.
* **o campeão** — da tabela de confrontos da final, na página da edição, onde
  quem passou está em negrito. A chave mostra os dois finalistas; só o negrito
  diz qual levantou a taça.

Saída: `fases_copa_ogol.csv` com ano, fase, clube, ogol_id, slug, fase_ogol.

Uso:
    python -I ogol_copa.py             # todas as edições
    python -I ogol_copa.py 2013 2014   # só as pedidas
"""
import csv
import hashlib
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

import lxml.html

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = pathlib.Path(__file__).resolve().parent
CACHE = AQUI / "cache_ogol"
BASE = "https://www.ogol.com.br"
# O site devolve a página só para cliente que se apresenta como navegador.
CABECALHOS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 "
                   "Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
}
ESPERA = 2.0
# Quando se pede demais, o ogol responde 200 com uma página genérica de
# competições em vez da página pedida. É preciso reconhecê-la: guardá-la no
# cache como se fosse boa é pior do que falhar, porque o erro fica.
TITULO_DE_FALLBACK = "competi"

# Ano -> id da edição, do próprio seletor de edições da página da competição.
EDICOES = {
    1989: 4374, 1990: 4378, 1991: 4379, 1992: 4381, 1993: 4476, 1994: 4492,
    1995: 4497, 1996: 4627, 1997: 4640, 1998: 4658, 1999: 4674, 2000: 6399,
    2001: 6462, 2002: 6560, 2003: 10845, 2004: 10967, 2005: 10988,
    2006: 11027, 2007: 11038, 2008: 2238, 2009: 4626, 2010: 12696,
    2011: 19734, 2012: 39492, 2013: 54588, 2014: 66292, 2015: 75366,
    2016: 93524, 2017: 102810, 2018: 120540, 2019: 130357, 2020: 140824,
    2021: 153672, 2022: 161682, 2023: 172209, 2024: 183035, 2025: 195104,
    2026: 212381,
}

# Da primeira para a última, como a competição é disputada. O rótulo do ogol
# varia de ano para ano ("Quartas de Final", "Quartas-de-final"), a ordem não.
FASES = (
    (r"pr[eé]|preliminar", "preliminar"),
    (r"\b1[ªa]\b|primeira", "f1"),
    (r"\b2[ªa]\b|segunda", "f2"),
    (r"\b3[ªa]\b|terceira", "f3"),
    (r"\b4[ªa]\b|quarta\s+fase", "f4"),
    (r"\b5[ªa]\b|quinta\s+fase", "f5"),
    (r"oitavas|1/8", "oitavas"),
    (r"quartas", "quartas"),
    (r"semi|meias", "semi"),
    (r"final", "final"),
)
ORDEM = [chave for _, chave in FASES]


def limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def titulo(pagina: str) -> str:
    achado = re.search(r"<title>(.*?)</title>", pagina, re.S)
    return limpo(achado[1]) if achado else ""


def baixar(caminho: str, espera_no_titulo: str = "") -> str:
    """O HTML de uma página do ogol, guardado em disco na primeira vez."""
    CACHE.mkdir(exist_ok=True)
    arquivo = CACHE / (hashlib.sha1(caminho.encode()).hexdigest()[:16] + ".html")
    if arquivo.exists():
        return arquivo.read_text(encoding="utf-8", errors="replace")

    erros = []
    for tentativa in range(6):
        pedido = urllib.request.Request(BASE + caminho, headers=CABECALHOS)
        try:
            with urllib.request.urlopen(pedido, timeout=90) as resposta:
                texto = resposta.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            erros.append(f"HTTP {e.code}")
            time.sleep(10 * (tentativa + 1))
            continue
        except Exception as e:
            erros.append(f"{type(e).__name__}: {e}")
            time.sleep(10 * (tentativa + 1))
            continue

        nome = titulo(texto).lower()
        # O ogol responde 200 com a página de outra competição quando o pedido
        # não lhe agrada, e às vezes com uma página genérica de competições.
        # Guardar uma dessas no cache é pior do que falhar, porque o erro fica.
        if espera_no_titulo and espera_no_titulo.lower() not in nome:
            erros.append(f"fallback ({nome[:30]})")
            time.sleep(15 * (tentativa + 1))
            continue

        arquivo.write_text(texto, encoding="utf-8")
        time.sleep(ESPERA)  # cortesia; o cache evita a repetição
        return texto
    raise RuntimeError(f"falhou {caminho} | {' / '.join(erros)}")


def fase_canonica(rotulo: str) -> str:
    texto = rotulo.lower()
    for padrao, chave in FASES:
        if re.search(padrao, texto):
            return chave
    return ""


def fases_da_edicao(ano: int, edicao: int):
    """[(id da fase no calendário, rótulo, chave)], na ordem da competição."""
    pagina = baixar(f"/edicao/copa-do-brasil-{ano}/{edicao}/calendario",
                    "calend")
    arvore = lxml.html.fromstring(pagina)
    achadas = []
    for opcao in arvore.xpath('//select[@name="fase_in"]/option'):
        ident, rotulo = opcao.get("value"), limpo(opcao.text_content())
        chave = fase_canonica(rotulo)
        if ident and ident != "0" and chave:
            achadas.append((ident, rotulo, chave))
    achadas.sort(key=lambda f: ORDEM.index(f[2]))
    return achadas


def clube_da_celula(celula):
    """(slug, id no ogol, nome) de uma célula de clube do calendário."""
    for ligacao in celula.xpath(".//a[@href]"):
        achado = re.search(r"/equipe/([^/?\"]+)(?:/(\d+))?", ligacao.get("href"))
        nome = limpo(ligacao.text_content())
        if achado and nome:
            return achado[1], achado[2] or "", nome
    return None


def jogos_da_edicao(ano: int, edicao: int):
    """[(data, código da fase, [clubes])] de todos os jogos da edição.

    Sem filtrar por fase: o `fase_in` do ogol não é escopado à edição — pedir a
    fase das oitavas de 2014 devolve o calendário do Campeonato Paraense de
    1960 e tantos, e a da final devolve a II Divisão portuguesa. Só o
    calendário inteiro é confiável, e nele cada jogo traz o código da fase.
    """
    saida, pagina_n = [], 1
    while pagina_n <= 12:
        caminho = (f"/edicao/copa-do-brasil-{ano}/{edicao}/calendario"
                   f"?page={pagina_n}")
        arvore = lxml.html.fromstring(baixar(caminho, f"copa do brasil {ano}"))
        linhas = arvore.xpath('//tr[td[contains(@class,"text home")]'
                              ' and td[contains(@class,"text away")]]')
        if not linhas:
            break
        for linha in linhas:
            clubes = []
            for lado in ("home", "away"):
                celula = linha.xpath(f'./td[contains(@class,"text {lado}")]')
                achado = clube_da_celula(celula[0]) if celula else None
                if achado:
                    clubes.append(achado)
            data = linha.xpath('./td[contains(@class,"date")]/text()')
            codigo = linha.xpath('./td[contains(@class,"phase")]')
            if len(clubes) == 2:
                saida.append((limpo(data[0]) if data else "",
                              limpo(codigo[0].text_content()) if codigo else "",
                              clubes))
        # O calendário pagina de 50 em 50; página incompleta é a última.
        if len(linhas) < 50:
            break
        pagina_n += 1
    return saida


# O código que o calendário imprime em cada jogo. Nas 38 edições aparecem só
# estes doze, e todos querem dizer uma coisa só — o que torna o código melhor
# guia do que a ordem: ordenar as fases pela data do primeiro jogo erra quando
# duas se sobrepõem (em 1995 a 1ª fase começou antes da pré-eliminatória), e o
# seletor de fases da página não existe em 1991, 1992, 1996, 2000 e 2021.
CODIGOS = {
    "FP": "preliminar", "1PE": "preliminar", "2PE": "preliminar",
    "1F": "f1", "2F": "f2", "3F": "f3", "4F": "f4", "5F": "f5",
    "1/8": "oitavas", "OF": "oitavas",
    "QF": "quartas", "SF": "semi", "F": "final",
}


def conferir_com_os_rotulos(codigos, rotulos):
    """Aviso se o seletor de fases da edição não disser o mesmo que os códigos.

    O seletor nem sempre existe, mas quando existe é uma segunda opinião de
    graça: as mesmas fases, escritas por extenso.
    """
    if not rotulos:
        return ""
    pelos_codigos = {CODIGOS[c] for c in codigos if c in CODIGOS}
    pelos_rotulos = {chave for _, _, chave in rotulos}
    sobra = pelos_codigos ^ pelos_rotulos
    if sobra:
        return f"código e rótulo discordam: {sorted(sobra)}"
    return ""


def campeao_da_edicao(ano: int, edicao: int) -> str:
    """O slug do campeão: na tabela da final, quem passou está em negrito."""
    pagina = baixar(f"/edicao/copa-do-brasil-{ano}/{edicao}", "copa do brasil")
    arvore = lxml.html.fromstring(pagina)
    ident = ""
    for ligacao in arvore.xpath(f'//a[contains(@href,"/{edicao}?fase=")]'):
        if fase_canonica(limpo(ligacao.text_content())) == "final":
            achado = re.search(r"fase=(\d+)", ligacao.get("href"))
            ident = achado[1] if achado else ""
    if not ident:
        return ""

    final = lxml.html.fromstring(
        baixar(f"/edicao/copa-do-brasil-{ano}/{edicao}?fase={ident}",
               "copa do brasil"))
    for linha in final.xpath('//tr[td[contains(@class,"text home")]]'):
        for lado in ("home", "away"):
            celula = linha.xpath(f'./td[contains(@class,"text {lado}")]')
            if celula and celula[0].xpath(".//b"):
                achado = clube_da_celula(celula[0])
                if achado:
                    return achado[0]
    return ""


def fases_dos_clubes(ano: int):
    """({slug: (nome, id, fase em que caiu)}, slug do campeão, avisos)."""
    edicao = EDICOES[ano]
    jogos = jogos_da_edicao(ano, edicao)
    if not jogos:
        return {}, "", ["calendário sem jogo"]

    avisos = []
    vistos = {codigo for _, codigo, _ in jogos if codigo}
    desconhecidos = sorted(vistos - set(CODIGOS))
    if desconhecidos:
        avisos.append(f"código de fase desconhecido: {desconhecidos}")
    discordancia = conferir_com_os_rotulos(vistos, fases_da_edicao(ano, edicao))
    if discordancia:
        avisos.append(discordancia)

    alcance = {}
    sem_codigo = 0
    for _, codigo, clubes in jogos:
        chave = CODIGOS.get(codigo)
        if not chave:
            sem_codigo += 1
            continue
        for slug, ogol_id, nome in clubes:
            anterior = alcance.get(slug)
            if anterior is None or ORDEM.index(chave) > ORDEM.index(anterior[2]):
                alcance[slug] = (nome, ogol_id, chave)
    if sem_codigo:
        avisos.append(f"{sem_codigo} jogos sem código de fase")

    campeao = campeao_da_edicao(ano, edicao)
    if not campeao:
        avisos.append("campeão não identificado na tabela da final")
    elif campeao not in alcance:
        avisos.append(f"campeão {campeao!r} fora da lista de clubes")
    return alcance, campeao, avisos


ESPERADO = {"campeao": 1, "vice": 1, "semi": 2, "quartas": 4}


def main():
    anos = [int(a) for a in sys.argv[1:]] or sorted(EDICOES)
    linhas, problemas = [], []
    for ano in anos:
        try:
            alcance, campeao, avisos = fases_dos_clubes(ano)
        except Exception as e:
            problemas.append(f"CDB{ano}: {type(e).__name__}: {e}")
            print(f"  {ano}  FALHOU: {e}", flush=True)
            continue

        conta = {}
        for slug, (nome, ogol_id, chave) in alcance.items():
            fase = chave
            if chave == "final" and campeao:
                fase = "campeao" if slug == campeao else "vice"
            # Sem campeão identificado, os dois finalistas ficam como "final":
            # chamar os dois de vice seria afirmar o que não se sabe. É o caso
            # da edição de 2026 enquanto o ogol não monta a tabela da final.
            conta[fase] = conta.get(fase, 0) + 1
            linhas.append({"ano": ano, "fase": fase, "clube": nome,
                           "ogol_id": ogol_id, "slug": slug,
                           "fase_ogol": chave})

        ruim = [f"{f}={conta.get(f, 0)}" for f, n in ESPERADO.items()
                if conta.get(f, 0) != n]
        if ruim or avisos:
            problemas.append(f"CDB{ano}: {', '.join(ruim + avisos)}")
        print(f"  {ano}  {len(alcance):>3} clubes  "
              f"{' '.join(f'{k}={v}' for k, v in sorted(conta.items()))}"
              f"{'   <-- ' + ', '.join(ruim) if ruim else ''}", flush=True)

    destino = _pathlib.Path(dado("fases_copa_ogol.csv"))
    with open(destino, "w", encoding="utf-8", newline="") as f:
        e = csv.DictWriter(f, fieldnames=["ano", "fase", "clube", "ogol_id",
                                          "slug", "fase_ogol"])
        e.writeheader()
        e.writerows(sorted(linhas, key=lambda l: (l["ano"], l["clube"])))
    print(f"\n{destino.name}: {len(linhas)} linhas, "
          f"{len({l['ano'] for l in linhas})} edições")
    for p in problemas:
        print("  problema:", p)


if __name__ == "__main__":
    main()
