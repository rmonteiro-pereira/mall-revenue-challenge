/* Formatação. As únicas constantes numéricas do painel vivem aqui e são de
 * APRESENTAÇÃO — quantas casas mostrar, quantos marcadores cabem num eixo. Nenhuma
 * delas afirma nada sobre o shopping. Quando o dado traz a precisão (`Metrica.casas`),
 * é a do dado que vale. */

const LOCAL = 'pt-BR'

const cache = new Map<string, Intl.NumberFormat>()

function fmt(casas: number): Intl.NumberFormat {
  const chave = String(casas)
  let f = cache.get(chave)
  if (!f) {
    f = new Intl.NumberFormat(LOCAL, {
      minimumFractionDigits: casas,
      maximumFractionDigits: casas,
    })
    cache.set(chave, f)
  }
  return f
}

export function num(v: number | null | undefined, casas = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return fmt(casas).format(v)
}

export function comSinal(v: number | null | undefined, casas = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return (v > 0 ? '+' : v < 0 ? '−' : '') + fmt(casas).format(Math.abs(v))
}

/** Fração (0–1) para percentual. */
export function pct(v: number | null | undefined, casas = 1): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return `${fmt(casas).format(v * 100)}%`
}

/** Valor que JÁ está em pontos percentuais no arquivo. */
export function pontosPct(v: number | null | undefined, casas = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return `${fmt(casas).format(v)}%`
}

export function pp(v: number | null | undefined, casas = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return `${fmt(casas).format(v)} p.p.`
}

/** Chave de JSON vira rótulo legível quando não há rótulo no dado. */
export function humanizar(chave: string): string {
  const s = chave.replace(/_/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/* ------------------------------------------------------------------- escalas SVG */

export type Escala = (v: number) => number

export function linear(d0: number, d1: number, r0: number, r1: number): Escala {
  const dd = d1 - d0
  if (dd === 0) return () => (r0 + r1) / 2
  return (v) => r0 + ((v - d0) / dd) * (r1 - r0)
}

export function extensao(vs: number[]): [number, number] {
  let min = Infinity
  let max = -Infinity
  for (const v of vs) {
    if (!Number.isFinite(v)) continue
    if (v < min) min = v
    if (v > max) max = v
  }
  if (min > max) return [0, 1]
  return [min, max]
}

/** Amplia um domínio pela fração dada, para a marca não encostar na borda. */
export function folga([min, max]: [number, number], fracao = 0.06): [number, number] {
  const d = max - min || Math.abs(max) || 1
  return [min - d * fracao, max + d * fracao]
}

/** Marcadores de eixo em passos "redondos" (1, 2, 5 × potência de dez). */
export function marcadores(min: number, max: number, alvo = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max) || min === max) return [min]
  const cru = (max - min) / alvo
  const exp = Math.floor(Math.log10(cru))
  const f = cru / 10 ** exp
  const m = f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10
  const passo = m * 10 ** exp
  const saida: number[] = []
  for (let v = Math.ceil(min / passo) * passo; v <= max + passo * 1e-9; v += passo) {
    saida.push(Math.abs(v) < passo * 1e-9 ? 0 : v)
  }
  return saida
}

/** Casas decimais suficientes para dois marcadores vizinhos não virarem o mesmo texto. */
export function casasDoPasso(vs: number[]): number {
  if (vs.length < 2) return 2
  const passo = Math.abs(vs[1] - vs[0])
  if (passo === 0) return 2
  return Math.max(0, Math.min(4, Math.ceil(-Math.log10(passo))))
}
