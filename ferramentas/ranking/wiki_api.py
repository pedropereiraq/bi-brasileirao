# -*- coding: utf-8 -*-
"""Leitura da API da Wikipédia em português, com cache em disco.

O cache é o que torna a extração repetível sem martelar a API: cada URL vira um
arquivo, e rodar de novo não pede nada à rede.
"""
import hashlib
import json
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

AQUI = pathlib.Path(__file__).resolve().parent
CACHE = AQUI / "cache"
CACHE.mkdir(exist_ok=True)
API = "https://pt.wikipedia.org/w/api.php?"
AGENTE = "bi-brasileirao/1.0 (coleta de tabelas de classificação)"


def api(**parametros):
    parametros.setdefault("format", "json")
    parametros.setdefault("formatversion", "2")
    url = API + urllib.parse.urlencode(parametros)
    arquivo = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if arquivo.exists():
        return json.loads(arquivo.read_text(encoding="utf-8"))

    erros = []
    for tentativa in range(8):
        pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
        try:
            with urllib.request.urlopen(pedido, timeout=120) as resposta:
                dados = json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            erros.append(f"HTTP {e.code}")
            # 429 é a API pedindo calma: respeitar o Retry-After, e crescer.
            espera = int(e.headers.get("Retry-After") or 0) if e.code == 429 else 0
            time.sleep(max(espera, 15 * (tentativa + 1)) if e.code == 429
                       else 3 * (tentativa + 1))
            continue
        except Exception as e:
            erros.append(f"{type(e).__name__}: {e}")
            time.sleep(3 * (tentativa + 1))
            continue
        arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        time.sleep(1.2)  # cortesia; o cache evita a repetição
        return dados

    raise RuntimeError("falhou " + url[:140] + " | " + " / ".join(erros))


def existem(titulos):
    """Dos títulos pedidos, os que a Wikipédia tem (seguindo redirecionamento)."""
    achados = {}
    for i in range(0, len(titulos), 40):
        lote = titulos[i:i + 40]
        consulta = api(action="query", titles="|".join(lote), redirects=1)["query"]
        presentes = {p["title"] for p in consulta.get("pages", [])
                     if not p.get("missing")}
        de_para = {d["from"]: d["to"] for d in consulta.get("redirects", [])}
        for titulo in lote:
            alvo = de_para.get(titulo, titulo)
            if alvo in presentes:
                achados[titulo] = alvo
    return achados


def titulos_possiveis():
    fora = []
    for ano in range(1981, 2027):
        fora.append(("C", ano,
                     f"Campeonato Brasileiro de Futebol de {ano} - Série C"))
    for ano in range(2009, 2027):
        fora.append(("D", ano,
                     f"Campeonato Brasileiro de Futebol de {ano} - Série D"))
    for ano in range(1989, 2027):
        fora.append(("CDB", ano, f"Copa do Brasil de Futebol de {ano}"))
    # Série A e Série B de 1998 a 2005. O canônico do BI tem os jogos desde
    # 1937, mas a posição final sai da camada derivada, que é da era dos pontos
    # corridos com 20 clubes (2006 em diante) — e o ranking de 2003 já precisa
    # da edição de 1998. De 2006 em diante quem manda é o BI.
    for ano in range(1998, 2006):
        fora.append(("A", ano, f"Campeonato Brasileiro de Futebol de {ano}"))
        fora.append(("B", ano,
                     f"Campeonato Brasileiro de Futebol de {ano} - Série B"))
    return fora


def edicoes():
    """As edições que têm artigo, como (competição, ano, título do artigo)."""
    possiveis = titulos_possiveis()
    presentes = existem([t for _, _, t in possiveis])
    return [(c, a, presentes[t]) for c, a, t in possiveis if t in presentes]


def html_do_artigo(titulo: str) -> str:
    """O HTML já renderizado do artigo. Uma chamada por edição, e fica em cache."""
    return api(action="parse", page=titulo, prop="text", redirects=1,
               disabletoc=1)["parse"]["text"]
