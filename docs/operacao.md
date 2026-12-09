# Operação

Como o sistema é operado no dia a dia, e o que fazer quando algo quebra.
Escrito em 29/08/2026.

---

## O caminho normal

Abrir **https://bi-brasileirao.pages.dev**, entrar com o e-mail cadastrado, e
apertar **Atualizar dados**. Deixar a aba aberta uns 25 segundos, até a barra
chegar ao fim. O recálculo continua sozinho depois disso — pode fechar a aba.

Quem coleta é o navegador. Quem recalcula é a nuvem do GitHub. Nenhuma máquina
precisa estar ligada além da de quem apertou.

---

## As peças e onde elas moram

| Peça | Onde | Para que serve |
|---|---|---|
| Site e funções de `/api` | Cloudflare Pages, projeto `bi-brasileirao` | página do botão e depósito |
| Depósito do JSON bruto | Cloudflare KV, namespace `DEPOSITO` | guarda o bruto antes de normalizar |
| Login | Cloudflare Access, team `spring-snow-35cf` | só os e-mails cadastrados entram |
| Recálculo | GitHub Actions, `recalculo.yml` | motor Python, em runner comum |
| Planilha histórica | Google Drive, `Podcast45\Novo BI Brasileirão` | Série C e Série D; editada à mão pelo Pedro |

### Quando a planilha histórica muda

A planilha `Campeonato Brasileiro - Histórico.xlsx` é a fonte das Séries C e D
e mora no Drive — o runner da nuvem não a alcança. Depois de mexer nela, rodar
na máquina do Pedro:

```
python ferramentas/historico/extrair_planilha.py
python -m bi construir
```

O primeiro comando lê a aba `Encerrados` e grava `fontes/jogos_c_d.csv` e
`fontes/clubes_novos.csv`, que são o que o banco lê. Ele confere antes de
gravar, e não grava nada se algum clube em campo estiver fora do cadastro. O
segundo reconstrói o banco. **A planilha nunca é escrita por fora do Excel** —
ver `docs/decisoes.md`.

### Segredos, e de que lado ficam

| Nome | Onde está gravado | Para que |
|---|---|---|
| `CHAVE` | secret do Pages **e** secret `BI_NUVEM_CHAVE` do repositório | autentica o GitHub nas rotas `/api/bruto` e `/api/concluido` |
| `GITHUB_TOKEN` | secret do Pages | deixa o site disparar o recálculo |
| `BI_NUVEM_URL` | variável do repositório | endereço do site, para o recálculo saber onde ler |
| `CLOUDFLARE_API_TOKEN` | secret do repositório | deixa o recálculo republicar o site |
| `CLOUDFLARE_ACCOUNT_ID` | variável do repositório | conta onde o Pages mora |

**`CHAVE` tem de ser idêntica dos dois lados.** Trocar num só quebra o recálculo
com 401.

### As duas aplicações do Access

Uma tranca o site; a outra libera as rotas que o GitHub usa, porque um runner
não tem como fazer login por e-mail.

| Aplicação | Destino | Política |
|---|---|---|
| `BI Brasileirão` | `bi-brasileirao.pages.dev`, sem path | **Allow** → Emails |
| `BI Brasileirão — rotas de máquina` | mesmo domínio, paths `api/bruto` e `api/concluido` | **Bypass** → Everyone |

O Access resolve pelo caminho mais específico, então a segunda vence nas duas
rotas mesmo com a primeira por cima. As rotas liberadas não ficam abertas: elas
exigem o cabeçalho `x-chave`.

> **Cuidado ao cadastrar destino.** O campo *Domain* já contém
> `bi-brasileirao.pages.dev` inteiro. Preencher *Subdomain* também produz
> `bi-brasileirao.bi-brasileirao.pages.dev`, que não existe — e o site fica
> aberto sem dar nenhum sinal. Deixe *Subdomain* vazio.

> **As URLs de preview não passam pelo Access.** Todo deploy do Pages cria um
> endereço `<hash>.bi-brasileirao.pages.dev`, e uma aplicação registrada no
> hostname exato não o cobre — medido em 06/09/2026: produção devolve 302 para
> o login, os previews devolvem 200 com o site inteiro. Para fechar, acrescente
> à aplicação **BI Brasileirão** uma segunda entrada de *Public hostname* com
> *Subdomain* `*` e *Domain* `bi-brasileirao.pages.dev`. As rotas de máquina
> continuam liberadas porque o Access resolve pelo caminho mais específico.

---

## Dar acesso a mais alguém

Zero Trust → `Access controls` → `Applications` → **BI Brasileirão** → a policy
**Eu** → acrescentar o e-mail em *Include → Emails*. A pessoa recebe um código
por e-mail no primeiro acesso. Até 50 pessoas no plano gratuito.

---

## Trocar o `GITHUB_TOKEN`

Necessário quando o token vence, ou sempre que ele for exposto.

1. [github.com/settings/personal-access-tokens](https://github.com/settings/personal-access-tokens)
   → **Delete** no token antigo (para token fine-grained, apagar é revogar).
2. **Generate new token**: *Only select repositories* → `bi-brasileirao`;
   permissão **Actions: Read and write**; `Metadata: Read-only` entra sozinho.
3. Gravar o valor no Pages, pelo painel:
   **Compute → Workers & Pages → bi-brasileirao → Settings → Variables and
   Secrets → Add**, nome `GITHUB_TOKEN`, tipo **Secret**.
4. Republicar, senão o valor novo não vale:
   `cd site && npx wrangler pages deploy`
5. Conferir apertando o botão no site.

> **Pelo terminal, a sintaxe engana.** `wrangler pages secret put GITHUB_TOKEN`
> espera o **nome** no comando e pede o **valor** num prompt depois. Colar o
> token no lugar do nome grava o token *como nome de secret* — e nome de secret
> não é criptografado, aparece em texto puro na listagem e no painel. Já
> aconteceu duas vezes aqui. Pelo painel os campos são rotulados e não há como
> errar.

---

## Publicar o site

O recálculo republica sozinho, desde que `CLOUDFLARE_API_TOKEN` exista. **Sem
ele o botão atualiza os dados no repositório e o site continua mostrando os de
antes** — o passo avisa em amarelo em vez de falhar, porque o recálculo em si
terminou bem.

Para criar: painel da Cloudflare → **Manage Account → API Tokens → Create
Token**, modelo *Edit Cloudflare Workers* (ou permissão `Cloudflare Pages:
Edit` na conta). Depois:

```
gh secret set CLOUDFLARE_API_TOKEN --repo pedropereiraq/bi-brasileirao
gh variable set CLOUDFLARE_ACCOUNT_ID --repo pedropereiraq/bi-brasileirao --body <id da conta>
```

Publicar à mão, quando precisar:

```
cd site && npx wrangler pages deploy public --project-name bi-brasileirao --branch main
```

O `cd site` é obrigatório. O wrangler procura a pasta `functions` **ao lado de
onde ele roda**, não dentro do diretório publicado: rodando da raiz do
repositório ele não encontra `site/functions`, publica um site só de estático e
apaga as Functions que estavam no ar — sem erro nenhum, sem aviso nenhum.

O sintoma, quando isso acontece, aparece longe da causa: `/api/bruto` passa a
devolver o `index.html` com status 200, o POST de `/api/concluido` leva 405, o
botão de atualizar fica girando para sempre e o site continua no ar como se
nada tivesse acontecido. Para conferir depois de publicar:

```
curl -s -o /dev/null -w '%{content_type}
'   'https://bi-brasileirao.pages.dev/api/bruto?serie=A&ano=2000'
```

Tem de responder `application/json` — é o 401 da rota reclamando da chave
ausente, que prova que a Function está lá. Se vier `text/html`, o deploy saiu
sem elas. O passo de publicação do recálculo faz essa mesma verificação e falha
quando ela não passa.

---

## Quando algo quebra

**O botão diz 403.** A conexão de quem apertou está sendo recusada pela fonte.
VPN corporativa e rede de datacenter causam isso. Tentar de uma conexão
doméstica.

**O site fica em "pedido" e não sai.** O recálculo não partiu ou não avisou.
Olhar as execuções em
[Actions](https://github.com/pedropereiraq/bi-brasileirao/actions). Se não há
execução nenhuma, o `GITHUB_TOKEN` provavelmente venceu — ver acima.

**O recálculo falha com 401.** A `CHAVE` está diferente entre o Pages e o
repositório. Regravar as duas com o mesmo valor.

**A fonte mudou de formato.** Os snapshots brutos estão versionados em
`dados/bruto/sofascore/`. Nada do que já foi coletado se perde: corrige-se o
`normalizar()` e roda `python -m bi construir` de novo.

**O site saiu do ar.** A coleta continua possível da máquina do projeto, que tem
IP residencial: `python -m bi atualizar`.

**A suíte local mexeu no gabarito.** `pytest testes/` regrava
`site/testes/gabarito.json` a partir do que a máquina tem, e na entressafra a
edição em curso simplesmente não está lá — o arquivo volta sem a A2026. Não é
falha de teste: é o gabarito perdendo uma edição. Conferir com
`git diff --stat site/testes/gabarito.json` depois de rodar a suíte e desfazer
com `git checkout -- site/testes/gabarito.json`.

**Medir o que ainda responde**, de onde quer que seja:
`python -m ferramentas.diagnostico_fontes`

---

## O que checar de tempos em tempos

- **Validade do `GITHUB_TOKEN`: vence em 26/11/2026.** Quando vencer, o botão
  vai continuar coletando e guardando, mas o recálculo não dispara — e a falha
  é silenciosa: o site fica em "pedido" e nada acontece. Renovar antes disso.
- **Virada de ano.** A partir de 1º de janeiro o site pede o ano novo. Se a
  temporada ainda não foi publicada pela fonte, a coleta falha até publicarem.
  Os ids conhecidos ficam em `bi/config.py`, em `TEMPORADAS`.
- **Clubes novos.** Todo ano sobem e descem times. `fontes/de_para_clubes.csv`
  precisa das 40 equipes da temporada; a coleta para com erro nomeando quem
  falta.
