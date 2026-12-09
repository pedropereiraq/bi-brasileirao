/**
 * A leitura do ranking da CBF.
 *
 * O que precisa de guarda é o que o formato posicional esconde: a posição
 * mostrada tem de continuar sendo a oficial depois de um recorte por região,
 * a variação tem de medir contra o ano anterior **do arquivo**, e um ano em
 * que o clube não esteve no ranking não pode virar ponto no gráfico — ligar
 * 2015 a 2018 por uma reta inventa dois anos de vida que não houve.
 *
 *     node --test site/testes/
 */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  anoAnterior, escolhiveis, evolucao, fonteDoAno, rankingDoAno,
  regioesDisponiveis, resumoDaTrilha, sinalDaVariacao, trechos, ufsDisponiveis,
  ultimoAno,
} from "../public/js/ranking_cbf.js";

/** Um arquivo pequeno, escrito à mão: três anos, cinco clubes, três UFs. */
const FALSO = {
  campos: ["clube", "posicao", "pontos"],
  anos: [2025, 2026, 2027],
  fontes: { 2025: "pdf", 2026: "pdf", 2027: "recalculo" },
  regioes: ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"],
  ufs: {
    BA: { nome: "Bahia", regiao: "Nordeste" },
    CE: { nome: "Ceará", regiao: "Nordeste" },
    RJ: { nome: "Rio de Janeiro", regiao: "Sudeste" },
  },
  clubes: [
    { nome: "Bahia", uf: "BA", escudo: "/escudos/BAHIA_BA.svg" },
    { nome: "Ceará", uf: "CE", escudo: null },
    { nome: "Flamengo", uf: "RJ", escudo: null },
    { nome: "Fortaleza", uf: "CE", escudo: null },
    { nome: "Vasco da Gama", uf: "RJ", escudo: null },
  ],
  equipes: {
    2025: [[2, 1, 1000], [0, 2, 900], [4, 3, 800], [1, 4, 700]],
    2026: [[2, 1, 1100], [0, 2, 950], [1, 3, 850], [4, 4, 600]],
    // 2027 estreia o Fortaleza e tira o Vasco: é o caso do furo na trilha.
    2027: [[2, 1, 1200], [1, 2, 1000], [0, 3, 990], [3, 4, 500]],
  },
  federacoes: {
    2025: [["RJ", 1, 1800], ["CE", 2, 700], ["BA", 3, 900]],
    2026: [["RJ", 1, 1700], ["BA", 2, 950], ["CE", 3, 850]],
    2027: [["RJ", 1, 1200], ["CE", 2, 1500], ["BA", 3, 990]],
  },
};

test("o ranking de um ano sai ordenado pela posição oficial", () => {
  const linhas = rankingDoAno(FALSO, { ano: 2026 });
  assert.deepEqual(linhas.map((l) => l.nome),
    ["Flamengo", "Bahia", "Ceará", "Vasco da Gama"]);
  assert.deepEqual(linhas.map((l) => l.posicao), [1, 2, 3, 4]);
  assert.equal(linhas[0].pontos, 1100);
  assert.equal(linhas[0].escudo, null);
  assert.equal(linhas[1].escudo, "/escudos/BAHIA_BA.svg");
});

test("o recorte por região mantém a posição oficial, com os números pulando", () => {
  const linhas = rankingDoAno(FALSO, { ano: 2026, regiao: "Nordeste" });
  assert.deepEqual(linhas.map((l) => l.nome), ["Bahia", "Ceará"]);
  assert.deepEqual(linhas.map((l) => l.posicao), [2, 3],
    "renumerar de 1 a N apagaria onde eles estão no Brasil");
});

test("o recorte por estado só existe na visão por equipe", () => {
  assert.deepEqual(
    rankingDoAno(FALSO, { ano: 2026, uf: "CE" }).map((l) => l.nome), ["Ceará"]);
  // Na federação a UF é a própria linha: o filtro de estado é ignorado.
  assert.equal(
    rankingDoAno(FALSO, { ano: 2026, visao: "federacao", uf: "CE" }).length, 3);
});

test("a variação mede contra o ano anterior do arquivo", () => {
  const linhas = rankingDoAno(FALSO, { ano: 2026 });
  const por = Object.fromEntries(linhas.map((l) => [l.nome, l]));
  assert.equal(por["Flamengo"].variacao, 0);
  assert.equal(por["Ceará"].variacao, 1, "do 4º para o 3º é subir uma");
  assert.equal(por["Vasco da Gama"].variacao, -1);

  // No primeiro ano do arquivo não há contra o que medir.
  for (const linha of rankingDoAno(FALSO, { ano: 2025 })) {
    assert.equal(linha.variacao, null);
    assert.equal(linha.estreante, true);
  }
  assert.equal(anoAnterior(FALSO, 2025), null);
  assert.equal(anoAnterior(FALSO, 2027), 2026);
});

test("quem estreia no ranking não tem variação", () => {
  const por = Object.fromEntries(
    rankingDoAno(FALSO, { ano: 2027 }).map((l) => [l.nome, l]));
  assert.equal(por["Fortaleza"].variacao, null);
  assert.equal(por["Fortaleza"].estreante, true);
  assert.equal(sinalDaVariacao(null), "novo");
  assert.equal(sinalDaVariacao(0), "=");
  assert.equal(sinalDaVariacao(3), "+3");
  assert.equal(sinalDaVariacao(-2), "−2");
});

test("a visão por federação lê o nome do estado", () => {
  const linhas = rankingDoAno(FALSO, { ano: 2027, visao: "federacao" });
  assert.deepEqual(linhas.map((l) => l.nome),
    ["Rio de Janeiro", "Ceará", "Bahia"]);
  assert.deepEqual(linhas.map((l) => l.uf), ["RJ", "CE", "BA"]);
  assert.equal(
    rankingDoAno(FALSO, { ano: 2027, visao: "federacao", regiao: "Sudeste" })
      .length, 1);
});

test("a trilha pula o ano em que o clube não esteve no ranking", () => {
  const vasco = escolhiveis(FALSO).find((c) => c.nome === "Vasco da Gama");
  const trilha = evolucao(FALSO, { chave: vasco.chave });
  assert.deepEqual(trilha.map((p) => p.ano), [2025, 2026]);
  assert.deepEqual(trilha.map((p) => p.posicao), [3, 4]);
  assert.equal(trilha[0].fonte, "pdf");

  const fortaleza = escolhiveis(FALSO).find((c) => c.nome === "Fortaleza");
  assert.deepEqual(evolucao(FALSO, { chave: fortaleza.chave })
    .map((p) => p.ano), [2027]);
});

test("os trechos cortam onde o ano pula", () => {
  const seguidos = [{ ano: 2025 }, { ano: 2026 }, { ano: 2027 }];
  assert.equal(trechos(seguidos).length, 1);
  const comFuro = [{ ano: 2025 }, { ano: 2027 }];
  assert.deepEqual(trechos(comFuro).map((t) => t.length), [1, 1]);
});

test("o resumo troca de sentido entre pontos e posição", () => {
  const bahia = escolhiveis(FALSO).find((c) => c.nome === "Bahia");
  const trilha = evolucao(FALSO, { chave: bahia.chave });
  assert.deepEqual(trilha.map((p) => p.pontos), [900, 950, 990]);

  const pontos = resumoDaTrilha(trilha, "pontos");
  assert.equal(pontos.melhor.pontos, 990);
  assert.equal(pontos.variacao, 90);

  const posicao = resumoDaTrilha(trilha, "posicao");
  assert.equal(posicao.melhor.posicao, 2, "em posição, melhor é o menor número");
  assert.equal(posicao.pior.posicao, 3);
  assert.equal(posicao.variacao, -1, "do 2º para o 3º é piorar uma posição");

  assert.equal(resumoDaTrilha([], "pontos"), null);
});

test("as listas de região e de estado saem do próprio arquivo", () => {
  assert.deepEqual(regioesDisponiveis(FALSO), ["Nordeste", "Sudeste"],
    "na ordem do IBGE, e só as regiões que têm clube");
  assert.deepEqual(ufsDisponiveis(FALSO), ["BA", "CE", "RJ"]);
  assert.deepEqual(ufsDisponiveis(FALSO, "Nordeste"), ["BA", "CE"]);
  assert.equal(ultimoAno(FALSO), 2027);
  assert.equal(fonteDoAno(FALSO, 2027), "recalculo");
});

/* ------------------------------------------------- contra o arquivo real */
const REAL = JSON.parse(readFileSync(
  new URL("../public/dados/ranking.json", import.meta.url), "utf8"));

test("o ranking publicado tem todo ano completo e sem buraco de posição", () => {
  assert.ok(REAL.anos.length >= 15, "quinze anos de RNC, de 2013 em diante");
  assert.equal(REAL.anos[0], 2013);

  for (const ano of REAL.anos) {
    const linhas = rankingDoAno(REAL, { ano });
    assert.ok(linhas.length > 150, `${ano} com poucos clubes`);
    assert.equal(linhas[0].posicao, 1, `${ano} sem primeiro colocado`);
    // A posição só anda para a frente, e empate repete — é como a CBF publica.
    for (let i = 1; i < linhas.length; i++) {
      assert.ok(linhas[i].posicao >= linhas[i - 1].posicao,
        `${ano}: posição andou para trás`);
      assert.ok(linhas[i].pontos <= linhas[i - 1].pontos,
        `${ano}: pontos subiram descendo a tabela`);
    }
    // Toda UF do ranking tem ficha: sem ela o filtro de região perde clube.
    for (const linha of linhas) {
      assert.ok(REAL.ufs[linha.uf], `${ano}: ${linha.nome} sem ficha de UF`);
    }
  }
});

test("a federação é o ranking somado por UF, e nada mais", () => {
  for (const ano of REAL.anos) {
    const porUf = new Map();
    for (const linha of rankingDoAno(REAL, { ano })) {
      porUf.set(linha.uf, (porUf.get(linha.uf) ?? 0) + linha.pontos);
    }
    for (const linha of rankingDoAno(REAL, { ano, visao: "federacao" })) {
      assert.equal(linha.pontos, porUf.get(linha.uf),
        `${ano}: ${linha.nome} não é a soma dos clubes dela`);
    }
  }
});

test("o Flamengo lidera o ranking de 2026, com o número do PDF da CBF", () => {
  const primeiro = rankingDoAno(REAL, { ano: 2026 })[0];
  assert.equal(primeiro.nome, "Flamengo");
  assert.equal(primeiro.pontos, 16314);
  assert.equal(fonteDoAno(REAL, 2026), "pdf");
});
