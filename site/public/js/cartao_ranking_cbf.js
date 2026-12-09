/**
 * Card: o ranking da CBF de um ano.
 *
 * Duas coisas separam esta tela de um ranking qualquer do BI. A primeira é que
 * **a posição é a oficial, sempre**: num recorte por região os números pulam
 * (1º, 8º, 14º) porque o ranking dos clubes do Nordeste é onde eles estão no
 * Brasil, e não uma tabela nova de 1 a 60. A segunda é a coluna de variação:
 * o RNC é um ranking móvel, e o que se quer saber dele é quem subiu.
 *
 * Quatro colunas de vinte linhas, e não três de vinte e cinco: a linha aqui
 * tem dois números, e o ranking tem duzentos e quarenta clubes — espalhar é
 * melhor do que paginar.
 */
import {
  CARD, COR, MARGEM, texto, caixa, linhaH, cortar, imagem, desenharEscudo,
} from "/js/cartao.js";
import { pagina, paginas } from "/js/campanhas_historicas.js";
import { milhar, sinalDaVariacao } from "/js/ranking_cbf.js";

export const POR_PAGINA_RNC = 80;

const COLUNAS = 4;
const LINHAS = POR_PAGINA_RNC / COLUNAS;
const VAO = 16;
const ALTURA_LINHA = 31;

const CAMPOS = { posicao: 34, escudo: 22, pontos: 58, variacao: 38 };
const LARGURA_MAXIMA = 420;

/** `{ linhas, ano, visao, titulo, subtitulo, paginaAtual, destaque }`. */
export function montarCartao(estado) {
  const { linhas: todas, ano, visao, titulo, subtitulo, nota, paginaAtual,
          destaque, aoDestacar } = estado;
  if (!todas?.length) return null;

  const quantas = paginas(todas.length, POR_PAGINA_RNC);
  const atual = Math.min(Math.max(1, paginaAtual || 1), quantas);
  const linhas = pagina(todas, atual, POR_PAGINA_RNC);
  const porFederacao = visao === "federacao";

  const spec = {
    titulo,
    subtitulo: `${subtitulo}${quantas > 1 ? ` · página ${atual} de ${quantas}` : ""}`,
    arquivo: `ranking-cbf-${ano}-${visao}-${atual}`,
    numeros: faixa(todas, porFederacao),
    nota,
    corpo: async (ctx, y) => {
      const topo = y + 32;
      const base = CARD.altura - 84;
      // Quantas colunas a página de fato precisa, e não quantas cabem: as
      // vinte e sete federações em quatro colunas deixariam sete linhas em
      // cada e três quartos do card em branco.
      const usadas = Math.min(COLUNAS, Math.ceil(linhas.length / LINHAS));
      const disponivel = CARD.largura - MARGEM * 2 - VAO * (usadas - 1);
      const largura = Math.min(LARGURA_MAXIMA, disponivel / usadas);
      const x0 = (CARD.largura - (largura * usadas + VAO * (usadas - 1))) / 2;
      const porColuna = Math.ceil(linhas.length / usadas);
      const altura = Math.min(ALTURA_LINHA, (base - topo) / porColuna);

      const alvos = [];
      for (const [i, linha] of linhas.entries()) {
        const coluna = Math.floor(i / porColuna);
        const x = x0 + coluna * (largura + VAO);
        const yl = topo + (i % porColuna) * altura;

        if (i % porColuna === 0) cabecalho(ctx, { x, largura, y: topo - 13 });
        await desenharLinha(ctx, {
          linha, x, largura, y: yl, altura, porFederacao,
          aceso: destaque !== "" && destaque !== null && linha.chave === destaque,
        });
        alvos.push({ chave: linha.chave, x, y: yl, l: largura, a: altura,
                     ...dicaDaLinha(linha, porFederacao) });
      }

      spec.hover = {
        pontos: alvos, eixo: "caixa", unidade: "",
        topo: y, alturaPlot: base - y,
        x0: MARGEM, x1: CARD.largura - MARGEM, largura: 20,
        aoClicar: (alvo) => aoDestacar?.(alvo.chave),
      };
    },
  };
  return spec;
}

/**
 * A faixa de números.
 *
 * O líder manda na manchete, porque é o que se lê primeiro num ranking. As
 * outras três caixas respondem ao que a tabela sozinha não responde: quantos
 * entraram no recorte, quem mais subiu e quem mais caiu — um ranking móvel
 * conta a história do movimento, e não do lugar.
 */
function faixa(linhas, porFederacao) {
  const lider = linhas[0];
  const comVariacao = linhas.filter((l) => l.variacao !== null);
  const subiu = comVariacao.reduce(
    (melhor, l) => (l.variacao > melhor.variacao ? l : melhor), comVariacao[0]);
  const caiu = comVariacao.reduce(
    (pior, l) => (l.variacao < pior.variacao ? l : pior), comVariacao[0]);
  const quem = (l) => `${l.nome}${porFederacao ? "" : ` (${l.uf})`}`;

  const caixas = [
    { valor: milhar(lider.pontos), destaque: "azul",
      nome: `${lider.posicao}º · ${quem(lider)}` },
    { valor: `${linhas.length}`,
      nome: porFederacao ? "federações no recorte" : "clubes no recorte" },
  ];

  if (subiu && subiu.variacao > 0) {
    caixas.push({ valor: sinalDaVariacao(subiu.variacao),
                  nome: `quem mais subiu · ${quem(subiu)}` });
  }
  if (caiu && caiu.variacao < 0) {
    caixas.push({ valor: sinalDaVariacao(caiu.variacao),
                  nome: `quem mais caiu · ${quem(caiu)}` });
  }
  // A faixa só existe de três caixas em diante; no primeiro ano do RNC não há
  // variação nenhuma, e duas caixas sozinhas ficariam desenhadas pela metade.
  return caixas.length >= 3 ? caixas : [];
}

/** As colunas de números, da direita para a esquerda. */
function xDosNumeros(x, largura) {
  const variacao = x + largura - 4;
  const pontos = variacao - CAMPOS.variacao;
  return { pontos, variacao };
}

function cabecalho(ctx, { x, largura, y }) {
  const rotulo = (t, xr, alinha = "left") =>
    texto(ctx, t, xr, y, { tamanho: 9, peso: 700, maiuscula: true, espaco: .7,
                           alinha, cor: COR.cinzaEscuro });
  const emX = xDosNumeros(x, largura);

  rotulo("#", x + 4);
  rotulo("clube", x + CAMPOS.posicao + CAMPOS.escudo + 6);
  rotulo("pts", emX.pontos, "right");
  rotulo("var", emX.variacao, "right");
}

/** A cor da variação: subir é o lado bom, cair é o ruim, estrear é neutro. */
function corDaVariacao(variacao) {
  if (variacao === null || variacao === 0) return COR.cinzaEscuro;
  return variacao > 0 ? COR.positivo : COR.negativo;
}

async function desenharLinha(ctx, { linha, x, largura, y, altura,
                                    porFederacao, aceso = false }) {
  const meio = y + altura / 2;
  const emX = xDosNumeros(x, largura);
  linhaH(ctx, x, x + largura, y + altura, COR.linha);

  if (aceso) {
    ctx.save();
    ctx.globalAlpha = .17;
    caixa(ctx, x, y + 1, largura, altura - 3, COR.destaque, 4);
    ctx.restore();
  }

  texto(ctx, linha.posicao, x + 4, meio + 4,
        { tamanho: 11.5, peso: aceso ? 800 : 700,
          cor: aceso ? COR.destaque : COR.cinzaEscuro });

  // Na visão por federação não há escudo: entra a sigla da UF, que é a cara
  // que uma federação tem numa tabela.
  if (porFederacao) {
    texto(ctx, linha.uf, x + CAMPOS.posicao + CAMPOS.escudo / 2, meio + 4,
          { tamanho: 11, peso: 800, alinha: "center", cor: COR.azulMedio });
  } else {
    const lado = Math.min(CAMPOS.escudo, altura - 4);
    const escudo = await imagem(linha.escudo);
    desenharEscudo(ctx, escudo, x + CAMPOS.posicao, meio - lado / 2, lado);
  }

  const inicio = x + CAMPOS.posicao + CAMPOS.escudo + 6;
  const nome = porFederacao ? linha.nome : `${linha.nome} (${linha.uf})`;
  texto(ctx, cortar(ctx, nome, emX.pontos - CAMPOS.pontos - inicio - 6, 12, 700),
        inicio, meio + 4, { tamanho: 12, peso: 700, cor: COR.azulEscuro });

  texto(ctx, milhar(linha.pontos), emX.pontos, meio + 4,
        { tamanho: 12.5, peso: 800, alinha: "right",
          cor: aceso ? COR.destaque : COR.azul });
  texto(ctx, sinalDaVariacao(linha.variacao), emX.variacao, meio + 4,
        { tamanho: linha.estreante ? 9.5 : 11.5, peso: 700, alinha: "right",
          cor: corDaVariacao(linha.variacao) });
}

function dicaDaLinha(linha, porFederacao) {
  const nome = porFederacao ? linha.nome : `${linha.nome} (${linha.uf})`;
  const itens = [
    { rotulo: nome, cor: COR.azul, pontos: null,
      texto: `${milhar(linha.pontos)} pts`,
      detalhe: porFederacao
        ? `a soma dos clubes de ${linha.uf}`
        : `${linha.regiao || "região não identificada"}` },
  ];
  if (!linha.estreante) {
    itens.push({
      rotulo: "contra o ano anterior", cor: corDaVariacao(linha.variacao),
      pontos: null, texto: sinalDaVariacao(linha.variacao),
      detalhe: linha.variacao === 0 ? "ficou na mesma posição"
             : linha.variacao > 0 ? `subiu ${linha.variacao} `
               + `${linha.variacao === 1 ? "posição" : "posições"}`
             : `caiu ${Math.abs(linha.variacao)} `
               + `${Math.abs(linha.variacao) === 1 ? "posição" : "posições"}`,
    });
  }
  return {
    n: `${linha.posicao}º do ranking`,
    itens,
    diferenca: linha.estreante ? {
      rotulo: "estreante", cor: COR.cinzaEscuro,
      texto: "não estava no ranking do ano anterior",
    } : null,
  };
}
