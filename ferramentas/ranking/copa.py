# -*- coding: utf-8 -*-
"""A fase alcançada por cada clube em cada edição da Copa do Brasil.

Para o ranking, a Copa do Brasil não entra por posição, e sim por fase: a
convenção da CBF paga por "eliminado nas oitavas", "eliminado na terceira
fase", e assim por diante. Este módulo junta as duas maneiras de descobrir a
fase, porque os artigos da Wikipédia mudaram de formato no meio do caminho:

  * de 2015 em diante (e em 2004, 2007 e 2008) o artigo traz uma seção de
    classificação geral, com os clubes já agrupados por fase — basta traduzir o
    rótulo;
  * nas outras edições só existe a chave de mata-mata, e a fase sai da
    geometria dela (ver `chaves.py`).

O campeão e o vice saem da ficha do artigo, não da chave: a chave mostra os dois
finalistas, mas não diz qual levantou a taça.

Saída: `fases_copa.csv` com ano, fase, clube_wiki, clube_exibido, fonte.
"""
import collections
import csv
import pathlib
import re
import sys

sys.path.insert(0, ".")
import pathlib as _pathlib
sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))
from bi import ranking as pontos  # a convenção de pontos mora no BI
from chaves import fases_dos_clubes, limpo  # noqa: E402

import pathlib as _pathlib  # noqa: E402

# Todos os CSVs do ranking moram em dados/ranking: a pasta é a mesma para quem
# gera e para quem lê, então não existem duas cópias para divergir. Só os caches
# de páginas baixadas ficam aqui, ao lado das ferramentas.
DADOS = _pathlib.Path(__file__).resolve().parents[2] / "dados" / "ranking"


def dado(nome):
    return str(DADOS / nome)

from wiki_api import api, edicoes  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COLUNAS = ["ano", "fase", "clube", "uf", "identidade", "fonte"]


def finalistas(titulo: str) -> tuple[str, str]:
    """(campeão, vice) pela ficha do artigo.

    A ficha escreve o clube como `{{Futebol Palmeiras}}`; o nome está no próprio
    nome do modelo. `limpar_wiki` apaga o modelo inteiro, então a leitura aqui é
    sobre o wikitexto cru.
    """
    bruto = api(action="parse", page=titulo, prop="wikitext", section=0,
                redirects=1).get("parse", {}).get("wikitext", "")
    saida = []
    for campo in ("campe", "vice"):
        achado = re.search(r"\|\s*" + campo + r"[^=\n]*=\s*(.+)", bruto)
        valor = achado[1] if achado else ""
        modelo = re.search(r"\{\{\s*Futebol\s+([^}|]+)", valor)
        if modelo:
            saida.append(limpo(modelo[1]))
            continue
        ligacao = re.search(r"\[\[([^\]|]+)", valor)
        saida.append(limpo(ligacao[1]) if ligacao else "")
    return saida[0], saida[1]


def pela_classificacao(linhas_do_csv):
    """As edições cujo artigo já agrupa os clubes por fase."""
    saida = []
    for linha in linhas_do_csv:
        if linha["competicao"] != "CDB":
            continue
        chave = pontos.fase(linha["fase"])
        if not chave:
            continue
        saida.append({"ano": int(linha["ano"]), "fase": chave,
                      "clube_wiki": linha["clube_wiki"],
                      "clube_exibido": linha["clube_exibido"],
                      "fonte": "classificacao"})
    return saida


def pela_chave(ano: int, titulo: str):
    """As edições em que só a chave de mata-mata existe."""
    alcance, ordem = fases_dos_clubes(titulo)
    if not alcance:
        return [], "sem chave"
    campeao, _ = finalistas(titulo)
    # A chave mostra os dois finalistas lado a lado, mas não quem ganhou. O
    # campeão é o finalista que a ficha nomeia — e a comparação tem de ser pelo
    # melhor casamento, não pelo primeiro: em 2008 o campeão foi o Sport, e
    # "Sport" também está no nome do artigo do outro finalista ("Sport Club
    # Corinthians Paulista"), o que fazia os dois virarem campeões.
    final = [(nome, artigo) for nome, (artigo, fase) in alcance.items()
             if fase == "final"]
    notas = sorted(((nota(nome, artigo, campeao), nome) for nome, artigo in final),
                   reverse=True)
    vencedor = notas[0][1] if notas and notas[0][0] > 0 and (
        len(notas) == 1 or notas[0][0] > notas[1][0]) else None

    saida = []
    for nome, (artigo, fase) in alcance.items():
        if fase == "final":
            fase = "campeao" if nome == vencedor else "vice"
        saida.append({"ano": ano, "fase": fase, "clube_wiki": artigo,
                      "clube_exibido": nome, "fonte": "chave"})
    aviso = ""
    if sum(1 for l in saida if l["fase"] == "campeao") != 1:
        aviso = f"campeão indefinido (ficha diz {campeao!r})"
    return saida, aviso


def nota(nome: str, artigo: str, referencia: str) -> int:
    """Quanto o clube se parece com o nome da ficha: 3 igual, 2 contido no nome
    exibido, 1 contido no título do artigo, 0 nada."""
    if not referencia:
        return 0
    alvo = pontos.sem_acento(referencia).lower()
    exibido = pontos.sem_acento(nome).lower()
    if alvo == exibido:
        return 3
    if alvo in exibido:
        return 2
    if artigo and alvo in pontos.sem_acento(artigo).lower():
        return 1
    return 0


UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
       "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
       "SE", "SP", "TO"}


def reduzido(nome: str) -> str:
    """O nome sem acento, sem caixa, sem sufixo de UF e sem razão social."""
    texto = pontos.sem_acento(nome).lower()
    texto = re.sub(r"[\s-]*\(?\b[a-z]{2}\)?\s*$", " ", texto)
    texto = re.sub(r"[^a-z0-9 ]", " ", texto)
    texto = re.sub(r"\b(futebol|clube|esporte|esportivo|associacao|atletica|"
                   r"sociedade|recreativa|regatas|e|de|do|da|dos|das|ec|fc|"
                   r"sc|ac|aa|sa)\b", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def uf_grudada(nome: str) -> str:
    """A UF grudada no fim do nome, se houver: "América-RN", "SÃO PAULO (SP)"."""
    achado = re.search(r"[-\s]\(?([A-Za-z]{2})\)?\s*$", nome or "")
    return achado[1].upper() if achado and achado[1].upper() in UFS else ""


def mapa_de_uf():
    """(uf por artigo, uf por nome reduzido) — para localizar o clube do ogol.

    O ogol não dá a UF em coluna, mas o nome dele costuma trazê-la grudada
    quando faz diferença ("Rio Branco-AC", "América-RN", "Botafogo-PB"). Fica
    valendo, então, a convenção que todas as fontes seguem: *nome nu é o clube
    que não precisa de desambiguação*. O mapa só aceita nome nu — "Fluminense"
    entra pelo do Rio, e o do Piauí fica de fora porque se escreve com a UF.

    As fontes entram em ordem de autoridade sobre esse nome nu: primeiro as
    listas da própria CBF, depois a Série A e a Série B do canônico do BI,
    depois a Série C e a Série D da Wikipédia. Fonte de trás não sobrepõe o que
    a de frente já decidiu.

    Nas listas da CBF a UF é coluna, não sufixo: lá todos os nomes vêm nus e
    três clubes se chamam "Botafogo". Quem fica com o nome nu é o de mais
    pontos no ranking — é esse que a imprensa, e o ogol, escrevem sem UF. Nas
    outras duas fontes, nome que serve a duas UFs não localiza nada e sai.
    """
    por_artigo = {}
    with open(dado("clubes.csv"), encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            if linha["uf"]:
                por_artigo[linha["artigo"]] = linha["uf"]

    def do_csv(arquivo, campo_do_nome, campo_da_uf):
        with open(dado(arquivo), encoding="utf-8") as f:
            return [(l[campo_do_nome], l[campo_da_uf])
                    for l in csv.DictReader(f)]

    def pelos_pontos(arquivo):
        """O dono do nome nu é quem tem mais pontos naquela lista."""
        melhor = {}
        with open(dado(arquivo), encoding="utf-8") as f:
            for linha in csv.DictReader(f):
                chave, uf = reduzido(linha["clube"]), linha["uf"]
                ponto = int(linha["pontos"])
                if chave and uf and ponto > melhor.get(chave, (-1, ""))[0]:
                    melhor[chave] = (ponto, uf)
        return {chave: uf for chave, (_, uf) in melhor.items()}

    # "SÃO PAULO (SP)": o canônico do BI traz a UF entre parênteses em todo
    # mundo, não só em quem precisa; o que fica é nome nu.
    do_bi = []
    with open(dado("ab_todos.csv"), encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            achado = re.match(r"(.+?)\s*\(([A-Z]{2})\)\s*$", linha["equipe"])
            if achado:
                do_bi.append((achado[1], achado[2]))

    da_wiki = [(nome, por_artigo.get(artigo, ""))
               for nome, artigo in do_csv("classificacao_final.csv",
                                          "clube_exibido", "clube_wiki")]

    def sem_ambiguidade(fonte):
        desta, ambiguos = {}, set()
        for nome, uf in fonte:
            chave = reduzido(nome)
            if not uf or not chave or uf_grudada(nome):
                continue
            if desta.setdefault(chave, uf) != uf:
                ambiguos.add(chave)
        for chave in ambiguos:
            desta.pop(chave, None)
        return desta

    por_nome = {}
    for mapa in (pelos_pontos("rnc_2026.csv"), pelos_pontos("rnc_oficial.csv"),
                 sem_ambiguidade(do_bi), sem_ambiguidade(da_wiki)):
        for chave, uf in mapa.items():
            por_nome.setdefault(chave, uf)
    return por_artigo, por_nome


def fichas_do_ogol():
    """A UF que a ficha do clube no ogol declara, por slug (do ogol_uf.py)."""
    if not pathlib.Path(dado("ogol_uf.csv")).exists():
        return {}
    with open(dado("ogol_uf.csv"), encoding="utf-8") as f:
        return {l["slug"]: l["uf"] for l in csv.DictReader(f) if l["uf"]}


def uf_do_ogol(nome: str, slug: str, por_nome, fichas=()) -> str:
    """A ficha do clube primeiro, que é dado de origem; depois a UF grudada no
    nome, que é convenção do próprio ogol; só então o mapa de nomes."""
    if slug in (fichas or {}):
        return fichas[slug]
    for candidato in (nome, slug):
        if uf_grudada(candidato):
            return uf_grudada(candidato)
    return por_nome.get(reduzido(nome), "")


def pelo_ogol(caminho, anos_a_cobrir, por_nome):
    """As edições que o ogol fecha e a Wikipédia não."""
    if not pathlib.Path(caminho).exists():
        return [], ["fases_copa_ogol.csv não existe; rode ogol_copa.py"]
    fichas = fichas_do_ogol()
    saida, sem_uf = [], collections.Counter()
    with open(caminho, encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            ano = int(linha["ano"])
            if ano not in anos_a_cobrir:
                continue
            # A fase preliminar fica com o nome dela. A observação i) da
            # convenção (Rev. 050) diz que de 2013 a 2015 a Copa do Brasil
            # teve uma preliminar "(Acre x Espírito Santo)" e que quem foi
            # eliminado nela ganhou 10 pontos, não os 25 da primeira fase — e
            # os clubes são exatamente esses: Atlético-AC em 2013 e 2015, Real
            # Noroeste em 2014. Antes de 2013 a preliminar era outra coisa, de
            # muitos clubes, e a convenção não lhe dá pontuação: essas linhas
            # ficam sem valor e o validar.py as ignora.
            fase = linha["fase"]
            uf = uf_do_ogol(linha["clube"], linha["slug"], por_nome, fichas)
            if not uf:
                sem_uf[linha["clube"]] += 1
            saida.append({"ano": ano, "fase": fase,
                          "clube": linha["clube"], "uf": uf,
                          "identidade": "ogol:" + linha["slug"],
                          "fonte": "ogol"})
    avisos = ([f"ogol sem UF em {len(sem_uf)} clubes: {sorted(sem_uf)}"
               " — rode ogol_uf.py para ler a ficha deles"] if sem_uf else [])
    return saida, avisos


# O outro bônus da Tabela 3: 280 pontos para o campeão da Sul-Americana que
# não disputou a Copa do Brasil, até 2016. Um caso só em toda a série — o São
# Paulo em 2013, campeão da Sul-Americana de 2012 —, e por isso ele está
# escrito aqui em vez de sair de uma coleta: o Internacional, campeão de 2008,
# jogou a Copa do Brasil em 2008 e em 2009, e a Chapecoense, campeã de 2016,
# cai fora do alcance da regra. Os outros campeões do período não são
# brasileiros. A linha só é emitida se o clube de fato não aparecer na edição.
CAMPEAO_DA_SULAMERICANA_FORA_DA_COPA = (
    {"ano": 2013, "clube": "São Paulo", "uf": "SP",
     "artigo": "São Paulo Futebol Clube"},
)


def pelo_bonus_da_sulamericana(ja_coletadas):
    """O campeão da Sul-Americana que não disputou a Copa do Brasil."""
    jogaram = {(l["ano"], reduzido(l["clube"]), l["uf"]) for l in ja_coletadas}
    saida, tambem_na_copa = [], []
    for caso in CAMPEAO_DA_SULAMERICANA_FORA_DA_COPA:
        chave = (caso["ano"], reduzido(caso["clube"]), caso["uf"])
        if chave in jogaram:
            tambem_na_copa.append(f"{caso['ano']} {caso['clube']}")
            continue
        saida.append({"ano": caso["ano"], "fase": pontos.FASE_DA_SULAMERICANA,
                      "clube": caso["clube"], "uf": caso["uf"],
                      "identidade": "wiki:" + caso["artigo"],
                      "fonte": "sulamericana"})
    avisos = ([f"campeão da Sul-Americana que jogou a copa, sem bônus: "
               f"{tambem_na_copa}"] if tambem_na_copa else [])
    return saida, avisos


def pela_isencao(ja_coletadas, por_artigo):
    """Quem ficou fora da Copa do Brasil por estar na Libertadores.

    De 2001 a 2012 o clube da Libertadores não entrava na Copa do Brasil e a
    CBF lhe dava os pontos das quartas de final. A linha entra aqui com fase
    `libertadores` — dizendo o que é, e não fingindo uma fase que ele não
    jogou. Quem jogou as duas competições no mesmo ano pontua pela fase, como
    todo mundo, e não ganha nada por isso.
    """
    if not pathlib.Path(dado("libertadores_br.csv")).exists():
        return [], ["libertadores_br.csv não existe; rode libertadores.py"]

    jogaram = collections.defaultdict(set)
    for linha in ja_coletadas:
        jogaram[linha["ano"]].add((reduzido(linha["clube"]), linha["uf"]))

    saida, tambem_na_copa, sem_uf = [], [], []
    with open(dado("libertadores_br.csv"), encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            ano, clube = int(linha["ano"]), linha["clube"]
            if ano not in pontos.ANOS_DA_ISENCAO:
                continue
            uf = linha["uf"] or por_artigo.get(linha["artigo"], "")
            if not uf:
                sem_uf.append(f"{ano} {clube}")
                continue
            if (reduzido(clube), uf) in jogaram[ano]:
                tambem_na_copa.append(f"{ano} {clube}")
                continue
            saida.append({"ano": ano, "fase": pontos.FASE_DA_ISENCAO,
                          "clube": clube, "uf": uf,
                          "identidade": "wiki:" + linha["artigo"],
                          "fonte": "libertadores"})
    avisos = []
    if tambem_na_copa:
        avisos.append(f"{len(tambem_na_copa)} clubes da Libertadores também "
                      f"jogaram a Copa do Brasil (pontuam pela fase): "
                      f"{tambem_na_copa}")
    if sem_uf:
        avisos.append(f"isenção sem UF em {len(sem_uf)}: {sem_uf}")
    return saida, avisos


ESPERADO = {"campeao": 1, "vice": 1, "semi": 2, "quartas": 4}


def fecha(linhas) -> bool:
    """Se a edição tem a forma de um mata-mata: um campeão, um vice, dois
    semifinalistas e quatro nas quartas."""
    conta = collections.Counter(l["fase"] for l in linhas)
    return all(conta.get(f, 0) == n for f, n in ESPERADO.items())


def encaixa(a: str, b: str) -> bool:
    """Se um nome é o começo ou o fim do outro, contado em palavras."""
    x, y = a.split(), b.split()
    if not x or not y:
        return False
    if len(x) > len(y):
        x, y = y, x
    return y[:len(x)] == x or y[-len(x):] == x


def marcar_a_preliminar(linhas):
    """Devolve à fase preliminar o nome dela, nos anos em que ela pontuou.

    A Wikipédia junta a preliminar à primeira fase — em 2015 ela conta 41
    clubes na primeira fase, com o do jogo preliminar dentro —, e a convenção
    separa as duas: a preliminar de 2013 a 2015 vale 10 pontos, a primeira fase
    vale 25. Quem sabe qual clube jogou a preliminar é o ogol, que as separa.
    Então o rótulo vem dele, mesmo quando a campanha veio da Wikipédia; é o que
    alcança o Atlético-AC de 2015, o único caso que não vinha pelo ogol.
    """
    caminho = pathlib.Path(dado("fases_copa_ogol.csv"))
    if not caminho.exists():
        return
    preliminares = []
    with caminho.open(encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            ano = int(linha["ano"])
            if (linha["fase"] == "preliminar"
                    and ano in pontos.ANOS_COM_PRELIMINAR_DA_COPA):
                preliminares.append((ano, reduzido(linha["clube"]),
                                     uf_grudada(linha["clube"])))

    # As duas fontes escrevem o mesmo clube de dois jeitos ("Atlético-AC" no
    # ogol, "Atlético Acreano" na Wikipédia), então o casamento é por palavra,
    # dentro do mesmo ano — e só vale se um candidato só casar.
    for ano, nome, uf in preliminares:
        casam = [l for l in linhas
                 if l["ano"] == ano and (not uf or l["uf"] == uf)
                 and encaixa(nome, reduzido(l["clube"]))]
        if len(casam) == 1:
            casam[0]["fase"] = "preliminar"


def main():
    por_artigo, por_nome = mapa_de_uf()

    with open(dado("classificacao_final.csv"), encoding="utf-8") as f:
        prontas = pela_classificacao(list(csv.DictReader(f)))
    tem_classificacao = {l["ano"] for l in prontas}

    todas, avisos = list(prontas), []
    for comp, ano, titulo in edicoes():
        if comp != "CDB" or ano in tem_classificacao:
            continue
        novas, aviso = pela_chave(ano, titulo)
        todas += novas
        if aviso or not novas:
            avisos.append(f"CDB{ano}: {aviso or 'nada extraído'}")

    # Normaliza as duas leituras da Wikipédia para o mesmo formato.
    da_wiki = [{"ano": l["ano"], "fase": l["fase"],
                "clube": l["clube_exibido"],
                "uf": por_artigo.get(l["clube_wiki"], ""),
                "identidade": "wiki:" + l["clube_wiki"],
                "fonte": l["fonte"]} for l in todas]
    marcar_a_preliminar(da_wiki)

    # O ogol entra onde a Wikipédia não fecha: as edições de 1989 a 1994, a de
    # 1999 e as de 2013 e 2014.
    por_ano = collections.defaultdict(list)
    for linha in da_wiki:
        por_ano[linha["ano"]].append(linha)
    todos_os_anos = set(por_ano) | set(range(1989, 2027))
    faltam = {ano for ano in todos_os_anos if not fecha(por_ano.get(ano, []))}

    do_ogol, avisos_ogol = pelo_ogol(dado("fases_copa_ogol.csv"), faltam, por_nome)
    avisos += avisos_ogol
    ogol_por_ano = collections.defaultdict(list)
    for linha in do_ogol:
        ogol_por_ano[linha["ano"]].append(linha)
    cobertos = {ano for ano, linhas in ogol_por_ano.items() if fecha(linhas)}
    todas = [l for l in da_wiki if l["ano"] not in cobertos] + \
            [l for l in do_ogol if l["ano"] in cobertos]
    print(f"a Wikipédia não fechou {len(faltam)} edições; "
          f"o ogol fechou {len(cobertos)}: {sorted(cobertos)}")
    print(f"seguem abertas: {sorted(faltam - cobertos)}")

    # Por último, os dois bônus da Tabela 3: quem não jogou a copa por estar
    # na Libertadores, e o campeão da Sul-Americana que não a disputou.
    isentos, avisos_isencao = pela_isencao(todas, por_artigo)
    avisos += avisos_isencao
    todas += isentos
    print(f"isenção da Libertadores: {len(isentos)} linhas")

    bonus, avisos_bonus = pelo_bonus_da_sulamericana(todas)
    avisos += avisos_bonus
    todas += bonus
    print(f"bônus do campeão da Sul-Americana: {len(bonus)} linha(s)")

    with open(dado("fases_copa.csv"), "w", encoding="utf-8", newline="") as f:
        e = csv.DictWriter(f, fieldnames=COLUNAS)
        e.writeheader()
        e.writerows(sorted(todas, key=lambda l: (l["ano"], l["clube"])))

    anos = sorted({l["ano"] for l in todas})
    print(f"fases_copa.csv: {len(todas)} linhas, {len(anos)} edições "
          f"({anos[0]}–{anos[-1]})")
    for ano in anos:
        do_ano = [l for l in todas if l["ano"] == ano]
        conta = {}
        for l in do_ano:
            conta[l["fase"]] = conta.get(l["fase"], 0) + 1
        ruim = [f"{f}={conta.get(f, 0)}" for f, n in ESPERADO.items()
                if conta.get(f, 0) != n]
        marca = ("  <-- " + ", ".join(ruim)) if ruim else ""
        sem_uf = sum(1 for l in do_ano if not l["uf"])
        print(f"  {ano}  {len(do_ano):>3} clubes  {do_ano[0]['fonte']:<14}"
              f"{f'{sem_uf} sem UF  ' if sem_uf else ''}{marca}")
    for aviso in avisos:
        print("  aviso:", aviso)


if __name__ == "__main__":
    main()
