/* Ponto único de entrada do dado, e o único lugar do painel que conhece o arquivo.
 *
 * Tudo que os componentes exibem sai daqui ou é derivado daqui. Nenhum número é
 * digitado em componente: a tese do projeto é *afirmação = medição*, e um literal
 * numérico num .tsx seria uma afirmação sem medição — o mesmo defeito que o
 * guardrail existe para pegar no agente, em outra camada.
 *
 * Derivar é permitido, digitar não. A transformação `within` (série menos a média
 * da própria loja) e as retas de mínimos quadrados são CALCULADAS aqui a partir da
 * tabela — que é exatamente por que o gerador manda as 120 linhas cruas em vez de
 * só os agregados. */

import bruto from './dados.json'
import type { Dados, LinhaFato } from './tipos'

/* O `as unknown as` é deliberado: ver o cabeçalho de `tipos.ts`. O tipo inferido do
 * JSON descreve uma rodada; o declarado descreve o contrato do gerador. */
export const dados = bruto as unknown as Dados

export const { fonte, metricas, lojas, tabela, pca, elasticidade, sazonal,
                validacao, aluguel } = dados

/* Meses e eventos vêm do dado, nunca de um vetor de nomes escrito aqui. Um mapa
 * `mes_num -> "Jan"` seria conhecimento de calendário que o JSON não afirma: nada
 * no arquivo diz que o mês 1 é janeiro. O eixo usa o número que veio. */
export const meses: number[] =
  [...new Set(tabela.map((r) => r.mes_num))].sort((a, b) => a - b)

export const eventoDoMes = new Map<number, string>(
  dados.serie_mensal.map((s) => [s.mes_num, s.evento]),
)

export function valor(linha: LinhaFato, chave: string): number {
  const v = linha[chave]
  return typeof v === 'number' ? v : Number.NaN
}

export function metricaPor(chave: string) {
  return metricas.find((m) => m.chave === chave) ?? metricas[0]
}

/* ------------------------------------------------------------------ cor por loja
 *
 * Dez lojas não cabem em dez matizes: nenhuma ordenação de dez cores categóricas
 * passa no piso de separação para daltonismo quando todos os pares aparecem juntos
 * na tela, que é o caso de uma dispersão. Em vez de gerar matizes e torcer, a cor
 * aqui é uma RAMPA ORDINAL de um matiz só (cinco degraus validados) ordenada pelo
 * efeito fixo da loja, e a forma da marca (círculo/losango) desempata as duas lojas
 * que dividem um degrau.
 *
 * O ganho é analítico, não cosmético: no modo agrupado a nuvem fica com gradiente de
 * cor ao longo da tendência — porque a cor É o nível da loja — e no modo within o
 * gradiente some, que é a componente entre lojas tendo sido removida na frente de
 * quem olha. */
export const N_DEGRAUS = 5

export const ordemPorNivel: string[] = [...lojas].sort(
  (a, b) => (sazonal.efeitos_loja[a] ?? 0) - (sazonal.efeitos_loja[b] ?? 0),
)

const nivelDaLoja = new Map<string, number>(ordemPorNivel.map((l, i) => [l, i]))

export function degrauDaLoja(loja: string): number {
  const i = nivelDaLoja.get(loja) ?? 0
  return Math.min(N_DEGRAUS - 1, Math.floor((i * N_DEGRAUS) / ordemPorNivel.length))
}

export function formaDaLoja(loja: string): 'circulo' | 'losango' {
  return (nivelDaLoja.get(loja) ?? 0) % 2 === 0 ? 'circulo' : 'losango'
}

/* ------------------------------------------------------------- within, no cliente */

export type Ponto = {
  loja: string
  mes_num: number
  x: number
  y: number
  /* Os valores em nível ficam junto do ponto transformado: no modo within a dica
   * mostra o desvio E o valor original, senão o usuário vê "-1.2" sem saber de quê. */
  xBruto: number
  yBruto: number
}

function mediasPorLoja(chave: string): Map<string, number> {
  const soma = new Map<string, number>()
  const n = new Map<string, number>()
  for (const r of tabela) {
    soma.set(r.loja, (soma.get(r.loja) ?? 0) + valor(r, chave))
    n.set(r.loja, (n.get(r.loja) ?? 0) + 1)
  }
  const m = new Map<string, number>()
  for (const [loja, s] of soma) m.set(loja, s / (n.get(loja) ?? 1))
  return m
}

export function pontos(cx: string, cy: string, within: boolean): Ponto[] {
  const mx = within ? mediasPorLoja(cx) : null
  const my = within ? mediasPorLoja(cy) : null
  return tabela.map((r) => {
    const xb = valor(r, cx)
    const yb = valor(r, cy)
    return {
      loja: r.loja,
      mes_num: r.mes_num,
      xBruto: xb,
      yBruto: yb,
      x: mx ? xb - (mx.get(r.loja) ?? 0) : xb,
      y: my ? yb - (my.get(r.loja) ?? 0) : yb,
    }
  })
}

/* Mínimos quadrados em NÍVEL, recalculado no navegador. Não é a elasticidade
 * publicada — aquela é em log e sai do cartão de elasticidade. A reta aqui existe
 * para tornar visível a diferença de inclinação entre o agrupado e o within, e a
 * interface diz isso em voz alta embaixo do gráfico. */
export function reta(ps: { x: number; y: number }[]): { a: number; b: number } | null {
  const n = ps.length
  if (n < 2) return null
  let sx = 0, sy = 0, sxx = 0, sxy = 0
  for (const p of ps) { sx += p.x; sy += p.y; sxx += p.x * p.x; sxy += p.x * p.y }
  const den = n * sxx - sx * sx
  if (den === 0) return null
  const b = (n * sxy - sx * sy) / den
  return { a: (sy - b * sx) / n, b }
}

/* Base do gráfico sazonal: média geométrica dos próprios multiplicadores.
 *
 * Um gráfico divergente precisa de um meio, e o meio óbvio seria o literal 1 — que
 * é justamente o que a regra proíbe. A média geométrica dos multiplicadores do
 * arquivo cai onde o 1 cairia, e chega lá por medição. */
export function baseGeometrica(vs: number[]): number {
  const positivos = vs.filter((v) => v > 0)
  if (!positivos.length) return Number.NaN
  return Math.exp(positivos.reduce((s, v) => s + Math.log(v), 0) / positivos.length)
}
