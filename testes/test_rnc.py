# -*- coding: utf-8 -*-
"""A montagem do RNC: identidades, empates, PDFs oficiais e o que vai ao site.

`testes/test_ranking.py` guarda a **convenção** — quantos pontos vale cada
desfecho. Aqui é o degrau de cima: as campanhas viradas em ranking, com os
nomes de clube resolvidos, e o recálculo conferido contra os PDFs que a CBF
publicou. É o teste que avisa quando uma correção de nome desmonta um ano
inteiro, que foi exatamente o que aconteceu ao entrar o PDF de 2017.
"""
import pytest

from bi import publicacao, rnc


# Os quatro anos em que o recálculo bate clube a clube com o PDF da CBF. Os
# outros dois que se tem (2017 e 2021) têm divergência conhecida e documentada
# em docs/decisoes.md — não entram no gabarito.
ANOS_EXATOS = [2022, 2023, 2025, 2026]


@pytest.fixture(scope="module")
def montado():
    return rnc.montar()


# ------------------------------------------------------------ identidades ---
def test_rebatizados_liga_o_nome_velho_ao_novo():
    """Clube que trocou de nome é um clube, e não dois.

    A regra é a co-ocorrência: dois nomes parecidos da mesma UF só são o mesmo
    clube se **nunca** aparecerem no mesmo PDF. Sem ela, "Vasco" (2017) e
    "Vasco da Gama" (2022) entram no ranking como dois clubes e o de 2017 some
    da conta dos anos seguintes.
    """
    trocas = rnc.rebatizados(rnc.anos_de_cada_nome())
    assert trocas[rnc.chave("Bragantino", "SP")] == \
        rnc.chave("Red Bull Bragantino", "SP")
    assert trocas[rnc.chave("Vasco", "RJ")] == rnc.chave("Vasco da Gama", "RJ")


def test_rebatizados_nao_junta_dois_clubes_que_convivem():
    """Vitória e Vitória da Conquista são dois clubes da Bahia, e assim ficam.

    Os nomes se encaixam um no outro, mas os dois estão no mesmo PDF — e dois
    clubes no mesmo ranking não podem ser o mesmo clube.
    """
    trocas = rnc.rebatizados(rnc.anos_de_cada_nome())
    assert rnc.chave("Vitória", "BA") not in trocas
    assert rnc.chave("Vitória da Conquista", "BA") not in trocas


# ----------------------------------------------------------------- ordem ----
def test_empate_divide_a_colocacao():
    """Como a CBF publica: dois no 1º, e o seguinte é o 3º."""
    total = {("a", "SP"): 100, ("b", "RJ"): 100, ("c", "MG"): 90}
    assert rnc.classificar(total) == [
        (1, ("a", "SP"), 100), (1, ("b", "RJ"), 100), (3, ("c", "MG"), 90)]


# -------------------------------------------------------- contra o oficial --
@pytest.mark.parametrize("ano", ANOS_EXATOS)
def test_o_recalculo_bate_com_o_pdf_da_cbf(ano, montado):
    """Clube a clube, ponto a ponto, no ranking que a CBF publicou."""
    todas, *_ = montado
    total = rnc.ranking(todas, ano)
    oficial = rnc.oficial_do_ano(ano, set(total))
    assert oficial, f"falta o PDF de {ano}"

    diferentes = {nome: (pontos, total.get(k))
                  for k, (nome, _uf, pontos, _pos) in oficial.items()
                  if total.get(k) != pontos}
    assert not diferentes


def test_o_ultimo_ano_e_o_seguinte_a_ultima_edicao(montado):
    """O RNC de um ano usa as competições do anterior: fechado 2026, 2027 sai."""
    todas, *_ = montado
    ultima = max(ano for _, ano, _ in todas)
    assert rnc.ultimo_ano(todas) == ultima + 1
    assert rnc.anos(todas) == list(range(rnc.PRIMEIRO_ANO, ultima + 2))


# ------------------------------------------------------------ publicação ----
@pytest.fixture(scope="module")
def publicado():
    return publicacao.ranking_cbf()


def test_a_federacao_e_a_soma_dos_clubes_dela(publicado):
    """O RNF não é outro ranking: é o RNC somado por federação.

    Conferido contra os PDFs de federações de 2017 e 2022 quando a camada foi
    montada — 12 de 12 e 13 de 13, sem um ponto de diferença. Aqui a garantia é
    que a soma continua sendo a soma.
    """
    uf_do_clube = [c["uf"] for c in publicado["clubes"]]
    for ano, linhas in publicado["equipes"].items():
        soma = {}
        for indice, _posicao, pontos in linhas:
            uf = uf_do_clube[indice]
            soma[uf] = soma.get(uf, 0) + pontos
        assert {uf: pontos for uf, _pos, pontos
                in publicado["federacoes"][ano]} == soma, ano


def test_toda_uf_publicada_tem_ficha(publicado):
    """Sem nome e região, o filtro da tela não tem o que mostrar."""
    for sigla, ficha in publicado["ufs"].items():
        assert ficha["nome"] and ficha["regiao"], sigla
        assert ficha["regiao"] in publicado["regioes"]


def test_a_posicao_nunca_anda_para_tras(publicado):
    """A lista de um ano sai ordenada, e com pontos caindo."""
    for visao in ("equipes", "federacoes"):
        for ano, linhas in publicado[visao].items():
            posicoes = [p for _k, p, _pts in linhas]
            pontos = [pts for _k, _p, pts in linhas]
            assert posicoes == sorted(posicoes), (visao, ano)
            assert pontos == sorted(pontos, reverse=True), (visao, ano)
