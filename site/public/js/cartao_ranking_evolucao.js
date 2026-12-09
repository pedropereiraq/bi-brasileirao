/**
 * Card: a evolução de um clube no ranking da CBF, ano a ano.
 *
 * Duas medidas, e elas não são a mesma coisa vista de outro jeito. **Pontos**
 * dizem o tamanho da campanha dos cinco anos anteriores, e sobem quando o
 * clube joga mais e melhor. **Posição** diz onde isso o põe entre os outros, e
 * pode cair com os pontos subindo — basta que os vizinhos subam mais. Por isso
 * o eixo da posição vai invertido, com o 1º no alto: na posição, baixar de
 * número é subir.
 *
 * Ano em que o clube não estava no ranking não vira zero nem vira ponto: ele
 * simplesmente não estava, e ligar 2015 a 2018 por uma reta inventaria dois
 * anos que não houve. A linha se parte onde o ano pula.
 */
import {
  CARD, COR, MARGEM, texto, linhaH, polilinha,
} from "/js/cartao.js";
import {
  ehPrevia, milhar, resumoDaTrilha, trechos,
} from "/js/ranking_cbf.js";

const CALHA = 76;

/** `{ dados, trilha, medida, escolhido, titulo, nota }`. */
export function montarCartao(estado) {
  const { dados, trilha, medida, escolhido, titulo, subtitulo, nota } = estado;
  if (!escolhido || !trilha?.length) return null;

  const porPosicao = medida === "posicao";
  const valor = (p) => (porPosicao ? p.posicao : p.pontos);
  const rotulo = (p) => (porPosicao ? `${p.posicao}º` : milhar(p.pontos));
  const resumo = resumoDaTrilha(trilha, medida);
  const extremos = escala(trilha.map(valor), porPosicao);

  const spec = {
    titulo,
    subtitulo,
    arquivo: `ranking-cbf-evolucao-${escolhido.nome}-${medida}`,
    numeros: [
      { valor: rotulo(resumo.melhor), destaque: "azul",
        nome: `melhor ano · ${resumo.melhor.ano}` },
      { valor: rotulo(resumo.pior), nome: `pior ano · ${resumo.pior.ano}` },
      { valor: sinalDoResumo(resumo, porPosicao),
        nome: `${resumo.primeiro.ano} a ${resumo.ultimo.ano}` },
      { valor: `${resumo.anos}`,
        nome: resumo.anos === 1 ? "ano no ranking" : "anos no ranking" },
    ],
    // Eixo cortado se diz cortado: um gráfico que não começa no zero exagera
    // a oscilação de quem olha só a forma da linha, e quem lê o card tem de
    // saber disso sem ir conferir a régua da esquerda.
    nota: extremos.vFundo > 0 && !porPosicao
      ? `${nota} Eixo a partir de ${milhar(extremos.vFundo)}, e não de zero.`
      : nota,
    corpo: async (ctx, y) => {
      const base = CARD.altura - 84;
      const x0 = MARGEM + CALHA;
      const x1 = CARD.largura - MARGEM - 10;
      const topo = y + 26;
      const fundo = base - 30;

      // O eixo do tempo é o arquivo inteiro, e não só os anos do clube: é no
      // vão deixado em branco que se vê que ele passou três anos fora.
      const anos = dados.anos;
      const passo = (x1 - x0) / Math.max(1, anos.length);
      const xDe = (ano) => x0 + (anos.indexOf(ano) + 0.5) * passo;

      const yDe = (v) => topo
        + ((v - extremos.vTopo) / (extremos.vFundo - extremos.vTopo))
          * (fundo - topo);

      for (const marca of extremos.marcas) {
        const ym = yDe(marca);
        linhaH(ctx, x0 - 8, x1, ym, COR.linha);
        texto(ctx, porPosicao ? `${marca}º` : milhar(marca),
              MARGEM + CALHA - 16, ym + 4,
              { tamanho: 10, peso: 700, alinha: "right", cor: COR.cinzaEscuro });
      }

      // Os anos no pé do gráfico. Todos eles, inclusive os que o clube não
      // disputou: é a régua do tempo, não a lista das participações.
      for (const ano of anos) {
        const dentro = trilha.some((p) => p.ano === ano);
        texto(ctx, ano, xDe(ano), base - 10,
              { tamanho: 10.5, peso: dentro ? 700 : 400, alinha: "center",
                cor: dentro ? COR.azulEscuro : COR.cinzaEscuro });
      }

      for (const trecho of trechos(trilha)) {
        if (trecho.length < 2) continue;
        polilinha(ctx, trecho.map((p) => [xDe(p.ano), yDe(valor(p))]),
                  COR.azul, 3);
      }

      const alvos = [];
      for (const ponto of trilha) {
        const px = xDe(ponto.ano);
        const py = yDe(valor(ponto));
        const previa = ehPrevia(dados, ponto.ano);

        ctx.save();
        ctx.fillStyle = COR.fundo;
        ctx.beginPath();
        ctx.arc(px, py, 9, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = COR.azul;
        ctx.beginPath();
        ctx.arc(px, py, previa ? 8 : 6.5, 0, Math.PI * 2);
        ctx.fill();
        // Oco para o ano que a CBF ainda não publicou: a conta está fechada,
        // o PDF é que não existe.
        if (previa) {
          ctx.fillStyle = COR.fundo;
          ctx.beginPath();
          ctx.arc(px, py, 3.5, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();

        texto(ctx, rotulo(ponto), px, py - 14,
              { tamanho: 11, peso: 800, alinha: "center", cor: COR.azul });

        alvos.push({
          n: `${ponto.ano}${previa ? " · prévia" : ""}`,
          x: px - passo / 2, y: topo, l: passo, a: fundo - topo,
          itens: [
            { rotulo: "pontos", cor: COR.azul, pontos: null,
              texto: milhar(ponto.pontos),
              detalhe: "o RNC das cinco edições anteriores" },
            { rotulo: "posição", cor: COR.azulEscuro, pontos: null,
              texto: `${ponto.posicao}º`,
              detalhe: `entre ${ponto.clubes} no ranking` },
          ],
          diferenca: null,
        });
      }

      // Os anos em branco também respondem ao mouse: a resposta é que o clube
      // não estava no ranking, que é informação e não falha.
      for (const ano of anos) {
        if (trilha.some((p) => p.ano === ano)) continue;
        alvos.push({
          n: `${ano}`, x: xDe(ano) - passo / 2, y: topo, l: passo,
          a: fundo - topo, itens: [],
          diferenca: { rotulo: "fora do ranking", cor: COR.cinzaEscuro,
                       texto: "nenhuma edição que contava para este ano" },
        });
      }

      spec.hover = {
        pontos: alvos, eixo: "caixa", unidade: "",
        topo: y, alturaPlot: base - y,
        x0: MARGEM, x1: CARD.largura - MARGEM, largura: 20,
      };
    },
  };
  return spec;
}

/** `+1.240 pts`, `+4 posições` ou `estável`: o resumo da trilha inteira. */
function sinalDoResumo(resumo, porPosicao) {
  if (resumo.anos === 1) return "—";
  if (resumo.variacao === 0) return "=";
  const sinal = resumo.variacao > 0 ? "+" : "−";
  const tamanho = Math.abs(resumo.variacao);
  return porPosicao ? `${sinal}${tamanho}` : `${sinal}${milhar(tamanho)}`;
}

/**
 * Os extremos do eixo e onde passam as linhas de grade.
 *
 * Em pontos o eixo começa no zero: o número é uma soma, e cortar a base dela
 * infla visualmente qualquer oscilação. Em posição o eixo começa no 1º — o
 * topo do ranking é um limite real, não uma escolha de escala — e vai até um
 * pouco abaixo da pior posição da trilha.
 */
function escala(valores, porPosicao) {
  const maior = Math.max(...valores);
  const menor = Math.min(...valores);

  if (!porPosicao) {
    const amplitude = maior - menor;
    // Um clube só, um ano só: não há oscilação para enquadrar, e o eixo volta
    // a ser o do zero. Quem oscila pouco perto do zero também: ali o
    // enquadramento não ganharia nada e a base verdadeira custa pouco.
    if (amplitude === 0 || menor <= maior * .35) {
      const vTopo = passoBonito(maior * 1.08);
      const degrau = passoBonito(vTopo / 5);
      const marcas = [];
      for (let v = 0; v <= vTopo + 1e-9; v += degrau) marcas.push(Math.round(v));
      return { vTopo, vFundo: 0, marcas };
    }
    // O resto do tempo o eixo enquadra os dados: entre doze e dezessete mil
    // pontos, um eixo que começa no zero gasta dois terços do card em branco
    // e achata justamente o que a tela foi feita para mostrar. O corte vai
    // dito na nota do rodapé, e cada ponto leva o número escrito em cima.
    const degrau = passoBonito(amplitude / 4);
    const vFundo = Math.max(0, Math.floor((menor - amplitude * .15) / degrau) * degrau);
    const vTopo = Math.ceil((maior + amplitude * .15) / degrau) * degrau;
    const marcas = [];
    for (let v = vFundo; v <= vTopo + 1e-9; v += degrau) marcas.push(Math.round(v));
    return { vTopo, vFundo, marcas };
  }

  // Com uma trilha curta e no alto do ranking — um clube que foi 2º, 1º e 3º —
  // a folga do fim seria menor do que uma posição.
  const vFundo = Math.max(maior + Math.max(1, Math.round((maior - menor) * .12)),
                          menor + 4);
  const degrau = Math.max(1, passoBonito((vFundo - 1) / 5));
  const marcas = [1];
  for (let v = degrau; v <= vFundo; v += degrau) marcas.push(Math.round(v));
  if (marcas[marcas.length - 1] !== vFundo) marcas.push(vFundo);
  return { vTopo: 1, vFundo, marcas };
}

/** O múltiplo redondo logo acima de `x`: 1, 2, 5, 10, 20, 50, 100… */
function passoBonito(x) {
  if (!(x > 0)) return 1;
  const ordem = 10 ** Math.floor(Math.log10(x));
  for (const fator of [1, 2, 2.5, 5, 10]) {
    if (ordem * fator >= x) return ordem * fator;
  }
  return ordem * 10;
}
