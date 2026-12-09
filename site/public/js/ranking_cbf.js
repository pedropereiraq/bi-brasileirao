/**
 * A leitura do `ranking.json`: recortes, variação e evolução.
 *
 * O arquivo chega posicional — `[indice do clube, posição, pontos]` por linha,
 * um bloco por ano — porque são quinze anos e mais de quatrocentos clubes, e
 * nome de campo repetido em cada linha seria metade do peso. Aqui ele volta a
 * ser objeto, já filtrado pelo recorte da tela.
 *
 * **A posição é a oficial, sempre.** Num recorte por região, os números pulam
 * (1º, 8º, 14º) e é isso que se quer ver: o ranking dos clubes do Nordeste é
 * onde eles estão no Brasil, não uma tabela nova de 1 a 60. Quantos clubes o
 * recorte tem fica no subtítulo.
 *
 * Módulo puro, sem `document`: o teste em Node olha a conta sem navegador.
 */

/** As duas visões da tela. A federação é o RNC somado por UF. */
export const VISOES = [["equipe", "Por equipe"], ["federacao", "Por federação"]];

/** As duas medidas do gráfico de evolução. */
export const MEDIDAS = [["pontos", "Pontos"], ["posicao", "Posição"]];

const CAMPOS = { CLUBE: 0, POSICAO: 1, PONTOS: 2 };

/** A ficha de uma federação, com nome e região; `{}` para UF desconhecida. */
export const fichaDaUf = (dados, uf) => dados.ufs?.[uf] ?? {};

/** O ano mais recente do arquivo. */
export const ultimoAno = (dados) => dados.anos[dados.anos.length - 1];

/** "pdf" ou "recalculo": de onde saiu o ranking daquele ano. */
export const fonteDoAno = (dados, ano) => dados.fontes?.[String(ano)] ?? "";

/** O ano anterior **dentro do arquivo**, ou `null` no primeiro. */
export function anoAnterior(dados, ano) {
  const i = dados.anos.indexOf(ano);
  return i > 0 ? dados.anos[i - 1] : null;
}

function blocoDoAno(dados, visao, ano) {
  const onde = visao === "federacao" ? dados.federacoes : dados.equipes;
  return onde?.[String(ano)] ?? [];
}

/** A chave de uma linha: o índice do clube, ou a sigla da federação. */
const chaveDaLinha = (visao, linha) => linha[CAMPOS.CLUBE];

/** {chave: posição} de um ano, para medir a variação contra o seguinte. */
function posicoesDoAno(dados, visao, ano) {
  const mapa = new Map();
  if (ano === null) return mapa;
  for (const linha of blocoDoAno(dados, visao, ano)) {
    mapa.set(chaveDaLinha(visao, linha), linha[CAMPOS.POSICAO]);
  }
  return mapa;
}

/**
 * O ranking de um ano, já recortado.
 *
 * `regiao` e `uf` recortam o conjunto; na visão por federação o filtro de
 * estado não existe, porque a federação **é** o estado — escolher um deixaria
 * uma linha só na tela.
 */
export function rankingDoAno(dados, { ano, visao = "equipe", regiao = "", uf = "" }) {
  const antes = posicoesDoAno(dados, visao, anoAnterior(dados, ano));
  const porFederacao = visao === "federacao";
  const saida = [];

  for (const linha of blocoDoAno(dados, visao, ano)) {
    const chave = chaveDaLinha(visao, linha);
    const sigla = porFederacao ? chave : dados.clubes[chave]?.uf ?? "";
    const ficha = fichaDaUf(dados, sigla);
    if (regiao && ficha.regiao !== regiao) continue;
    if (!porFederacao && uf && sigla !== uf) continue;

    const posicao = linha[CAMPOS.POSICAO];
    const anterior = antes.get(chave);
    saida.push({
      chave,
      nome: porFederacao ? (ficha.nome ?? sigla) : dados.clubes[chave]?.nome ?? "",
      uf: sigla,
      regiao: ficha.regiao ?? "",
      escudo: porFederacao ? null : dados.clubes[chave]?.escudo ?? null,
      posicao,
      pontos: linha[CAMPOS.PONTOS],
      // Positivo é subir: a posição do ano passado menos a de agora.
      variacao: anterior === undefined ? null : anterior - posicao,
      estreante: anterior === undefined,
    });
  }
  saida.sort((a, b) => a.posicao - b.posicao || b.pontos - a.pontos);
  return saida;
}

/** As regiões que o recorte da tela pode escolher, na ordem do IBGE. */
export function regioesDisponiveis(dados) {
  const presentes = new Set(Object.values(dados.ufs ?? {})
    .map((f) => f.regiao).filter(Boolean));
  return (dados.regioes ?? []).filter((r) => presentes.has(r));
}

/** Os estados de uma região (ou todos), em ordem alfabética de sigla. */
export function ufsDisponiveis(dados, regiao = "") {
  return Object.entries(dados.ufs ?? {})
    .filter(([, f]) => !regiao || f.regiao === regiao)
    .map(([uf]) => uf)
    .sort();
}

/**
 * Quem pode ser escolhido na tela de evolução, já recortado.
 *
 * Ordena por nome, e não por ranking: é uma lista para achar um clube, e quem
 * procura o Sampaio Corrêa procura pela letra S.
 */
export function escolhiveis(dados, { visao = "equipe", regiao = "", uf = "" } = {}) {
  if (visao === "federacao") {
    return ufsDisponiveis(dados, regiao).map((sigla) => ({
      chave: sigla, nome: fichaDaUf(dados, sigla).nome ?? sigla, uf: sigla,
    })).sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
  }
  const vistos = new Set();
  for (const ano of dados.anos) {
    for (const linha of blocoDoAno(dados, "equipe", ano)) {
      vistos.add(linha[CAMPOS.CLUBE]);
    }
  }
  return [...vistos]
    .map((i) => ({ chave: i, ...dados.clubes[i] }))
    .filter((c) => (!regiao || fichaDaUf(dados, c.uf).regiao === regiao)
                && (!uf || c.uf === uf))
    .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR") || a.uf.localeCompare(b.uf));
}

/**
 * A trilha de um clube pelos anos: um ponto por ano em que ele esteve no
 * ranking.
 *
 * Ano sem o clube não vira zero nem vira ponto: ele simplesmente não está no
 * ranking, e ligar 2015 a 2018 por uma reta inventaria dois anos de vida que
 * não houve. Quem desenha corta a linha onde o ano pula — `cortes` diz onde.
 */
export function evolucao(dados, { chave, visao = "equipe" }) {
  if (chave === null || chave === undefined || chave === "") return [];
  const alvo = visao === "federacao" ? chave : Number(chave);
  const saida = [];
  for (const ano of dados.anos) {
    const linha = blocoDoAno(dados, visao, ano)
      .find((l) => chaveDaLinha(visao, l) === alvo);
    if (!linha) continue;
    saida.push({
      ano,
      posicao: linha[CAMPOS.POSICAO],
      pontos: linha[CAMPOS.PONTOS],
      clubes: blocoDoAno(dados, visao, ano).length,
      fonte: fonteDoAno(dados, ano),
    });
  }
  return saida;
}

/** Os trechos contínuos de uma trilha: anos seguidos viram um traço só. */
export function trechos(trilha) {
  const saida = [];
  for (const ponto of trilha) {
    const ultimo = saida[saida.length - 1];
    if (ultimo && ponto.ano === ultimo[ultimo.length - 1].ano + 1) ultimo.push(ponto);
    else saida.push([ponto]);
  }
  return saida;
}

/** O resumo de uma trilha, para a faixa de números do card. */
export function resumoDaTrilha(trilha, medida = "pontos") {
  if (!trilha.length) return null;
  const valor = (p) => (medida === "posicao" ? p.posicao : p.pontos);
  // Em posição, melhor é o menor número; em pontos, o maior.
  const melhorQue = medida === "posicao"
    ? (a, b) => valor(a) < valor(b)
    : (a, b) => valor(a) > valor(b);

  let melhor = trilha[0];
  let pior = trilha[0];
  for (const ponto of trilha) {
    if (melhorQue(ponto, melhor)) melhor = ponto;
    if (melhorQue(pior, ponto)) pior = ponto;
  }
  const primeiro = trilha[0];
  const ultimo = trilha[trilha.length - 1];
  return {
    melhor, pior, primeiro, ultimo, anos: trilha.length,
    // A variação do primeiro ao último ano da trilha, no sentido de "melhorou":
    // em posição, cair de número é subir.
    variacao: medida === "posicao"
      ? primeiro.posicao - ultimo.posicao
      : ultimo.pontos - primeiro.pontos,
  };
}

/** `1234` -> `1.234`, como a CBF escreve no PDF. */
export const milhar = (n) => Number(n).toLocaleString("pt-BR");

/** `+3`, `-2` ou `=`, para a coluna de variação. */
export function sinalDaVariacao(variacao) {
  if (variacao === null) return "novo";
  if (variacao === 0) return "=";
  return `${variacao > 0 ? "+" : "−"}${Math.abs(variacao)}`;
}

/**
 * O ano que a CBF ainda não publicou.
 *
 * O último ano do arquivo é sempre o do ranking seguinte, montado das edições
 * que já fecharam — em dezembro de 2026 o ranking de 2027 já está inteiro
 * determinado, mas a CBF só o publica em janeiro. Ele entra na tela com o
 * contorno tracejado: a conta é a mesma, a fonte é que ainda não existe.
 */
export const ehPrevia = (dados, ano) =>
  ano === ultimoAno(dados) && fonteDoAno(dados, ano) !== "pdf";

/** Como a tela se explica em uma linha: de onde saiu o ranking daquele ano. */
export function rotuloDaFonte(dados, ano) {
  if (ehPrevia(dados, ano)) {
    return "prévia: as cinco edições que contam já terminaram";
  }
  return fonteDoAno(dados, ano) === "pdf"
    ? "do PDF oficial da CBF"
    : "recálculo pela convenção do RNC";
}

/**
 * O nome de cada federação com a preposição pronta.
 *
 * "entre os clubes de Bahia" não é português, e "entre os clubes da BA" é
 * sigla no meio de uma frase. O artigo de um estado não se deduz do nome —
 * é da Bahia, do Ceará, de Pernambuco, de São Paulo —, então ele vem escrito.
 */
export const COM_ARTIGO_DA_UF = {
  AC: "do Acre", AL: "de Alagoas", AM: "do Amazonas", AP: "do Amapá",
  BA: "da Bahia", CE: "do Ceará", DF: "do Distrito Federal",
  ES: "do Espírito Santo", GO: "de Goiás", MA: "do Maranhão",
  MG: "de Minas Gerais", MS: "de Mato Grosso do Sul", MT: "de Mato Grosso",
  PA: "do Pará", PB: "da Paraíba", PE: "de Pernambuco", PI: "do Piauí",
  PR: "do Paraná", RJ: "do Rio de Janeiro", RN: "do Rio Grande do Norte",
  RO: "de Rondônia", RR: "de Roraima", RS: "do Rio Grande do Sul",
  SC: "de Santa Catarina", SE: "de Sergipe", SP: "de São Paulo",
  TO: "do Tocantins",
};

/** As cinco regiões, com a preposição. Só o Centro-Oeste foge do "do". */
export const COM_ARTIGO_DA_REGIAO = {
  Norte: "do Norte", Nordeste: "do Nordeste", "Centro-Oeste": "do Centro-Oeste",
  Sudeste: "do Sudeste", Sul: "do Sul",
};
