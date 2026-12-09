/**
 * Página da evolução no ranking da CBF.
 *
 * Uma tela de um clube: o eixo é o tempo, e o filtro escolhe de quem é a
 * linha. Região e estado estão aqui para **achar** o clube — são quatrocentos
 * e quinze na lista, e quem procura o Sampaio Corrêa não quer rolar até o S.
 * Eles não recortam o ranking: a posição desenhada é sempre a do Brasil.
 */
import { ligarPaginaDeCard, definirMensagemSemCard } from "/js/pagina_card.js";
import { montarCartao } from "/js/cartao_ranking_evolucao.js";
import { artigo } from "/js/nomes.js";
import {
  MEDIDAS, escolhiveis, evolucao, fichaDaUf, rankingDoAno,
  regioesDisponiveis, ufsDisponiveis, ultimoAno,
} from "/js/ranking_cbf.js";

const estado = {
  dados: null,
  regiao: "", uf: "", chave: null, medida: "pontos",
  escolhido: null, trilha: [], titulo: "", subtitulo: "", nota: "",
};

const el = (id) => document.getElementById(id);
let redesenhar = () => {};

inicializar().catch((erro) => {
  el("aviso-card").hidden = false;
  el("aviso-card").textContent = `não foi possível carregar: ${erro.message}`;
});

async function inicializar() {
  definirMensagemSemCard("escolha uma equipe para desenhar a evolução");
  redesenhar = ligarPaginaDeCard(() => montarCartao(estado));

  estado.dados = await fetch("/dados/ranking.json").then((r) => r.json());
  // Começa pelo líder do ranking mais recente: é a linha que alguém abriria a
  // tela para ver, e deixa o card desenhado antes do primeiro clique.
  const ultimo = rankingDoAno(estado.dados, { ano: ultimoAno(estado.dados) });
  estado.chave = ultimo[0]?.chave ?? null;

  montarChaves("medida", MEDIDAS, (v) => { estado.medida = v; aplicar(); });

  for (const id of ["regiao", "uf"]) {
    el(id).addEventListener("change", () => {
      estado[id] = el(id).value;
      if (id === "regiao") estado.uf = "";
      escreverListas();
      aplicar();
    });
  }
  el("equipe").addEventListener("change", () => {
    estado.chave = Number(el("equipe").value);
    aplicar();
  });

  escreverListas();
  aplicar();
}

function montarChaves(id, itens, aoEscolher) {
  const caixa = el(id);
  caixa.innerHTML = itens
    .map(([valor, rotulo]) => `<button type="button" class="chave"
           data-valor="${valor}" aria-pressed="false">${rotulo}</button>`).join("");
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

  const lista = escolhiveis(estado.dados,
    { regiao: estado.regiao, uf: estado.uf });
  el("equipe").innerHTML = lista.map((c) =>
    `<option value="${c.chave}">${c.nome} (${c.uf})</option>`).join("");
  // Trocar a região pode deixar o clube escolhido fora da lista; nesse caso
  // entra o primeiro dela, e não um select vazio apontando para ninguém.
  if (!lista.some((c) => c.chave === estado.chave)) {
    estado.chave = lista[0]?.chave ?? null;
  }
  if (estado.chave !== null) el("equipe").value = String(estado.chave);
  el("resumo-equipe").textContent = `${lista.length} na lista`;
}

/* --------------------------------------------------------------- textos */
function tituloDoCard() {
  const nome = estado.escolhido.nome;
  return `A evolução ${artigo(nome)} ${nome} no ranking da CBF`;
}

function subtituloDoCard() {
  const medida = estado.medida === "posicao" ? "posição" : "pontos";
  const ficha = fichaDaUf(estado.dados, estado.escolhido.uf);
  const onde = ficha.nome ? `${ficha.nome} · ` : "";
  const trilha = estado.trilha;
  return `${onde}${medida} ano a ano, de ${trilha[0].ano} a `
       + `${trilha[trilha.length - 1].ano}`;
}

/**
 * A nota do rodapé do card — curta, porque divide a linha com a assinatura.
 *
 * O card acrescenta a ela a frase do eixo cortado quando for o caso, então
 * aqui sobra menos espaço do que parece.
 */
function notaDoCard() {
  const fora = estado.dados.anos.length - estado.trilha.length;
  const buraco = fora
    ? `${fora} ${fora === 1 ? "ano" : "anos"} fora do ranking ficam em branco. `
    : "";
  return `${buraco}O ranking de um ano soma as cinco edições anteriores, com `
       + "peso maior para a mais recente.";
}

/* ----------------------------------------------------------------- tela */
function aplicar() {
  pintarChaves("medida", estado.medida);

  estado.escolhido = estado.chave === null ? null
    : { chave: estado.chave, ...estado.dados.clubes[estado.chave] };
  estado.trilha = estado.chave === null ? []
    : evolucao(estado.dados, { chave: estado.chave });

  if (estado.escolhido && estado.trilha.length) {
    estado.titulo = tituloDoCard();
    estado.subtitulo = subtituloDoCard();
    estado.nota = notaDoCard();
  }
  redesenhar();
}
