# Coleta dos dados do Ranking Nacional de Clubes

A camada do ranking da CBF precisa de três coisas que o BI não tinha: a posição
final de cada clube na **Série C** e na **Série D**, a **fase alcançada na Copa
do Brasil**, e o **ranking que a CBF publicou** em cada ano. A conta em si está
em `bi/ranking.py`; o que fica aqui é só a coleta. Tudo que estas ferramentas
leem e gravam mora em `dados/ranking/` — a pasta é a mesma para quem gera e para
quem lê, então não há duas cópias para divergir. Aqui ficam só os caches de
páginas baixadas (`cache/`, da Wikipédia, e `cache_ogol/`).

São coletores de uma vez só, não de rotina: a Wikipédia e o ogol já têm as
edições encerradas, e edição encerrada não muda. Rodar de novo só faz sentido
quando uma temporada termina, ou quando se quer fechar uma das lacunas de baixo.

## Como rodar

Tudo a partir desta pasta, nesta ordem (cada passo depende do anterior):

```
python extrair.py     # classificacao_final.csv — Série C, Série D e Copa do Brasil
python clubes.py      # clubes.csv — a UF de cada artigo de clube
python ogol_copa.py   # fases_copa_ogol.csv — as 38 edições da Copa do Brasil, pelo ogol
python ogol_uf.py     # ogol_uf.csv — a UF que a ficha do clube no ogol declara
python copa.py        # fases_copa.csv — junta Wikipédia e ogol numa fase por clube
python oficial.py     # rnc_oficial.csv — os 20 primeiros de cada ano, 2012–2026
python ler_rnc.py <pdf>   # rnc_<ano>.csv — o ranking oficial inteiro, do PDF da CBF
python validar.py     # confere o recálculo contra o oficial
```

`wiki_api.py` guarda em `cache/` tudo que pede à Wikipédia e `ogol_copa.py`
guarda em `cache_ogol/` tudo que pede ao ogol, então repetir não custa rede.
`espiar.py` serve para olhar como a seção de classificação de uma edição está
montada, quando alguma vem torta.

`validar.py` espera também `ab_todos.csv`, as posições finais de Série A e B,
que saem do próprio BI:

```python
f = pd.read_parquet("dados/derivado/fato_clube_etapa.parquet")
r = f[(f.ordem == "rodada") & (f.criterio == "CT") & (f.local == "todos")
      & (f.etapa == 38)]
r[["ano", "serie", "equipe", "pos_fim"]].dropna(subset=["pos_fim"])
```

## De onde vem cada coisa

| arquivo | fonte | por quê |
|---|---|---|
| `classificacao_final.csv` | Wikipédia, HTML renderizado | quarenta anos de tabelas escritas de três maneiras diferentes desembocam no mesmo HTML |
| `fases_copa_ogol.csv` | ogol, calendário de cada edição | o ogol tem as 38 edições inteiras, inclusive as que a Wikipédia não fecha |
| `ogol_uf.csv` | ogol, ficha do clube | o calendário do ogol não diz de onde o clube é; a ficha diz |
| `fases_copa.csv` | Wikipédia onde ela fecha, ogol onde não | ver abaixo |
| `clubes.csv` | categorias do artigo, com a ficha e a cidade de reserva | é a UF que separa homônimo de homônimo |
| `rnc_<ano>.csv` | PDF oficial da CBF | é a autoridade: onde discorda da Wikipédia, o PDF está certo |
| `rnc_oficial.csv` | Wikipédia | os 20 primeiros de cada ano; é a série da evolução enquanto faltarem os PDFs antigos |
| `de_para_ranking.csv` | gerado por `validar.py` | a ponte entre o nome de cada fonte e o nome da CBF |

### A regra de mistura da Copa do Brasil

`copa.py` prefere a Wikipédia e chama o ogol onde ela não fecha. "Fechar" é ter
a forma de um mata-mata: um campeão, um vice, dois semifinalistas e quatro nas
quartas. Hoje a Wikipédia não fecha nove edições — 1989 a 1994, 1999, 2013 e
2014 — e o ogol fecha todas as nove, então as 38 edições estão completas.

Duas convenções ficam registradas aí:

* **a fase preliminar da Copa do Brasil conta como primeira fase.** O ogol a
  separa; a Wikipédia a junta (em 2015 ela conta 41 clubes na primeira fase,
  com o do jogo preliminar dentro). São dois clubes em 38 edições.
* **a UF do clube do ogol** sai, nesta ordem, da ficha dele no ogol
  (`ogol_uf.csv`), da UF grudada no nome quando o próprio ogol desambigua
  ("Botafogo-PB"), e por último de um mapa de nomes nus montado com as listas
  da CBF, a Série A/B do BI e a Série C/D da Wikipédia. Nome nu é o clube que
  não precisa de desambiguação: "Fluminense" é o do Rio, e o do Piauí se
  escreve com a UF. Nas listas da CBF, onde a UF é coluna e três clubes se
  chamam "Botafogo", o nome nu fica com o de mais pontos.

## Armadilhas do ogol

* **o filtro de fase não é do escopo da edição.** `?fase=<id>` devolve jogos de
  outra competição: o id das oitavas de 2014 traz Campeonato Paraense. Por isso
  `ogol_copa.py` lê o calendário inteiro, sem filtro, e tira a fase do código
  curto de cada linha (`1F`, `OF`, `SF`…), não do rótulo do seletor.
* **ele responde 200 com uma página genérica** quando o pedido não lhe agrada.
  Guardar isso no cache congela o erro, então `baixar()` só aceita a página se
  o `<title>` tiver o que se espera dela.
* **`/equipe/<slug>/<id>` serve *alguma* ficha, não a pedida.** `sorriso-ec`
  devolve um clube norueguês, com e sem id. `ogol_uf.py` só aceita a ficha se o
  canônico dela for o slug pedido, ou se o nome de registro corresponder ao
  nome do calendário ("At. Acreano" / "Atlético Acreano").
* **os clubes grandes vêm sem id** no calendário (22 deles), só com o slug. O
  slug é que identifica o clube nos arquivos, não o id.

## Duas passadas

O `clubes.py` lê os artigos de `classificacao_final.csv` **e** de
`fases_copa.csv`, e o `copa.py` precisa do `clubes.csv` para pôr a UF em cada
linha. Então a ordem é `extrair.py` → `clubes.py` → `copa.py` → `clubes.py` →
`copa.py` → `validar.py`: a segunda passada é que alcança os 41 clubes que só
aparecem na Copa do Brasil, sem posição final em Série nenhuma.

## O que falta

* **A2000, B1999, B2000 e B2001** — A2000 e B2000 são a Copa João
  Havelange, um artigo só com uma tabela de 116 clubes em módulos; B1999 não tem
  seção de classificação; a tabela de B2001 começa no 3º colocado. As doze
  edições que entraram limpas (1998 a 2005) cobrem os rankings de 2003 em
  diante com essas quatro lacunas.
* **Série C até 2006** (1993, 1994, 1997, 2000–2002, 2004–2006) — artigos sem
  seção de classificação. Nenhuma delas pesa em ranking publicado nenhum, e o
  caminho do ogol serve para elas também, se um dia fizerem falta.
* **PDFs oficiais de 2013 a 2016, 2018 a 2020 e 2024** — em mãos estão 2017,
  2021, 2022, 2023, 2025 e 2026. O site da CBF
  (`/futebol-brasileiro/ranking`) só guarda de 2022 para cá, e o índice é
  montado em JavaScript: para achar os PDFs, abrir a notícia do ano e ler os
  links para `stcbfsiteprdimgbrs.blob.core.windows.net`. Os anteriores a 2022
  saem do **arquivo da internet** — o de 2017 veio da notícia
  "ranking-da-cbf-atualizado-gremio-e-o-novo-lider" (dezembro de 2016), e o
  CDX do web.archive.org lista as outras (`cdx/search/cdx?url=cbf.com.br*`).
  As federações estaduais também espelham os da CBF (o de 2021 veio da FGF).
* **a ordem da classificação final por aproveitamento** — é o que falta para
  2017 fechar inteiro. A CBF ordena quem caiu numa mesma fase por pontos
  ganhos sobre pontos disputados, e a "Classificação geral" da Wikipédia
  ordena por pontos somados. Isso só dá diferença quando os clubes jogaram
  números diferentes de partidas, que é o caso da Série D de 2014 (um grupo de
  seis e sete de cinco): 12 das 14 divergências que restam no PDF de 2017 são
  dali, e todas somem com o aproveitamento. O conserto precisa saber em que
  fase cada clube caiu — a classificação geral não diz, e o caminho é o
  `chaves.py`, que já lê mata-mata.
* **os rankings de 2014, 2015 e 2019 nos vinte primeiros** — 2014 é quase todo
  a fotografia do dia da publicação (ver `docs/decisoes.md`), menos uns 125
  pontos da Portuguesa; 2015 é o Palmeiras com 60 a mais; 2019 é o par
  Sport/América Mineiro, que a fotografia explica.
* **oito campanhas sem UF** — são linhas em que a tabela da Wikipédia escreve o
  clube sem link nenhum, então não há artigo de onde tirar a UF: Joaçaba
  (C1981), Vitória-PE (C1992), Batalhense (C1995), Pauferrense (C1996), RS
  Futebol (C2003), Palmares e mais duas. O `validar.py` as lista e as ignora;
  nenhuma das oito pesa em ranking publicado. A nona era o Itaporã (D2014),
  que pesa no de 2017: a UF dele saiu do próprio ranking da CBF e está em
  `UF_SEM_ARTIGO`.
