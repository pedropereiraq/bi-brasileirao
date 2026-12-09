# -*- coding: utf-8 -*-
"""Tira da planilha histórica do Pedro o que o banco ainda não tem.

A planilha `Campeonato Brasileiro - Histórico.xlsx` mora no Google Drive, fora
do repositório, e é editada à mão. O runner da nuvem não a alcança, então o
caminho é: esta ferramenta roda na máquina do Pedro, lê a planilha e grava em
`fontes/` um extrato enxuto e versionado, que é o que a camada canônica lê.

**Nunca escreve na planilha.** Gravá-la por fora do Excel destrói o Power Query
e o Modelo de Dados — ver a ressalva em `docs/decisoes.md`.

O que sai daqui:

* `fontes/jogos_c_d.csv` — os jogos de Série C (1981 em diante) e Série D (2009
  em diante), 13.726 partidas que o banco não tinha. As Séries A e B **não**
  entram: para elas a planilha do repositório vai mais longe (até 2025) do que
  a aba `Encerrados` desta (até 2023).
* `fontes/clubes_novos.csv` — os clubes que jogam na C ou na D e não estão no
  cadastro antigo. São 14, e vêm sem sigla e sem escudo porque a aba `Equipes`
  nova não traz essas colunas.

Uso:
    python extrair_planilha.py                  # o caminho de cfg.PLANILHA_HISTORICA
    python extrair_planilha.py <outro.xlsx>
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bi import config as cfg          # noqa: E402
from bi import historico             # noqa: E402

ABA_JOGOS = "Encerrados"
ABA_EQUIPES = "Equipes"

# A planilha escreve "Série C"; o banco usa a letra.
SERIES = {"Série C": "C", "Série D": "D"}

COLUNAS = ["id_jogo", "ano", "serie", "fase", "rodada", "data", "mandante",
           "visitante", "gols_m", "gols_v", "penaltis_m", "penaltis_v", "obs"]


def ler_jogos(planilha: Path) -> pd.DataFrame:
    bruto = pd.read_excel(planilha, sheet_name=ABA_JOGOS)
    bruto = bruto[bruto["Série"].isin(SERIES)].copy()

    jogos = pd.DataFrame({
        "ano": bruto["Ano"].astype("Int64"),
        "serie": bruto["Série"].map(SERIES).astype("string"),
        "fase": historico._limpar_texto(bruto["Fase"]),
        # A aba `Encerrados` não tem coluna de rodada: nas fases de grupo e de
        # mata-mata da C e da D ela não existe mesmo. Fica nula, e quem quiser
        # evolução por rodada nessas séries vai precisar de outra fonte.
        "rodada": pd.Series(pd.NA, index=bruto.index, dtype="Int64"),
        "data": pd.to_datetime(bruto["Data"], errors="coerce"),
        "mandante": historico._normalizar_nome(bruto["Mandante"]),
        "visitante": historico._normalizar_nome(bruto["Visitante"]),
        "gols_m": pd.to_numeric(bruto["M"], errors="coerce").astype("Int64"),
        "gols_v": pd.to_numeric(bruto["V"], errors="coerce").astype("Int64"),
        "obs": historico._limpar_texto(bruto["Obs"]).fillna(""),
    })

    # "0-2" na coluna Pen. é a disputa de pênaltis. O banco ainda não tem onde
    # guardá-la, mas o extrato guarda: num mata-mata é ela que diz quem passou.
    penaltis = historico._limpar_texto(bruto["Pen."]).str.extract(
        r"^\s*(\d+)\s*[-x]\s*(\d+)\s*$")
    jogos["penaltis_m"] = pd.to_numeric(penaltis[0], errors="coerce").astype("Int64")
    jogos["penaltis_v"] = pd.to_numeric(penaltis[1], errors="coerce").astype("Int64")

    # Id estável: a mesma planilha relida dá o mesmo id, porque a ordem é a dos
    # dados e não a das linhas do Excel.
    jogos = jogos.sort_values(
        ["serie", "ano", "data", "mandante", "visitante", "gols_m", "gols_v"],
        na_position="last").reset_index(drop=True)
    ordem = jogos.groupby(["serie", "ano"]).cumcount() + 1
    jogos["id_jogo"] = (jogos["serie"].astype(str) + jogos["ano"].astype(str)
                        + "." + ordem.astype(str))
    return jogos.reindex(columns=COLUNAS)


def ler_clubes_novos(planilha: Path, usados: set[str]) -> pd.DataFrame:
    """Os clubes que a C e a D usam e o cadastro antigo não tem."""
    bruto = pd.read_excel(planilha, sheet_name=ABA_EQUIPES)
    cadastro = pd.DataFrame({
        "equipe": historico._normalizar_nome(bruto["EQUIPE"]),
        "estado": historico._limpar_texto(bruto["ESTADO"]),
        "regiao": historico._limpar_texto(bruto["REGIÃO"]),
        "cidade": historico._limpar_texto(bruto["CIDADE"]),
    }).dropna(subset=["equipe"]).drop_duplicates("equipe")

    antigos = set(historico.ler_clubes()["equipe"])
    faltam = usados - antigos
    return cadastro[cadastro["equipe"].isin(faltam)].sort_values(
        "equipe").reset_index(drop=True)


def conferir(jogos: pd.DataFrame, cadastrados: set[str]) -> list[str]:
    """As validações que precisam passar antes de o extrato virar banco."""
    problemas = []
    usados = set(jogos["mandante"]) | set(jogos["visitante"])
    orfaos = sorted(n for n in usados if n not in cadastrados)
    if orfaos:
        problemas.append(f"{len(orfaos)} clubes sem cadastro: {orfaos[:10]}")

    if jogos["id_jogo"].duplicated().any():
        problemas.append(f"{jogos['id_jogo'].duplicated().sum()} ids repetidos")

    espelho = jogos["mandante"] == jogos["visitante"]
    if espelho.any():
        problemas.append(f"{espelho.sum()} jogos com o mesmo clube dos dois lados")

    sem_placar = jogos["gols_m"].isna() | jogos["gols_v"].isna()
    if sem_placar.any():
        problemas.append(f"{sem_placar.sum()} jogos sem placar")

    sem_data = jogos["data"].isna()
    if sem_data.any():
        problemas.append(f"{sem_data.sum()} jogos sem data")
    return problemas


def main() -> int:
    planilha = Path(sys.argv[1]) if len(sys.argv) > 1 else cfg.PLANILHA_HISTORICA
    if not planilha.exists():
        print(f"planilha não encontrada: {planilha}")
        return 1
    print(f"lendo {planilha.name}")

    jogos = ler_jogos(planilha)
    usados = set(jogos["mandante"]) | set(jogos["visitante"])
    novos = ler_clubes_novos(planilha, usados)
    cadastrados = set(historico.ler_clubes()["equipe"]) | set(novos["equipe"])

    problemas = conferir(jogos, cadastrados)
    for serie, grupo in jogos.groupby("serie"):
        anos = sorted(grupo["ano"].dropna().unique())
        print(f"  Série {serie}: {len(grupo):>6} jogos, {len(anos)} edições "
              f"({anos[0]}–{anos[-1]})")
    print(f"  clubes em campo: {len(usados)} | sem cadastro antigo: {len(novos)}")
    print(f"  disputas de pênaltis: {jogos['penaltis_m'].notna().sum()}")

    if problemas:
        print("\nnão gravei nada; conserte antes:")
        for p in problemas:
            print("  -", p)
        return 1

    jogos.to_csv(cfg.JOGOS_C_D, index=False, encoding="utf-8")
    novos.to_csv(cfg.CLUBES_NOVOS, index=False, encoding="utf-8")
    print(f"\n{cfg.JOGOS_C_D.name}: {len(jogos)} linhas")
    print(f"{cfg.CLUBES_NOVOS.name}: {len(novos)} linhas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
