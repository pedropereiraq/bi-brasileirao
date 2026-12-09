/**
 * Página do ranking da CBF.
 *
 * O RNC não é um ranking do Brasileirão: ele soma Série A, B, C, D e Copa do
 * Brasil dos cinco anos anteriores, com peso maior para o mais recente. Por
 * isso esta tela não tem série nem rodada — o recorte dela é o ano do ranking,
 * e nada mais.
 *
 * O ano já inclui o seguinte, que a CBF ainda não publicou: em dezembro as
 * cinco edições que contam para o ranking do ano que vem já terminaram todas,
 * e o ranking está inteiro determinado. Ele entra com o contorno tracejado.
 */
import { ligarPaginaDeCard, definirMensagemSemCard } from "/js/pagina_card.js";
import { montarCartao, POR_PAGINA_RNC } from "/js/cartao_ranking_cbf.js";
import { paginas } from "/js/campanhas_historicas.js";
import {
  COM_ARTIGO_DA_REGIAO, COM_ARTIGO_DA_UF, VISOES, anoAnterior, ehPrevia,
  fichaDaUf, milhar, rankingDoAno, regioesDisponiveis, rotuloDaFonte,
  sinalDaVariacao, ufsDisponiveis, ultimoAno,
} from "/js/ranking_cbf.js";

const estado = {
  dados: null,
  ano: null, visao: "equipe", regiao: "", uf: "",
  paginaAtual: 1, linhas: [], total: 0,
  titulo: "", subtitulo: "", nota: "", destaque: null,
  aoDestacar: (chave) => {
    estado.destaque = estado.destaque === chave ? null : chave;
    aplicar();
  },
};

const el = (id) => document.getElementById(id);
let redesenhar = () => {};

inicializar().catch((erro) => {
  el("aviso-card").hidden = false;
  el("aviso-card").textContent = `não foi possível carregar: ${erro.message}`;
});

async function inicializar() {
  definirMensagemSemCard("nenhum clube sobrou com estes filtros");
  redesenhar = ligarPaginaDeCard(() => montarCartao(estado));

  estado.dados = await fetch("/dados/ranking.json").then((r) => r.json());
  estado.ano = ultimoAno(estado.dados);

  montarChaves("visao", VISOES, (v) => {
    estado.visao = v;
    // O estado não existe na visão por federação: a federação **é** o estado,
    // e escolher um deixaria uma linha só na tela.
    if (v === "federacao") estado.uf = "";
    estado.paginaAtual = 1;
    estado.destaque = null;
    escreverListas();
    aplicar();
  });

  montarChaves("ano", estado.dados.anos.map((ano) => [String(ano), String(ano)]),
    (v) => {
      estado.ano = Number(v);
      estado.paginaAtual = 1;
      aplicar();
    },
    (v) => (ehPrevia(estado.dados, Number(v)) ? ' data-previa="sim"' : ""));

  for (const id of ["regiao", "uf"]) {
    el(id).addEventListener("change", () => {
      estado[id] = el(id).value;
      if (id === "regiao") estado.uf = "";
      escreverListas();
      estado.paginaAtual = 1;
      aplicar();
    });
  }

  el("pagina").addEventListener("input", () => {
    estado.paginaAtual = Number(el("pagina").value);
    aplicar();
  });
  el("anterior").addEventListener("click", () => virar(-1));
  el("proxima").addEventListener("click", () => virar(1));
  el("limpar-destaque").addEventListener("click", () => {
    estado.destaque = null;
    aplicar();
  });

  escreverListas();
  aplicar();
}

/**
 * As pílulas de um filtro. `extra` acrescenta atributos a uma pílula — é por
 * ela que o ano de prévia ganha o contorno tracejado.
 */
function montarChaves(id, itens, aoEscolher, extra = () => "") {
  const caixa = el(id);
  caixa.innerHTML = itens
    .map(([valor, rotulo]) => `<button type="button" class="chave"
           data-valor="${valor}"${extra(valor)}
           aria-pressed="false">${rotulo}</button>`).join("");
  caixa.addEventListener("click", (evento) => {
    const botao = evento.target.closest(".chave");
    if (botao) aoEscolher(botao.dataset.valor);
  });
}

function pintarChaves(id, escolhido) {
  for (const botao of el(id).children) {
    botao.setAttribute("aria-pressed", String(botao.dataset.valor === escolhido));
  }
}

/* -------------------------------------------------------------- filtros */
function escreverListas() {
  const regioes = regioesDisponiveis(estado.dados);
  el("regiao").innerHTML = '<option value="">todas</option>'
    + regioes.map((r) => `<option value="${r}">${r}</option>`).join("");
  el("regiao").value = estado.regiao;

  const ufs = ufsDisponiveis(estado.dados, estado.regiao);
  el("uf").innerHTML = '<option value="">todos</option>'
    + ufs.map((u) => `<option value="${u}">`
      + `${u} · ${fichaDaUf(estado.dados, u).nome ?? u}</option>`).join("");
  el("uf").value = estado.uf;

  const porFederacao = estado.visao === "federacao";
  el("uf").disabled = porFederacao;
  el("dica-uf").textContent = porFederacao
    ? "não vale por federação: a federação é o estado" : "";
}

/* --------------------------------------------------------------- textos */
function tituloDoRanking() {
  const porFederacao = estado.visao === "federacao";
  const partes = [porFederacao
    ? `O ranking das federações na CBF em ${estado.ano}`
    : `O ranking da CBF em ${estado.ano}`];

  if (!porFederacao && estado.uf) {
    partes.push(`entre os clubes ${COM_ARTIGO_DA_UF[estado.uf] ?? estado.uf}`);
  } else if (estado.regiao) {
    const regiao = COM_ARTIGO_DA_REGIAO[estado.regiao] ?? estado.regiao;
    partes.push(porFederacao ? regiao : `entre os clubes ${regiao}`);
  }
  return partes.join(" ");
}

function subtituloDoRanking() {
  const porFederacao = estado.visao === "federacao";
  const nome = porFederacao ? "federações" : "clubes";
  const recorte = estado.linhas.length === estado.total
    ? "" : `${estado.linhas.length} de ${estado.total} ${nome} · `;
  return `${recorte}${rotuloDaFonte(estado.dados, estado.ano)}`;
}

/**
 * A nota do rodapé do card.
 *
 * Curta por obrigação: ela divide a linha com a assinatura, que é desenhada à
 * direita por cima de quem passar do meio. Cabem cerca de cento e setenta
 * caracteres, e por isso cada pedaço aqui é uma frase de fôlego curto.
 */
function notaDoRanking() {
  const antes = anoAnterior(estado.dados, estado.ano);
  const pedacos = [];
  if (estado.regiao || estado.uf) {
    pedacos.push("No recorte, a posição continua sendo a do ranking inteiro.");
  }
  if (antes) pedacos.push(`A variação é contra ${antes}.`);
  pedacos.push(ehPrevia(estado.dados, estado.ano)
    ? `O ranking de ${estado.ano} a CBF ainda não publicou.`
    : rotuloDaFonte(estado.dados, estado.ano) === "do PDF oficial da CBF"
      ? "Pontos e posições saem do PDF oficial."
      : "Sem PDF deste ano: pontos recalculados pela convenção.");
  return pedacos.join(" ");
}

/* -------------------------------------------------------------- páginas */
function virar(passo) {
  const quantas = paginas(estado.linhas.length, POR_PAGINA_RNC);
  estado.paginaAtual = Math.min(Math.max(1, estado.paginaAtual + passo), quantas);
  aplicar();
}

function aplicar() {
  pintarChaves("visao", estado.visao);
  pintarChaves("ano", String(estado.ano));

  estado.linhas = rankingDoAno(estado.dados, {
    ano: estado.ano, visao: estado.visao,
    regiao: estado.regiao, uf: estado.uf,
  });
  estado.total = rankingDoAno(estado.dados,
    { ano: estado.ano, visao: estado.visao }).length;

  const quantas = paginas(estado.linhas.length, POR_PAGINA_RNC);
  estado.paginaAtual = Math.min(Math.max(1, estado.paginaAtual), quantas);
  estado.titulo = tituloDoRanking();
  estado.subtitulo = subtituloDoRanking();
  estado.nota = notaDoRanking();

  const aceso = estado.linhas.find((l) => l.chave === estado.destaque);
  if (estado.destaque !== null && !aceso) estado.destaque = null;
  el("limpar-destaque").hidden = estado.destaque === null;
  el("resumo-destaque").textContent = aceso
    ? `${aceso.nome} em destaque · ${aceso.posicao}º com `
      + `${milhar(aceso.pontos)} pontos · ${sinalDaVariacao(aceso.variacao)}`
    : "";

  const barra = el("pagina");
  barra.max = String(quantas);
  barra.value = String(estado.paginaAtual);
  barra.disabled = quantas === 1;
  el("anterior").disabled = estado.paginaAtual === 1;
  el("proxima").disabled = estado.paginaAtual === quantas;
  el("resumo-pagina").textContent = estado.linhas.length
    ? `${estado.linhas.length} `
      + `${estado.visao === "federacao" ? "federações" : "clubes"}`
      + `${quantas > 1 ? ` · página ${estado.paginaAtual} de ${quantas}` : ""}`
    : "";
  el("resumo-ano").textContent = rotuloDaFonte(estado.dados, estado.ano);

  redesenhar();
}
