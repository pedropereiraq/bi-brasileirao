# -*- coding: utf-8 -*-
"""A convenção de pontos do RNC, conferida contra o PDF oficial da CBF.

Os números daqui foram lidos um a um da "Convenção de Pontos do Ranking
Nacional de Clubes" (Rev. 080, 23/12/2025). São o gabarito: se alguém mexer na
conta, é aqui que aparece.
"""
import csv
import pathlib

import pytest

from bi import ranking

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados" / "ranking"


# ------------------------------------------------------------- Tabela 1 ------
# Os valores da Série A, do 1º ao 23º, como estão impressos na convenção.
SERIE_A = [800, 640, 600, 560, 552, 544, 536, 528, 520, 512, 504, 496, 488,
           480, 472, 464, 456, 448, 440, 432, 424, 416, 408]


def test_serie_a_bate_com_a_convencao():
    assert [ranking.pontos_brasileirao("A", p) for p in range(1, 24)] == SERIE_A


@pytest.mark.parametrize("serie,base", [("A", 800), ("B", 400), ("C", 200),
                                        ("D", 100)])
def test_o_campeao_leva_a_pontuacao_cheia_da_serie(serie, base):
    assert ranking.pontos_brasileirao(serie, 1) == base


@pytest.mark.parametrize("serie,esperado", [
    ("B", [400, 320, 300, 280, 276]),
    ("C", [200, 160, 150, 140, 138]),
    ("D", [100, 80, 75, 70, 69]),
])
def test_as_outras_series_sao_a_mesma_tabela_em_outra_escala(serie, esperado):
    assert [ranking.pontos_brasileirao(serie, p)
            for p in range(1, 6)] == esperado


def test_do_vigesimo_quarto_em_diante_repete_o_vigesimo_terceiro():
    """É o que faz a Série D caber na tabela: ela tem mais de sessenta clubes."""
    teto = ranking.pontos_brasileirao("D", 23)
    assert teto == 51
    assert all(ranking.pontos_brasileirao("D", p) == teto
               for p in (24, 40, 64, 68))


def test_serie_fora_da_convencao_e_posicao_invalida_reclamam():
    with pytest.raises(ValueError):
        ranking.pontos_brasileirao("E", 1)
    with pytest.raises(ValueError):
        ranking.pontos_brasileirao("A", 0)


# ------------------------------------------------------------- Tabela 2 ------
def test_copa_do_brasil_de_2021_a_2025():
    tabela = ranking.tabela_da_copa(2023)
    assert tabela == {"campeao": 600, "vice": 480, "semi": 450,
                      "quartas": 400, "oitavas": 200, "f3": 100, "f2": 50,
                      "f1": 25}


def test_copa_do_brasil_de_2026_tem_nove_fases_e_outras_iniciais():
    """O formato mudou em 2026: as oitavas subiram para 300 e entrou a 1ª
    fase valendo 10."""
    tabela = ranking.tabela_da_copa(2026)
    assert tabela["oitavas"] == 300
    assert tabela["f5"] == 200 and tabela["f1"] == 10
    assert len(tabela) == 10


def test_a_tabela_da_copa_muda_na_virada_certa():
    assert ranking.tabela_da_copa(2025) is ranking.tabela_da_copa(2021)
    assert ranking.tabela_da_copa(2026) is not ranking.tabela_da_copa(2025)
    assert ranking.tabela_da_copa(2020) is not ranking.tabela_da_copa(2021)


@pytest.mark.parametrize("rotulo,esperado", [
    ("Campeão e classificado para a Copa Libertadores de 2026", "campeao"),
    ("Vice-campeão", "vice"),
    ("Eliminados nas semifinais", "semi"),
    ("Eliminados nas semifinais (promovidos à Série C em 2026)", "semi"),
    ("Eliminados nas quartas de final", "quartas"),
    ("Eliminados nas oitavas de final", "oitavas"),
    ("Eliminados na terceira fase", "f3"),
    ("Eliminados na primeira fase", "f1"),
    ("Eliminados na fase preliminar", "preliminar"),
])
def test_o_rotulo_da_fonte_vira_fase(rotulo, esperado):
    assert ranking.fase(rotulo) == esperado


def test_vice_campeao_nao_e_lido_como_campeao():
    """"Vice-campeão" contém "campeão": a ordem das regras é o que separa."""
    assert ranking.fase("Vice-campeão") == "vice"
    assert ranking.pontos_da_copa(2025, "Vice-campeão") == 480


# ------------------------------------------------------------- Tabela 3 ------
def test_os_pesos_vao_de_cinco_a_um():
    assert [ranking.peso(2026, ano) for ano in range(2025, 2020, -1)] == \
        [5, 4, 3, 2, 1]


def test_fora_da_janela_de_cinco_anos_nao_pesa():
    assert ranking.peso(2026, 2020) == 0
    assert ranking.peso(2026, 2026) == 0  # o ano vigente ainda não entrou


# ------------------------------------------------------------ Observações ----
def test_a_fase_preliminar_da_serie_d_so_vale_em_2020_e_2021():
    preliminar = "Eliminados na fase preliminar"
    assert ranking.Campanha("X", 2021, "D", posicao=65,
                            fase=preliminar).pontos() == 10
    # Fora desses dois anos a Série D não teve fase preliminar; se um dia a
    # fonte trouxer o rótulo, vale a posição, como qualquer outra campanha.
    assert ranking.Campanha("X", 2023, "D", posicao=65,
                            fase=preliminar).pontos() == 51


# ---------------------------------------------------------------- A soma -----
def test_a_soma_aplica_o_peso_de_cada_ano():
    campanhas = [ranking.Campanha("BAHIA", 2025, "A", posicao=7),
                 ranking.Campanha("BAHIA", 2025, "CDB", fase="quartas")]
    assert ranking.ranking(campanhas, 2026) == [(1, "BAHIA", 5 * (536 + 400))]


def test_empate_divide_a_colocacao_e_pula_a_seguinte():
    """Como a CBF publica: em 2018 Palmeiras e Cruzeiro foram 1º, e o Grêmio 3º."""
    campanhas = [ranking.Campanha("A", 2025, "A", posicao=1),
                 ranking.Campanha("B", 2025, "A", posicao=1),
                 ranking.Campanha("C", 2025, "A", posicao=2)]
    assert [(p, c) for p, c, _ in ranking.ranking(campanhas, 2026)] == \
        [(1, "A"), (1, "B"), (3, "C")]


# ------------------------------------------------- Os dados versionados ------
def _ler(nome):
    with open(DADOS / nome, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_o_ranking_oficial_lido_do_pdf_esta_inteiro():
    """Sem salto na colocação: antes da posição p há p-1 clubes."""
    for nome in ("rnc_2021.csv", "rnc_2026.csv"):
        posicoes = sorted(int(l["posicao"]) for l in _ler(nome))
        assert len(posicoes) > 230, nome
        for i, p in enumerate(posicoes):
            if i and p != posicoes[i - 1]:
                assert p == i + 1, f"{nome}: salto em {p}"


def test_toda_fase_da_copa_do_brasil_coletada_tem_pontuacao():
    semfase = {(l["ano"], l["fase"]) for l in _ler("fases_copa.csv")
               if ranking.pontos_da_copa(int(l["ano"]), l["fase"]) is None}
    assert not semfase


def test_todo_clube_coletado_tem_uf():
    assert not [l for l in _ler("clubes.csv") if not l["uf"]]


def test_as_posicoes_coletadas_cabem_na_tabela():
    """A Copa do Brasil fica de fora: lá o que pontua é a fase, não a posição.
    A posição dela está no arquivo só porque a Wikipédia a publica."""
    for linha in _ler("classificacao_final.csv"):
        if linha["competicao"] == "CDB":
            continue
        posicao = int(linha["posicao"])
        assert posicao >= 1, linha
        ranking.pontos_brasileirao(linha["competicao"], posicao)


# --------------------------------- A isenção da Libertadores (2001 a 2013) --
def test_quem_foi_a_libertadores_pontua_como_nas_quartas_de_2001_a_2012():
    assert ranking.pontos_sem_copa_por_libertadores(2001) == 400
    assert ranking.pontos_sem_copa_por_libertadores(2012) == 400
    # Antes de 2001 e de 2014 em diante o clube da Libertadores jogava a Copa
    # do Brasil e pontuava pela fase que alcançou.
    assert ranking.pontos_sem_copa_por_libertadores(2000) == 0
    assert ranking.pontos_sem_copa_por_libertadores(2014) == 0
    assert ranking.pontos_sem_copa_por_libertadores(2025) == 0
    # E a fase entra pela mesma porta das outras.
    assert ranking.pontos_da_copa(2011, "libertadores") == 400
    assert ranking.pontos_da_copa(2015, "libertadores") == 0


def test_o_campeao_da_sulamericana_fora_da_copa_vale_duzentos_e_oitenta():
    """O outro bônus da Tabela 3, como a Rev. 050 o escreve: "Para o clube
    campeão da Copa Sul-Americana (não participante da Copa do Brasil) - até
    2016 ... 280 pontos". O caso é o São Paulo em 2013, campeão da
    Sul-Americana de 2012: sem ele, os rankings de 2014 a 2018 acusavam falta
    de 1.400, 1.120, 840, 560 e 280 — o mesmo 280, cada um com o seu peso.
    """
    assert ranking.pontos_do_campeao_da_sulamericana(2013) == 280
    assert ranking.pontos_do_campeao_da_sulamericana(2016) == 280
    assert ranking.pontos_do_campeao_da_sulamericana(2017) == 0
    assert ranking.pontos_da_copa(2013, "sulamericana") == 280
    assert ranking.pontos_da_copa(2017, "sulamericana") == 0
    campanhas = [ranking.Campanha("São Paulo", 2013, "CDB",
                                  fase="sulamericana")]
    for ano, esperado in ((2014, 1400), (2015, 1120), (2016, 840),
                          (2017, 560), (2018, 280), (2019, 0)):
        assert ranking.ranking(campanhas, ano) == (
            [(1, "São Paulo", esperado)] if esperado else [])


def test_a_preliminar_da_copa_vale_dez_e_so_de_2013_a_2015():
    """Observação i) da Rev. 050: a preliminar "(Acre x Espírito Santo)" que
    houve entre 2013 e 2015 deu 10 pontos a quem foi eliminado nela."""
    assert ranking.pontos_da_copa(2013, "preliminar") == 10
    assert ranking.pontos_da_copa(2015, "preliminar") == 10
    # Fora desses anos a preliminar não é fase da convenção. Não vale nada — e
    # tem de aparecer como buraco, em vez de virar primeira fase por conta.
    assert ranking.pontos_da_copa(2016, "preliminar") is None
    assert ranking.pontos_da_copa(1997, "preliminar") is None


def test_as_fases_iniciais_se_alinham_pelo_fim():
    """Numa edição com menos fases iniciais do que a era documenta, as que
    existem levam as referências de cima, encostadas nas oitavas."""
    ate_as_oitavas = {"oitavas", "quartas", "semi", "vice", "campeao"}
    de_64 = ate_as_oitavas | {"f1", "f2"}
    assert ranking.pontos_da_copa(2012, "f2", de_64) == 100
    assert ranking.pontos_da_copa(2012, "f1", de_64) == 50
    # Uma fase inicial só (as edições de 32 clubes): ela é a de cima.
    assert ranking.pontos_da_copa(1995, "f1", ate_as_oitavas | {"f1"}) == 100
    # Onde a edição tem tantas fases iniciais quanto a era documenta, o
    # alinhamento é a identidade — e as quatro colunas oficiais seguem inteiras.
    de_86 = ate_as_oitavas | {"f1", "f2", "f3"}
    assert [ranking.pontos_da_copa(2016, f, de_86) for f in ("f1", "f2", "f3")]         == [25, 50, 100]
    assert [ranking.pontos_da_copa(2022, f, de_86) for f in ("f1", "f2", "f3")]         == [25, 50, 100]
    de_91 = de_86 | {"f4"}
    assert [ranking.pontos_da_copa(2018, f, de_91)
            for f in ("f1", "f2", "f3", "f4")] == [15, 25, 50, 100]
    de_126 = de_91 | {"f5"}
    assert [ranking.pontos_da_copa(2026, f, de_126)
            for f in ("f1", "f2", "f3", "f4", "f5")] == [10, 25, 50, 100, 200]


def test_a_campanha_de_libertadores_vale_quatrocentos_pelo_peso():
    """O caso do Corinthians no ranking de 2013: fora das edições de 2010,
    2011 e 2012 (pesos 3, 4 e 5) por estar na Libertadores — 400 × 12."""
    campanhas = [ranking.Campanha("Corinthians", ano, "CDB",
                                  fase="libertadores")
                 for ano in (2010, 2011, 2012)]
    assert ranking.ranking(campanhas, 2013) == [(1, "Corinthians", 4800)]
