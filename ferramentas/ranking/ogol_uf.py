"""A UF de cada clube, lida da ficha do clube no ogol.

O calendário do ogol não diz de onde o clube é: só grude a UF no nome quando
precisa desambiguar ("Botafogo-PB"). A ficha do clube, essa sim, traz o estado
em campo próprio — é o dado de origem, não um palpite por semelhança de nome.

Entrada: `fases_copa_ogol.csv` (slug e id de cada clube).
Saída:   `ogol_uf.csv` com slug, clube, uf, estado.

Uso:
    python ogol_uf.py                 # os clubes que ainda não têm UF no CSV
    python ogol_uf.py todos           # todos os clubes do arquivo
    python ogol_uf.py princesa kabure # só esses slugs

Cada ficha vai para o mesmo cache de páginas do ogol_copa.py, então repetir a
rodada não custa rede.
"""
import csv
import re
import sys

import lxml.html

import pathlib as _pathlib

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
from ogol_copa import baixar  # noqa: E402  (mesmo cache, mesma cortesia)

DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)


ESTADOS = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM",
    "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "espirito santo": "ES", "goias": "GO", "maranhao": "MA",
    "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG",
    "para": "PA", "paraiba": "PB", "parana": "PR", "pernambuco": "PE",
    "piaui": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR",
    "santa catarina": "SC", "sao paulo": "SP", "sergipe": "SE",
    "tocantins": "TO",
}


# A ficha de alguns poucos slugs antigos o ogol já não serve: /equipe/sorriso-ec
# responde com um clube norueguês, com e sem id. Aqui a UF vem de fora, com a
# justificativa anotada — e a conferência da ficha continua valendo para todos
# os outros.
A_MAO = {
    "sorriso-ec": ("MT", "Sorriso é cidade de Mato Grosso, e as duas "
                         "agremiações de lá (Sorriso EC, de 1985, e Sorriso "
                         "FC) são mato-grossenses"),
}


def sem_acento(texto: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def canonico(html: str) -> str:
    """O slug que a própria ficha diz ser o dela.

    O ogol responde a /equipe/<slug>/<id> com *alguma* ficha, mesmo quando o
    par não existe: pedir sorriso-ec/15433 devolve um clube norueguês. Sem
    conferir o canônico, a UF lida seria de outro clube.
    """
    achado = re.search(r'rel="canonical"[^>]*href="[^"]*/equipe/([^/"]+)', html)
    return achado[1] if achado else ""


def nome_da_ficha(html: str) -> str:
    arvore = lxml.html.fromstring(html)
    for rotulo in arvore.xpath('//span[contains(@class,"card-data__label")]'):
        if sem_acento(rotulo.text_content()).strip().lower() == "nome":
            valor = rotulo.getparent().xpath(
                './/span[contains(@class,"card-data__value")]')
            if valor:
                return valor[0].text_content().strip()
    return ""


def corresponde(nome_do_calendario: str, nome_na_ficha: str) -> bool:
    """O nome curto do calendário cabe no nome de registro da ficha?

    "At. Acreano" e "Atlético Acreano" são o mesmo clube com slug trocado; o
    que não pode é a ficha falar de outro clube. Basta que cada palavra do
    nome curto comece alguma palavra do nome longo.
    """
    def partes(texto):
        texto = re.sub(r"[^a-z0-9 ]", " ", sem_acento(texto).lower())
        return [p for p in texto.split() if len(p) > 1]

    curto, longo = partes(nome_do_calendario), partes(nome_na_ficha)
    return bool(curto) and bool(longo) and all(
        any(p.startswith(c) or c.startswith(p) for p in longo) for c in curto)


def estado_da_ficha(html: str) -> str:
    """O estado que a ficha declara, como o ogol o escreve."""
    arvore = lxml.html.fromstring(html)
    for rotulo in arvore.xpath('//span[contains(@class,"card-data__label")]'):
        if "estado" != sem_acento(rotulo.text_content()).strip().lower():
            continue
        valor = rotulo.getparent().xpath(
            './/span[contains(@class,"card-data__value")]')
        if valor:
            return valor[0].text_content().strip()
    # Reserva: o próprio endereço de estado, se o bloco mudar de forma.
    achado = re.search(r'/estado/([a-z-]+)"', html)
    return achado[1].replace("-", " ") if achado else ""


def clubes_do_csv():
    """(slug, clube, id, tem_uf) de cada clube do arquivo do ogol."""
    vistos = {}
    with open(dado("fases_copa_ogol.csv"), encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            vistos.setdefault(linha["slug"],
                              (linha["clube"], linha["ogol_id"]))
    return vistos


def sem_uf_no_merge():
    """Os clubes que o fases_copa.csv deixou sem UF — o que falta localizar."""
    faltam = set()
    with open(dado("fases_copa.csv"), encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            if linha["fonte"] == "ogol" and not linha["uf"]:
                faltam.add(linha["identidade"].removeprefix("ogol:"))
    return faltam


def main():
    todos = clubes_do_csv()
    ja = {}
    if _pathlib.Path(dado("ogol_uf.csv")).exists():
        with open(dado("ogol_uf.csv"), encoding="utf-8") as f:
            ja = {l["slug"]: l for l in csv.DictReader(f)}

    pedidos = [a for a in sys.argv[1:] if a != "todos"]
    if pedidos:
        alvos = [s for s in pedidos if s in todos]
        if len(alvos) != len(pedidos):
            print("fora do arquivo:", sorted(set(pedidos) - set(alvos)))
    elif "todos" in sys.argv[1:]:
        alvos = sorted(todos)
    else:
        # Os que faltam no merge mais os que já estão no arquivo: relê de graça
        # os que estão em cache e não perde nenhum ao reescrever o CSV.
        alvos = sorted((sem_uf_no_merge() | set(ja)) & set(todos))

    print(f"{len(alvos)} fichas a ler")
    for slug in alvos:
        clube, ogol_id = todos[slug]
        caminho = f"/equipe/{slug}/{ogol_id}" if ogol_id else f"/equipe/{slug}"
        # Toda ficha de clube tem "Elenco" no título; a página genérica que o
        # ogol devolve quando não gosta do pedido, não. É o que separa as duas.
        html = baixar(caminho, espera_no_titulo="elenco")
        ficha, nome = canonico(html), nome_da_ficha(html)
        confere = ficha == slug or corresponde(clube, nome)
        estado = estado_da_ficha(html) if confere else ""
        uf = ESTADOS.get(sem_acento(estado).lower().strip(), "")
        if not uf and slug in A_MAO:
            uf, estado = A_MAO[slug][0], "a mão: " + A_MAO[slug][1]
        ja[slug] = {"slug": slug, "clube": clube, "uf": uf, "estado": estado,
                    "ficha": ficha, "nome": nome if confere else ""}
        aviso = "" if confere or uf else \
            f"<-- ficha de outro clube: {nome or ficha}"
        print(f"  {clube:22} {slug:26} {estado or '?':20} "
              f"{uf or '?'} {aviso}")

    linhas = [ja[s] for s in sorted(ja)]
    with open(dado("ogol_uf.csv"), "w", encoding="utf-8", newline="") as f:
        e = csv.DictWriter(f, fieldnames=["slug", "clube", "uf", "estado",
                                          "ficha", "nome"])
        e.writeheader()
        e.writerows(linhas)
    sem = [l["slug"] for l in linhas if not l["uf"]]
    print(f"ogol_uf.csv: {len(linhas)} clubes, {len(sem)} sem UF {sem[:10]}")


if __name__ == "__main__":
    main()
