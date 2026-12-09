"""
A Série C e a Série D entraram no banco — e sem contaminar o resto.

O Excel do repositório cobre as Séries A e B desde 1937; a C (desde 1981) e a D
(desde 2009) vêm do extrato da planilha histórica do Pedro, em
`fontes/jogos_c_d.csv`. O que estes testes guardam são as três coisas que não
podem dar errado nessa junção: a validação de equipes, a integridade do extrato
e o isolamento — as camadas derivadas são do recorte dos pontos corridos com 20
clubes, e nada do que entrou agora pode aparecer nelas.
"""
from __future__ import annotations

import pandas as pd
import pytest

from bi import config as cfg
from bi import historico

SERIES_NOVAS = ("C", "D")


@pytest.fixture(scope="module")
def jogos_c_d() -> pd.DataFrame:
    jogos = historico.ler_jogos_c_d()
    if jogos.empty:
        pytest.skip("extrato não gerado — rode "
                    "ferramentas/historico/extrair_planilha.py")
    return jogos


def test_o_extrato_cobre_as_duas_series(jogos_c_d):
    por_serie = jogos_c_d.groupby("serie")["ano"].agg(["min", "max", "count"])
    assert set(por_serie.index) == set(SERIES_NOVAS)
    assert por_serie.loc["C", "min"] == 1981
    assert por_serie.loc["D", "min"] == 2009
    assert jogos_c_d["ano"].max() == 2025


def test_todo_jogo_tem_placar_data_e_id_unico(jogos_c_d):
    assert not jogos_c_d["id_jogo"].duplicated().any()
    assert not jogos_c_d["gols_m"].isna().any()
    assert not jogos_c_d["gols_v"].isna().any()
    assert not jogos_c_d["data"].isna().any()
    assert not (jogos_c_d["mandante"] == jogos_c_d["visitante"]).any()


def test_todo_clube_que_joga_esta_no_cadastro(jogos_c_d):
    """A validação que o Pedro pede sempre: nome em campo tem de existir no
    cadastro. Sem isso, um clube novo vira dois — um com nome, um sem."""
    cadastro = set(historico.ler_clubes()["equipe"])
    em_campo = set(jogos_c_d["mandante"]) | set(jogos_c_d["visitante"])
    assert not (em_campo - cadastro)


def test_o_id_do_extrato_nao_colide_com_o_do_excel(jogos_c_d):
    do_excel = set(historico.ler_jogos()["id_jogo"])
    assert not (set(jogos_c_d["id_jogo"]) & do_excel)


def test_as_series_novas_nao_entram_nas_camadas_derivadas():
    """O motor é feito para pontos corridos; C e D têm grupos e mata-mata.
    Elas ficam no canônico, à disposição de quem for contar título e
    participação, e fora de tudo o que o site publica hoje."""
    caminho = cfg.DERIVADO / "fato_clube_etapa.parquet"
    if not caminho.exists():
        pytest.skip("banco não construído — rode `python -m bi construir`")
    derivado = pd.read_parquet(caminho, columns=["serie"])
    assert set(derivado["serie"].unique()) <= set(cfg.SERIES)
