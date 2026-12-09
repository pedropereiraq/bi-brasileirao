# Decisões

Registro das escolhas que afetam número publicado. O que estiver aqui precisa
aparecer, em linguagem de leitor, nas notas de rodapé do site.

---

## 1. Fonte da edição corrente: API pública do Sofascore

A API antiga da Globo (`api.globoesporte.globo.com/tabela/...`) saiu do ar —
todos os caminhos devolvem 404, inclusive os de temporadas antigas. É a mudança
que quebrou a planilha.

Endpoints em uso, sem chave e sem cadastro:

```
GET /api/v1/unique-tournament/{torneio}/seasons
GET /api/v1/unique-tournament/{torneio}/season/{temporada}/events/round/{rodada}
```

| Competição | `torneio` | `temporada` 2026 |
|---|---|---|
| Série A | 325 | 87678 |
| Série B | 390 | 89840 |

**Risco assumido por escrito:** API não documentada, sem SLA e sem contrato de
estabilidade. Pode mudar de formato, exigir cabeçalhos novos ou passar a limitar
requisições. Mitigação: o coletor grava o snapshot bruto antes de normalizar, e
a planilha continua como fallback manual.

### 1.1 A API recusa cliente que não pareça navegador

Testado em 26/08/2026: `requests`, `curl` e qualquer combinação de cabeçalhos
recebem **403**. Não é cabeçalho faltando nem bloqueio de IP — é impressão
digital de TLS.

| Cliente | Resposta |
|---|---|
| `requests`, com e sem cabeçalhos de navegador | 403 |
| `curl` | 403 |
| `www.sofascore.com` e `api.sofascore.app` | 403 |
| `curl_cffi` com `impersonate="chrome"` | **200** |

Por isso o coletor usa `curl_cffi`, que reproduz a assinatura TLS do Chrome.
Trocar por `requests` derruba a coleta inteira.

### 1.2 O IP do runner do GitHub é bloqueado — medido, não suposto

O `curl_cffi` resolve a impressão digital. Não resolve bloqueio por faixa de IP.
Medido em 28/08/2026 com `ferramentas/diagnostico_fontes.py`, rodando o mesmo
script nos dois lugares:

| Fonte | Tem lista de jogos? | Local (177.193.x.x) | Runner (Azure) |
|---|---|---|---|
| Sofascore, 5 assinaturas TLS, 3 hosts | sim | 200 | **403 em todas** |
| **ogol.com.br**, calendário paginado | **sim** | 200 | **403** |
| ge.globo, HTML das Séries A e B | não | 200 | 200 |
| Wikipédia | parcial | 200 | 200 |
| `api.globoesporte.globo.com` | — | 500 | 500 |

Três IPs de runner diferentes foram sorteados nos testes (172.184.211.26,
48.211.210.117) e todos deram o mesmo resultado. O bloqueio é da faixa de IP,
não do cliente: mesmo código, mesmos cabeçalhos e mesma assinatura TLS passam
da máquina do projeto e não passam da nuvem.

**Nenhuma fonte que carrega a lista de jogos é alcançável de um runner
hospedado pelo GitHub.** As duas que carregam — Sofascore e ogol — bloqueiam
datacenter. As duas que passam não servem como fonte:

- **ge.globo** traz a classificação pronta e os jogos da rodada corrente, mas
  não as 380 partidas com rodada e data. Classificação pronta não serve a um
  projeto que reconstrói tudo a partir dos jogos — serve como conferência.
- **Wikipédia** traz a grade de resultados, sem rodada nem data confiáveis, e
  com atraso de edição comunitária.
- A **`api.globoesporte`**, que traria a lista, responde 500 em todos os slugs
  testados, inclusive com o slug de fase correto extraído do HTML do próprio ge
  (`fase-unica-campeonato-brasileiro-2026`).

### 1.3 Proxy em Cloudflare Workers: testado e descartado

Hipótese: Sofascore e ogol estão hospedados na Cloudflare; um Worker faz a
requisição de dentro da rede dela, e talvez esse egresso seja tratado de outro
jeito. O worker foi escrito, deployado e medido em 28/08/2026.

| | Máquina do projeto | Cloudflare Worker |
|---|---|---|
| Sofascore | 200, dados reais | **403, `"reason": "challenge"`** |
| ogol | 200, 281 KB com a tabela | **200 com página "Serviço Temporariamente Suspenso"** |

As duas medições foram feitas no mesmo minuto, então não é indisponibilidade da
fonte: é recusa ao egresso da Cloudflare.

**Por que não passa:** as fontes checam **duas** coisas independentes, e o Worker
só resolve uma. A prova está no próprio diagnóstico — `sofascore requests puro`
dá 403 **da máquina do projeto**, do IP aceito, porque a assinatura TLS não é de
navegador. Um Worker não consegue apresentar assinatura de Chrome: ele usa a
pilha TLS da Cloudflare, e isso não é configurável.

**O detalhe que vale guardar:** o ogol devolveu **HTTP 200 com página de bloqueio
no corpo**. Um coletor que confie no código de status grava lixo em silêncio.
Qualquer coletor de HTML neste projeto precisa validar o conteúdo, não o status.

O código do worker fica em `ferramentas/proxy-cloudflare/`, documentado, caso a
situação mude. Não está em uso.

### 1.4 O bloqueio é pelo `Referer`, e o navegador resolve

A conclusão anterior — coleta em runner self-hosted — durou pouco, porque a
medição estava incompleta. Faltava separar o que exatamente causa o 403:

| Requisição | Resposta |
|---|---|
| Sem `Referer` nem `Origin` | **200** |
| Com `Origin: https://example.com` | **200** |
| Com `Referer: https://example.com/` | **403** |

Não é só o IP: é o **`Referer`**. E o Sofascore devolve
`access-control-allow-origin: *`, ou seja, autoriza leitura por CORS.

Um navegador pode suprimir o `Referer` com `referrerPolicy: "no-referrer"`. E o
navegador de quem usa o site está num IP residencial. As duas metades da
checagem se resolvem de uma vez, do lado do cliente.

Medido num Chrome real, numa página hospedada em `example.com`:
**14 de 14 requisições, Séries A e B, rodadas 1 a 38, 141 eventos, em 4,5 s.**
Depois, no site em produção: as 76 rodadas das duas séries em **24 segundos**,
385 e 383 eventos — os mesmos números que o coletor Python obtém da API. Os
CSVs normalizados saíram idênticos pelos dois caminhos.

O ogol não serve por este caminho: não manda cabeçalho de CORS, então o
navegador não deixa ler a resposta. Não faz falta.

### 1.5 Consequência: quem coleta é o navegador

```
Você ou o Fred abrem o site      → Cloudflare Access autentica por e-mail
        ↓ aperta "Atualizar"
O NAVEGADOR busca as 76 rodadas no Sofascore          (~25 s)
        ↓ POST /api/coletar
O site guarda o JSON íntegro no KV, antes de qualquer normalização
        ↓ workflow_dispatch
GitHub Actions, em runner comum, lê o depósito e recalcula com o motor Python
        ↓
Dados versionados. O site mostra quando foi.
```

Não há runner self-hosted, não há dependência de máquina ligada, não há proxy
pago. O recálculo roda em runner hospedado pelo GitHub porque **não fala com o
Sofascore**: ele lê o depósito, que é alcançável de qualquer IP.

A regra do bruto continua valendo, só mudou de lugar: `/api/coletar` grava no
KV antes de fazer qualquer outra coisa, e só depois pede o recálculo.

O runner self-hosted foi desregistrado e o `coleta.yml` removido. O comando
`python -m bi atualizar` continua existindo para uso manual na máquina do
projeto, que é o caminho de contingência se o site sair do ar.

O que se perde: a coleta passa a depender de a máquina estar ligada. O que se
ganha: continua de graça e sem mudar uma linha do coletor. Um job agendado que
não encontra runner disponível fica na fila e roda quando a máquina voltar.

A alternativa que devolveria a independência da máquina é um proxy residencial
pago (~US$ 3/mês) injetado em `_obter`. Fica registrada, não implementada.

O workflow de coleta imprime esse diagnóstico quando a etapa falha.

---

## 2. Critério de desempate de último recurso: ordem alfabética

A ordem dos critérios é: **pontos → vitórias → saldo de gols → gols pró →
ordem alfabética do nome do clube**. Confronto direto e cartões não existem na
base; se forem desejados, exigem nova fonte.

A ordem alfabética é **insensível a acento**: `SÃO PAULO (SP)` vem antes de
`SPORT (PE)`, como viria numa lista impressa. Comparando os nomes crus, o `Ã`
(U+00C3) cai depois do `P` e a ordem se inverteria.

Isso importa: era exatamente essa a única divergência que o protótipo tinha
contra a matriz do Power BI (2025, Série A, rodada 1 — São Paulo e Sport
empatados em pontos, vitórias, saldo e gols pró). Com a normalização de acento,
a ordem alfabética coincide com o critério de desempate da planilha em **todas**
as 30.400 linhas de 2006–2025.

### 2.1 Desempate declarado: quando a competição decidiu fora da base

A ordem alfabética é determinística, e em empate absoluto ela é tudo o que
sobra. Mas quando a competição **usou** confronto direto ou cartões, ela não é
só arbitrária: ela é errada. Foi o que aconteceu na Série A de 2026 — Mirassol e
Grêmio terminaram com 44 pontos, 11 triunfos, saldo −8 e 42 gols pró, e com o
confronto direto igualado também. Decidiu o cartão amarelo: 96 do Mirassol
contra 97 do Grêmio, 15º e 16º. Pela ordem alfabética o BI publicaria o
contrário.

Buscar cartão exigiria fonte nova para vinte anos de campeonato, para resolver
um caso. A saída é mais barata e mais honesta: o resultado oficial entra como
**fato declarado**, em `cfg.DESEMPATE_DECLARADO`, com o motivo e a fonte ao lado.
Cada regra nomeia a edição, a etapa e o par, e vale sob três condições:

1. **a tabela cheia da edição** — `etapa` é ao mesmo tempo a rodada e o número
   de jogos exigido de cada um dos dois, o que exclui de uma vez os recortes por
   mando, por intervalo de rodadas e por últimos N;
2. **empate absoluto** nos critérios que o motor calcula;
3. **o par fora de ordem** — se o cálculo já pôs o clube certo na frente, não há
   nada a fazer.

Fora disso a regra é inerte: um placar corrigido a desliga sozinha, e em recorte
segue valendo a ordem alfabética, porque ali não existe tabela oficial a que
apelar. A troca é só do par — as outras dezoito linhas não se movem, e as
posições seguem sendo uma permutação de 1 a 20.

A regra vive **duas vezes**, em `bi/config.py` e em `site/public/js/motor.js`,
porque são dois motores e os dois classificam. É `site/testes/motor.test.js`,
contra o gabarito gerado pelo Python, que prova que não divergiram.

---

## 3. Jogo não realizado

Um jogo dado por encerrado sem ter sido disputado e sem pontuação atribuída a
ninguém recebe `status = 'nao_realizado'`. Ele **gera etapa** e **mantém o clube
na classificação**, mas não incrementa `J` e não altera acumulado nenhum.

O único caso na era dos pontos corridos: **Chapecoense × Atlético-MG, 2016,
Série A, rodada 38**, após a tragédia da Chapecoense.

Foi assim que a matriz do Power BI sempre tratou o caso, e é a única leitura que
reproduz aquela tabela: no Excel, os dois clubes têm linha na rodada 38, com
`J = 37`, resultado vazio, pontos congelados nos da rodada 37 — e ainda assim
ocupando as posições 11ª e 4ª.

Descartar a linha, como o protótipo fazia, produz 17 divergências: os 2 clubes
somem da rodada 38 e 15 dos 18 restantes sobem de lugar. Dois mecanismos
independentes sustentam o tratamento correto, e `testes/test_jogo_nao_realizado.py`
prova os dois separadamente:

1. **a grade completa de etapas** mantém os dois clubes na rodada 38, por
   repetição do último acumulado — é ela que segura as posições;
2. **o status `nao_realizado`** mantém o jogo como evento — é ele que segura a
   38ª etapa na ordem cronológica (`JOGO NUM`), que a grade não reconstrói.

**Como dizer isso no site:** "o jogo não foi disputado; nenhum dos dois clubes
recebeu pontos, e a rodada 38 conta como jogada para efeito de posição."

---

## 4. Escopo do histórico

A camada canônica guarda **todos os jogos desde 1937**. As tabelas derivadas
cobrem só **2006 em diante** — a era dos pontos corridos com 20 clubes e 38
rodadas, que é o recorte em que as comparações por rodada fazem sentido.

Ampliar o recorte é mudar uma constante (`ANO_INICIO_BI`), mas exige antes
decidir o que significa "rodada 38" numa edição de 24 clubes ou de mata-mata.

---

## 5. A grade de etapas é completa e preenchida para trás

Todo clube tem linha em toda etapa de 1 até a última com jogo disputado na
edição, mesmo nas etapas em que não jogou. Os acumulados repetem o último valor
conhecido.

Sem isso, o recorte por mando produziria tabelas com menos de 20 clubes: um
clube passa rodadas seguidas sem atuar em casa, e sumiria da classificação de
mandantes naquelas rodadas. Com a grade, "pontos em casa até a rodada X" é o
que se espera que seja.

`etapa_max` é a última etapa em que **algum** clube da edição jogou de fato. É o
que impede uma edição em andamento de publicar 14 tabelas idênticas de rodadas
futuras.

---

## 6. Tapetão nos recortes por mando

O tapetão está lançado na linha do jogo da rodada em que a punição ocorreu.
Quando se filtra por mando, a punição só entra se tiver caído numa rodada em que
o clube jogou naquela condição.

É consequência direta da regra "filtra os jogos, depois acumula", e vale a pena
saber ao ler um número de `criterio = 'CT'` combinado com `local ≠ 'todos'`.
Para `local = 'todos'` — que é o que a classificação usa — o acumulado bate com
a coluna `TAP` da matriz em todas as linhas.

---

## 7. `fato_pontuacao_etapa` agrega edições, não anos

As outras duas tabelas fato têm grão por edição. Esta não: ela responde "com
essa pontuação nessa rodada, que posição se costuma ocupar e onde se costuma
terminar", e isso exige somar várias edições.

Só entram **edições fechadas**, sem jogo pendente. Uma edição em andamento não
tem posição final e envenenaria a estatística. Posição por edição continua
disponível em `fato_posicao_etapa`.

---

## 8. Repositório fora da pasta sincronizada

O repositório mora em `C:\Users\peu\Dev\bi-brasileirao`, fora do Google Drive.
O Drive sincroniza arquivo a arquivo, sem a atomicidade que o `.git` exige — dá
conflito em `index.lock`, packfile pela metade e objeto apagado que volta. O
backup do projeto é o GitHub.

As fontes (`Histórico Campeonato Brasileiro.xlsx` e `de_para_clubes.csv`) foram
copiadas para dentro do repositório. A pasta original no Drive segue intacta.

## 9. Ranking da CBF: dado histórico da Wikipédia, ranking oficial do PDF

O Ranking Nacional de Clubes precisa de três coisas que o BI não tinha: a
posição final na Série C e na Série D, a fase alcançada na Copa do Brasil e o
ranking que a CBF publicou em cada ano. A conta está em `bi/ranking.py`, a
coleta em `ferramentas/ranking/` e o resultado em `dados/ranking/`.

**A convenção vale mais que a enciclopédia.** As tabelas de pontos saíram da
"Convenção de Pontos do Ranking Nacional de Clubes" (Rev. 080, 23/12/2025), e
não da Wikipédia, que reproduz as mesmas tabelas com ao menos um erro de
digitação — 428 onde o oficial diz 424. A **Rev. 050, de 01/03/21**, que veio
anexa ao ofício do ranking de 2022, cobre o que a 080 já não traz: as colunas
da Copa do Brasil de "2017 a 2020" e de "2013 a 2016 e a partir de 2021", a
fase preliminar de 2013 a 2015 (10 pontos) e a preliminar da Série D de 2020 e
2021 (10 pontos), e os **dois bônus** — 400 pontos a quem disputava a
Libertadores e por isso não entrava na Copa do Brasil, até 2012, e 280 ao
**campeão da Copa Sul-Americana** não participante da Copa do Brasil, até 2016. O mesmo valeu para o ranking em si: nas
posições 8 e 9 de 2026 a Wikipédia e o PDF da CBF discordam, e o recálculo deu
o número do PDF nas duas (Athletico 12.656 e Bahia 12.632).

**Edição encerrada vem da Wikipédia; a corrente, do Sofascore.** Edição
encerrada não muda, então a coleta histórica é de uma vez só e fica versionada.
Onde a Wikipédia não fecha a Copa do Brasil, entra o **ogol**: 1989 a 1994,
1999, 2013 e 2014 — nove edições em que o artigo não tem classificação geral nem
chave que o extrator reconheça. "Fechar" é ter a forma de um mata-mata (um
campeão, um vice, dois semifinalistas, quatro nas quartas), e com o ogol as 38
edições fecham. As armadilhas dele estão em `ferramentas/ranking/LEIA.md`; a
mais séria é que o filtro de fase não respeita o escopo da edição, e a mais
traiçoeira é que `/equipe/<slug>/<id>` serve *alguma* ficha, não a pedida — por
isso a UF lida da ficha só vale se o canônico dela for o slug que se pediu.
Para a temporada em curso valem os ids em `cfg.TORNEIOS_RANKING` — Série C 1281,
Série D 10326, Copa do Brasil 373 —, que não entram em `cfg.TORNEIOS` porque o
motor é feito para pontos corridos e a Copa do Brasil é mata-mata.

**A UF é parte da identidade do clube.** Sem ela o Botafogo da Paraíba soma com
o do Rio e o ranking recalculado dá 15.698 onde o oficial diz 2.529. A UF de
cada artigo da Wikipédia está em `dados/ranking/clubes.csv`; a identidade de uma
campanha é o artigo, e não o nome exibido, porque há dois Rio Branco no Espírito
Santo e dois Democrata em Minas.

**As posições de Série A e B até 2005 também vêm da Wikipédia.** O canônico do
BI tem os jogos desde 1937, mas a posição final sai da camada derivada, que é da
era dos pontos corridos com 20 clubes — 2006 em diante. O ranking de 2003 já
precisa da edição de 1998, então as Séries A e B de 1998 a 2005 entram por
`classificacao_final.csv`, e **de 2006 em diante quem manda é o BI**: o
`validar.py` só lê da Wikipédia o ano que o `ab_todos.csv` não cobre, e assim
nada conta duas vezes. Doze edições entraram limpas (A de 1998, 1999 e 2001 a
2005; B de 1998 e 2002 a 2005) e os doze campeões conferem. Quatro ficaram de
fora e estão anotadas no `extrair.py`: A2000 e B2000 são a Copa João Havelange,
um artigo só com uma tabela de 116 clubes em módulos; B1999 não tem seção de
classificação; e a tabela de B2001 começa no 3º colocado.

**São seis os PDFs oficiais que temos**, e cada um deles é conferido inteiro,
clube por clube: 2017, 2021, 2022, 2023, 2025 e 2026. Os de 2022 e 2025 saíram
do próprio site da CBF (`/futebol-brasileiro/ranking`, que só guarda de 2022
para cá); o de **2017 saiu do arquivo da internet**, da notícia
"ranking-da-cbf-atualizado-gremio-e-o-novo-lider" de dezembro de 2016, porque a
CBF tirou do ar as páginas anteriores a 2022.

**O que o recálculo prova.** Batem **exato, clube por clube**, os rankings de
**2022 (239), 2023 (243), 2025 (238) e 2026 (235)** — nenhum divergindo, nenhum
sobrando, nenhum faltando. O de **2021 bate 235 de 236**, com uma única
divergência de valor (o Palmeiras, logo abaixo). O de **2017 bate 219 de 234**.
Contra os vinte primeiros de cada ano, batem **20 em 20 em dez dos catorze
anos**: 2013, 2016, 2017, 2018, 2020, 2022, 2023, 2024, 2025 e 2026.

**O PDF da CBF desmente a Wikipédia seis vezes.** A série por ano que a
Wikipédia mantém tem erro de digitação, e onde há PDF é ele que vale: em 2023
são três linhas (Internacional 11.561 e não 10.561, Grêmio 11.201 e não 10.201,
Bahia 9.289 e não 9.189), em 2026 são duas, e em 2017 o PDF confirma os quatro
números do recálculo que a Wikipédia contradizia — Grêmio 15.038, Corinthians
14.328, Fluminense 11.668 e Atlético Mineiro. Com isso 2017 passou de 16 para
20 em 20, sem mexer numa linha de conta.

**A CBF rebatiza clubes, e o encaixe tem de saber disso.** "Bragantino" (2017)
e "Red Bull Bragantino" (2021 em diante) são um clube; "Vasco" e "Vasco da
Gama", "Brasília" e "Real Brasília", "União Rond." e "União" também. A regra
está no `validar.py` e sai dos próprios PDFs: dois nomes da mesma UF que se
encaixam são o mesmo clube **só se nunca apareceram juntos num ranking** — o
Vitória e o Vitória da Conquista estão lado a lado no de 2021, então são dois, e
o veto ao encaixe continua valendo. O que resta:

* **Até 2012, quem jogava a Libertadores não entrava na Copa do Brasil, e a CBF
  dava a esse clube os pontos das quartas de final (400).** Foi o recálculo que
  denunciou a regra, que a convenção atual não registra — ela só documenta os
  formatos de 2021 para cá —, e a aritmética não deixa dúvida: para cada clube
  do top 20, a diferença entre o publicado e a reconstrução era exatamente
  400 × a soma dos pesos dos anos em que ele esteve fora da Copa do Brasil por
  causa da Libertadores. No ranking de 2013, Corinthians e Internacional
  estavam fora das edições de 2010, 2011 e 2012 (pesos 3, 4 e 5): 400 × 12 =
  4.800, que é a diferença dos dois; o Cruzeiro, fora de 2008 a 2011, dá
  400 × 10 = 4.000; o Palmeiras, fora só de 2009 (peso 2), dá 800. Todas as
  ausências conferem com as listas de participantes da Libertadores, que o
  `libertadores.py` coleta em `libertadores_br.csv`.
* **O campeão da Copa Sul-Americana fora da Copa do Brasil valia 280, até
  2016.** O recálculo achou o número antes da fonte: em 2013 um só clube da
  Libertadores ficou fora da Copa do Brasil, o São Paulo, e a diferença não era
  os 400 da regra antiga, e sim 280 — os rankings de 2014 a 2018 repetem o
  mesmo 280, cada um com o seu peso (1.400, 1.120, 840, 560 e 280). Durante um
  tempo isso ficou no código como uma "cauda" da regra da Libertadores. **Era
  outra regra**, e a Rev. 050 a nomeia: bônus do campeão da Copa Sul-Americana
  não participante da Copa do Brasil, válido até 2016. O valor é o mesmo, o
  motivo não: o São Paulo de 2013 pontuou por ser o campeão da Sul-Americana de
  2012, não por estar na Libertadores. Depois dele o caso não se repete.
* **As fases iniciais da Copa do Brasil se alinham pelo fim.** A convenção
  tabela as fases de cada era contando das oitavas para trás (Fase 4, Fase 3,
  Fase 2, Fase 1 em 2017–2020; Fase 3, Fase 2, Fase 1 nas outras), e uma edição
  com menos rodadas iniciais que a tabela usa as referências vizinhas às
  oitavas, também de trás para frente. A regra reproduz exatamente as quatro
  colunas documentadas, e decide as eras que a convenção não cobre: numa edição
  de 64 clubes, com duas rodadas antes das oitavas, elas valem 100 e 50, não 25
  e 50. Foi o que levou 2013 de 10 para 20 em 20 e 2016 de 16 para 20 em 20.
* **O ranking é uma fotografia do dia em que saiu.** O de um ano retrata a
  temporada anterior como ela estava então, antes do tapetão — e a nossa base
  tem a tabela final, corrigida. Daí duas diferenças, e só nos rankings
  imediatamente seguintes:
  o Palmeiras de 2021 sobra 600, porque a final da Copa do Brasil de 2020 foi
  jogada em março de 2021 e a CBF contou os dois finalistas como finalistas;
  e em 2019 o Sport falta 40 e o América Mineiro sobra 40, que é exatamente uma
  posição da Série A de 2018 (8 pontos × peso 5) — os três pontos que o Sport
  perdeu no tribunal, e que o trocaram de 17º para 18º com o América. Nos
  rankings de 2020 em diante, que já usam a tabela corrigida, os dois batem
  exato. O mesmo aparece em 2014, no caso da Portuguesa de 2013: sem o tapetão,
  Flamengo e Portuguesa ganham duas posições cada (40 pontos no RNC) e
  Coritiba, Bahia, Internacional, Criciúma e Fluminense perdem duas (16 cada) —
  e os desvios observados em 2014 são precisamente −200 no Flamengo (40 × 5),
  +80 no Fluminense e +80 no Internacional. De 2015 em diante, nada.
* **Faltam 2014, 2015 e 2019 nos vinte primeiros.** 2014 é quase todo a
  fotografia da Portuguesa (acima), menos uns 125 pontos dela que seguem sem
  explicação; 2015 é o Palmeiras com 60 a mais; 2019 é o par Sport/América
  Mineiro, que a fotografia explica.
* **A classificação final da CBF ordena por aproveitamento, não por pontos.**
  É o que falta para 2017 fechar inteiro: 12 das 15 divergências que restam no
  PDF de 2017 são um punhado de posições da **Série D de 2014**, e todas as 12
  somem se os clubes eliminados numa mesma fase forem ordenados por pontos
  ganhos sobre pontos disputados. Naquela edição um dos oito grupos tinha seis
  clubes e os outros cinco, então os clubes jogaram 8 ou 10 partidas na fase de
  grupos — e a "Classificação geral" da Wikipédia, que ordena por pontos
  somados, mistura campanhas de tamanhos diferentes. Pelo aproveitamento a
  ordem oficial sai exata, inclusive os desempates (Cabofriense, Penapolense e
  Estrela do Norte, todos com 12 pontos em 24, saem na ordem das vitórias e do
  saldo). O conserto precisa saber em que fase cada clube caiu, que a
  classificação geral não diz — é o próximo passo, e vale para toda a Série C e
  Série D.
* Os formatos antigos da Copa do Brasil ficaram sem tabela oficial antes da
  Rev. 050: `COPA_2017_2020` e `COPA_ATE_2016` começaram como leitura do texto
  da Wikipédia e **hoje conferem com o PDF**. A fase preliminar de 2013 a 2015
  (Acre × Espírito Santo) vale 10 pontos e tem rótulo próprio: a Wikipédia a
  junta à primeira fase, o ogol a separa, e é o ogol que a identifica — três
  clubes em 38 edições (Atlético-AC em 2013, Real Noroeste em 2014, Atlético
  Acreano em 2015).

**Quatro armadilhas da UF, todas achadas pelo recálculo.** A UF vem das
categorias do artigo, e a categoria às vezes nomeia um estado que não é o do
clube:

* **o nome do estado dentro do nome da cidade ou da região.** "Clubes de futebol
  de Ji-Paraná" dava Paraná ao Ji-Paraná, que é de Rondônia, e "Clubes de
  futebol da Região Metropolitana do Vale do Paraíba e Litoral Norte" dava
  Paraíba ao São José de São José dos Campos. Agora o estado só vale se estiver
  no fim do que a categoria localiza, sozinho ou depois de um espaço — cidade e
  região vêm com mais coisa atrás. O parêntese de desambiguação conta das duas
  formas, que "Distrito Federal (Brasil)" e "Campo Grande (Mato Grosso do Sul)"
  guardam o estado em lugares diferentes.
* **Mato Grosso do Sul só existe desde 11 de outubro de 1977.** "Fundações em
  Mato Grosso em 1938" é verdade sobre o Operário de Campo Grande e não decide
  entre MT e MS. Essa categoria deixou de valer para fundação até 1977, e os
  quatro clubes afetados caíram na ficha (Operário e Comercial, de Campo Grande)
  ou na mão (Douradense e Ubiratan, de Dourados) — todos MS, e eram todos MT.
* **a CBF abrevia cidade em duas letras.** O nome reduzido tirava qualquer
  sufixo de duas letras como se fosse UF, e com isso os dois Democrata de Minas
  ("Democrata GV" e "Democrata SL") e os dois Rio Branco do Espírito Santo
  ("Rio Branco" e "Rio Branco VN") viravam um clube só. Agora o sufixo só sai se
  for a UF da própria linha.

* **a categoria pode simplesmente estar errada.** O Clube Atlético do Porto é
  de Caruaru, Pernambuco — o artigo o diz no texto e a infobox o chama de
  "Porto-PE" —, mas a sua única categoria de lugar é "Fundações no Paraná em
  1993". Para esse caso há `UF_ERRADA_NA_WIKI`, no `clubes.py`, que **vence** a
  categoria em vez de só preencher o que falta; cada linha dela tem de dizer
  quem desempatou, e quem desempata é o ranking da CBF, que lista Porto (PE).

Sobram onze clubes que nem o nome reduzido nem o encaixe por palavra alcançam, e
estão escritos um por linha em `NOME_NA_CBF`, no `validar.py` — entre eles o
Ituiutaba, que virou Boa Esporte em 2010, mudou-se para Varginha e é um clube só
com duas épocas de pontos. E uma observação que não é erro nosso: **a UF da CBF
é a federação, não a geografia.** O Luziânia, de Luziânia (GO), está no ranking
como DF.

---

## 10. Série C e Série D entram no canônico, e só nele

O Excel do repositório (`fontes/Histórico Campeonato Brasileiro.xlsx`) cobre as
Séries A e B desde 1937. A **Série C desde 1981** e a **Série D desde 2009**
vêm da planilha que o Pedro mantém no Drive, `Campeonato Brasileiro -
Histórico.xlsx`, aba `Encerrados`: 13.726 jogos que o banco não tinha.

**O extrato é que vira fonte, não a planilha.** A planilha é editada à mão, mora
fora do repositório e o runner da nuvem não a alcança. Então
`ferramentas/historico/extrair_planilha.py` roda na máquina do Pedro, lê a aba e
grava `fontes/jogos_c_d.csv` e `fontes/clubes_novos.csv` — versionados, enxutos
e com as validações feitas antes de gravar: todo clube em campo tem de existir
no cadastro, todo jogo tem placar, data e id único. Se algo falha, não grava
nada. A planilha, essa, **nunca é escrita por fora do Excel**: gravá-la com
openpyxl destrói o Power Query e o Modelo de Dados.

**As duas fontes não se cruzam.** Cada uma cobre séries que a outra não tem — e
é de propósito que as Séries A e B *não* venham da planilha: a aba `Encerrados`
para nelas em 2023, e o Excel do repositório vai até 2025. Vale a pena unificar
quando a `Encerrados` receber A e B de 2024 e 2025.

**A C e a D param no canônico.** As camadas derivadas e o que o site publica
seguem no recorte de sempre — pontos corridos, 20 clubes, Séries A e B de 2006
em diante (`cfg.SERIES` e `cfg.ANO_INICIO_BI` filtram as duas). O que entrou
agora serve à camada do ranking da CBF e aos levantamentos de título,
participação e triunfo que virão depois; o motor não saberia classificar fase de
grupos nem mata-mata, e não precisa.

Duas perdas conhecidas, as duas por falta de lugar no esquema de `jogos`:

* **a rodada da C e da D fica nula** — a aba de origem não a tem, e nas fases de
  grupo e de mata-mata ela não existe mesmo;
* **a disputa de pênaltis fica fora do banco** (188 jogos). O extrato a guarda em
  `penaltis_m`/`penaltis_v`, então nada se perdeu em disco; num mata-mata é ela
  que diz quem passou, e o dia em que isso for contar, a coluna entra no
  canônico — para as quatro séries ao mesmo tempo.

---

## 11. O que o site publica do ranking da CBF

`site/public/dados/ranking.json` é a camada que as duas telas de **Rankings**
leem. Três decisões se tomaram ao montá-la.

**Por ano, o PDF oficial manda.** Onde a CBF publicou o ranking — 2017, 2021,
2022, 2023, 2025 e 2026 —, o que vai ao site são os pontos e as posições do
PDF, na ordem dele, inclusive nos empates que a CBF resolveu de um jeito que a
ordenação por pontos não reproduz. Nos outros anos vai o recálculo pela
convenção. A tela diz de onde saiu cada ano, e o teste
`testes/test_rnc.py::test_o_recalculo_bate_com_o_pdf_da_cbf` garante que os dois
caminhos dão no mesmo nos quatro anos em que já batem clube a clube.

**O último ano é o seguinte ao da última edição.** O RNC de um ano usa as cinco
temporadas anteriores: com 2026 encerrado, o ranking de **2027 já está inteiro
determinado** e entra na tela antes de a CBF publicá-lo, com o contorno
tracejado na pílula do ano e o círculo oco no gráfico de evolução. Não é
projeção: é a mesma conta, sobre edições que acabaram.

**O RNF é o RNC somado por federação.** Não é outro ranking nem outra tabela de
pontos — conferido contra os PDFs de federações de 2017 e 2022, 12 de 12 e 13 de
13, sem um ponto de diferença. Por isso a visão "por federação" sai da mesma
lista de clubes, somada por UF, e o filtro de estado não existe nela: a
federação **é** o estado.

Uma observação de dado que valeu correção: o PDF de 2025 e o de 2026 escrevem
`ipatinga` em caixa baixa, sozinho entre duzentos e trinta e cinco nomes. É
digitação da CBF, e `rnc.nome_bonito` agora normaliza caixa baixa inteira do
mesmo jeito que já normalizava caixa alta.
