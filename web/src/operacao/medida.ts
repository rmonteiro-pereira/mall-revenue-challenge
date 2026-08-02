/* Medir o tile em vez de escalar o SVG.
 *
 * O painel narrativo mede só a largura, porque lá cada gráfico define a própria
 * altura e a página cresce. Aqui a altura é fixa por linha da grade — é o que impede
 * o grid de ficar serrilhado — então o desenho precisa das DUAS dimensões, e precisa
 * delas medidas: um `viewBox` com `width:100%` escalaria o rótulo de 10px junto com a
 * caixa, e num tile de 250px o texto viraria borrão. */

import { useEffect, useState, type RefObject } from 'react'

export type Tamanho = { largura: number; altura: number }

export function useTamanho(
  ref: RefObject<HTMLElement>,
  minLargura: number,
  minAltura: number,
): Tamanho {
  const [tam, setTam] = useState<Tamanho>({ largura: minLargura, altura: minAltura })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver((entradas) => {
      for (const e of entradas) {
        setTam({
          largura: Math.max(minLargura, Math.round(e.contentRect.width)),
          altura: Math.max(minAltura, Math.round(e.contentRect.height)),
        })
      }
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [ref, minLargura, minAltura])
  return tam
}

/** Encurta um rótulo longo sem cortar palavra no meio quando dá para evitar. */
export function encurtar(texto: string, limite: number): string {
  if (texto.length <= limite) return texto
  const corte = texto.slice(0, limite - 1)
  const espaco = corte.lastIndexOf(' ')
  return `${espaco > limite * 0.5 ? corte.slice(0, espaco) : corte}…`
}
