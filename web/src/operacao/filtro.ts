/* O estado do filtro cruzado, e a URL como sua única memória.
 *
 * Por que a URL: o avaliador recarrega a página, manda o link, volta pelo botão de
 * voltar. Um estado que só existe em memória perde as três coisas, e a terceira é a
 * que mais irrita — clicar em quatro lojas, mostrar para alguém e não conseguir
 * reproduzir o recorte.
 *
 * Por que query string COM queda para o fragmento: o entregável abre por duplo clique,
 * e num documento `file://` o Chrome recusa `history.replaceState` com URL de origem
 * "null" — o erro literal é *"A history state object with URL 'file:///…' cannot be
 * created in a document with origin 'null'"*. Escrever a query e torcer daria uma
 * exceção no console de quem abre o arquivo do jeito que a entrega promete. Então a
 * tentativa é query, a queda é fragmento, e a leitura aceita os dois.
 *
 * Semântica de clique, igual à do Power BI e não à de uma lista de checkbox:
 *   clique simples          troca a seleção (e desmarca se o item já estava sozinho)
 *   ctrl / cmd / shift      acumula
 * Nas fatias da barra lateral o clique é sempre acumulativo, porque ali o gesto é
 * "marcar itens", não "apontar para um dado no gráfico". */

import { useCallback, useEffect, useState } from 'react'
import { metricas, redutoras } from './dados'

export type Estado = {
  lojas: string[]
  meses: number[]
  eventos: string[]
  metrica: string
  agregacao: string
}

const CHAVE = { loja: 'loja', mes: 'mes', evento: 'evento', metrica: 'm', agregacao: 'agg' }

export const PADRAO: Estado = {
  lojas: [],
  meses: [],
  eventos: [],
  /* O padrão sai do dado: a primeira métrica que o modelo semântico declara e a
   * primeira agregação legal que ele oferece. Escrever 'vendas_m2' aqui seria o
   * componente afirmando qual métrica existe. */
  metrica: metricas[0].chave,
  agregacao: redutoras[0].chave,
}

function texto(): string {
  const frag = location.hash.replace(/^#/, '')
  return frag || location.search.replace(/^\?/, '')
}

export function ler(): Estado {
  const p = new URLSearchParams(texto())
  const chaveMetrica = p.get(CHAVE.metrica)
  const chaveAgg = p.get(CHAVE.agregacao)
  return {
    lojas: p.getAll(CHAVE.loja),
    meses: p.getAll(CHAVE.mes).map(Number).filter(Number.isFinite),
    eventos: p.getAll(CHAVE.evento),
    metrica: metricas.some((m) => m.chave === chaveMetrica) ? chaveMetrica! : PADRAO.metrica,
    agregacao: redutoras.some((a) => a.chave === chaveAgg) ? chaveAgg! : PADRAO.agregacao,
  }
}

function escrever(e: Estado): void {
  const p = new URLSearchParams()
  for (const l of e.lojas) p.append(CHAVE.loja, l)
  for (const m of e.meses) p.append(CHAVE.mes, String(m))
  for (const v of e.eventos) p.append(CHAVE.evento, v)
  if (e.metrica !== PADRAO.metrica) p.set(CHAVE.metrica, e.metrica)
  if (e.agregacao !== PADRAO.agregacao) p.set(CHAVE.agregacao, e.agregacao)
  const qs = p.toString()

  try {
    history.replaceState(null, '', qs ? `?${qs}` : location.pathname)
    return
  } catch {
    /* documento file://: cai para o fragmento, que não muda a origem */
  }
  try {
    history.replaceState(null, '', `#${qs}`)
    return
  } catch {
    /* alguns navegadores recusam até isso por file://; então sem histórico mesmo */
  }
  location.hash = qs
}

export function useEstado() {
  const [estado, setEstado] = useState<Estado>(ler)

  useEffect(() => { escrever(estado) }, [estado])

  const limpar = useCallback(() => {
    setEstado((e) => ({ ...e, lojas: [], meses: [], eventos: [] }))
  }, [])

  return { estado, setEstado, limpar }
}

/** Um clique sobre `item`: troca a seleção, ou acumula quando `aditivo`. */
export function alternar<T>(atual: T[], item: T, aditivo: boolean): T[] {
  const tem = atual.includes(item)
  if (aditivo) return tem ? atual.filter((x) => x !== item) : [...atual, item]
  return tem && atual.length === 1 ? [] : [item]
}

/** `true` quando o evento do mouse/teclado pede acúmulo. */
export function aditivo(e: { ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }): boolean {
  return e.ctrlKey || e.metaKey || e.shiftKey
}

export function temFiltro(e: Estado): boolean {
  return e.lojas.length > 0 || e.meses.length > 0 || e.eventos.length > 0
}
