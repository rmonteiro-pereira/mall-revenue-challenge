/* Ponto único de entrada do dado, e o único módulo desta tela que conhece o arquivo.
 *
 * Mesma regra do painel narrativo: nenhum número é digitado num componente. A tese do
 * projeto é *afirmação = medição*, e um literal numérico num .tsx é uma afirmação sem
 * medição — o mesmo defeito que o guardrail existe para pegar no agente, uma camada
 * acima. Derivar do arquivo é permitido; digitar não é.
 *
 * As agregações também não são inventadas aqui. `AGREGACOES` vive em
 * `src/agent/tools.py` e chega no JSON já filtrada para as que reduzem um conjunto de
 * linhas a um número. Este módulo só implementa o cálculo de cada nome que veio. */

import bruto from './dados.json'
import type { Dados, Linha, Metrica } from './tipos'

export const dados = bruto as unknown as Dados

export const {
  fonte, lojas, meses, tabela, dicionario, procedencia, modelo, qualidade,
  contrato, linhagem,
} = dados

export const metricas = dicionario.metricas

export const eventoDoMes = new Map(meses.map((m) => [m.mes_num, m.evento]))
export const nomeDoMes = new Map(meses.map((m) => [m.mes_num, m.mes_nome]))

/* Evento é função determinística do mês nesta base — 12 pares para 12 meses. O mapa
 * inverso existe porque a interface deixa clicar num evento, e clicar num evento tem
 * que acender os meses dele. A lista é derivada, não escrita. */
export const mesesDoEvento = new Map<string, number[]>()
for (const m of meses) {
  const atual = mesesDoEvento.get(m.evento) ?? []
  atual.push(m.mes_num)
  mesesDoEvento.set(m.evento, atual)
}
export const eventos = [...mesesDoEvento.keys()]

export function metricaPor(chave: string): Metrica {
  return metricas.find((m) => m.chave === chave) ?? metricas[0]
}

export function valor(linha: Linha, chave: string): number {
  const v = linha[chave]
  return typeof v === 'number' ? v : Number.NaN
}

/* -------------------------------------------------------------------- agregação */

type Redutor = (vs: number[]) => number

const REDUTORES: Record<string, Redutor> = {
  media: (vs) => vs.reduce((s, v) => s + v, 0) / vs.length,
  soma: (vs) => vs.reduce((s, v) => s + v, 0),
  maximo: (vs) => Math.max(...vs),
  minimo: (vs) => Math.min(...vs),
  mediana: (vs) => {
    const o = [...vs].sort((a, b) => a - b)
    const meio = o.length >> 1
    return o.length % 2 ? o[meio] : (o[meio - 1] + o[meio]) / 2
  },
}

/** Agregações que o JSON ofereceu E que este módulo sabe calcular. */
export const redutoras = dicionario.redutoras.filter((a) => a.chave in REDUTORES)

/**
 * Reduz linhas a um número — ou a NaN quando não há o que reduzir.
 *
 * Não checa legalidade: quem decide se a operação tem significado é o modelo
 * semântico, e a interface consulta `Metrica.proibida` antes de chamar aqui. Separar
 * as duas coisas é de propósito: a proibição é declarativa e viaja com a razão junto,
 * então ela pertence ao dado, não a um `if` escondido dentro do somatório.
 */
export function agregar(linhas: Linha[], chave: string, agregacao: string): number {
  const f = REDUTORES[agregacao]
  if (!f) return Number.NaN
  const vs = linhas.map((l) => valor(l, chave)).filter((v) => Number.isFinite(v))
  if (!vs.length) return Number.NaN
  return f(vs)
}

/** Quartis por interpolação linear — a régua do boxplot. */
export function quantil(ordenados: number[], p: number): number {
  if (!ordenados.length) return Number.NaN
  const i = (ordenados.length - 1) * p
  const baixo = Math.floor(i)
  const alto = Math.ceil(i)
  if (baixo === alto) return ordenados[baixo]
  return ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * (i - baixo)
}

/* ------------------------------------------------------------------ cor ordinal
 *
 * A rampa é a mesma do painel narrativo: um matiz só, cinco degraus validados contra
 * as duas superfícies. Dez matizes categóricos não passariam no piso de separação, e
 * aqui a variável é quantitativa de qualquer forma — ordem importa, identidade não. */
export const N_DEGRAUS = 5

export function degrauDe(v: number, min: number, max: number): number {
  if (!Number.isFinite(v) || max <= min) return 0
  const t = (v - min) / (max - min)
  return Math.min(N_DEGRAUS - 1, Math.max(0, Math.floor(t * N_DEGRAUS)))
}
