/* Peças comuns aos gráficos. Todos são SVG escrito à mão: nenhuma biblioteca de
 * carta entra aqui, nem por CDN nem por npm. A entrega roda com CSP que bloqueia
 * host externo, e um gráfico que só desenha quando a rede coopera não serve. */

import {
  useCallback, useEffect, useRef, useState,
  type ReactNode, type RefObject,
} from 'react'

/* Largura real do container, medida.
 *
 * A alternativa seria um `viewBox` fixo com `width: 100%` — só que aí o SVG inteiro
 * escala, e um rótulo de 11px vira 5px no celular. Medindo, o desenho reflui de
 * verdade: as marcas se aproximam e o texto continua do tamanho que foi escolhido.
 * Abaixo do mínimo o container rola, e é o CONTAINER que rola — nunca o body. */
export function useLargura(ref: RefObject<HTMLElement>, minimo: number): number {
  const [largura, setLargura] = useState(minimo)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver((entradas) => {
      for (const e of entradas) {
        setLargura(Math.max(minimo, Math.round(e.contentRect.width)))
      }
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [ref, minimo])
  return largura
}

export type Dica = { x: number; y: number; conteudo: ReactNode }

export function useDica() {
  const [dica, setDica] = useState<Dica | null>(null)
  const esconder = useCallback(() => setDica(null), [])
  return { dica, mostrar: setDica, esconder }
}

/* Caixa da dica, medida e reposicionada para caber DENTRO do container.
 *
 * O container do gráfico rola na horizontal, e um container que rola recorta nos
 * dois eixos — não dá para vazar por cima. Então a dica é medida e, quando não cabe
 * acima da marca, ela vai para baixo dela. Sem isso a dica dos pontos do topo
 * simplesmente sumia, que é a pior falha possível numa dica: parecer que não existe. */
export function CaixaDica({ dica, largura }: { dica: Dica | null; largura: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null)
  useEffect(() => {
    const el = ref.current
    if (!el || !dica) { setPos(null); return }
    const l = el.offsetWidth
    const a = el.offsetHeight
    const alturaCaixa = el.parentElement?.clientHeight ?? Number.POSITIVE_INFINITY
    const x = Math.max(0, Math.min(dica.x - l / 2, largura - l))
    const acima = dica.y - a - 12
    const y = acima >= 0
      ? acima
      : Math.max(0, Math.min(dica.y + 16, alturaCaixa - a))
    setPos({ x, y })
  }, [dica, largura])
  if (!dica) return null
  return (
    <div
      ref={ref}
      className="dica"
      style={{
        left: pos ? pos.x : dica.x,
        top: pos ? pos.y : dica.y,
        visibility: pos ? 'visible' : 'hidden',
      }}
      role="status"
    >
      {dica.conteudo}
    </div>
  )
}

/** Marca da dispersão. Duas formas porque a cor sozinha não distingue dez lojas. */
export function Marca({
  forma, cx, cy, r, className,
}: {
  forma: 'circulo' | 'losango'
  cx: number
  cy: number
  r: number
  className?: string
}) {
  if (forma === 'circulo') {
    return <circle className={className} cx={cx} cy={cy} r={r} />
  }
  const d = r * 1.18
  return (
    <path
      className={className}
      d={`M ${cx} ${cy - d} L ${cx + d} ${cy} L ${cx} ${cy + d} L ${cx - d} ${cy} Z`}
    />
  )
}

/** Legenda: presente sempre que há mais de uma série. Identidade nunca fica só na cor. */
export function Legenda({ itens }: { itens: { chave: string; rotulo: string; marca: ReactNode }[] }) {
  return (
    <ul className="legenda-grafico">
      {itens.map((i) => (
        <li key={i.chave}>
          <span className="legenda-marca">{i.marca}</span>
          {i.rotulo}
        </li>
      ))}
    </ul>
  )
}

/** Amostra de cor/forma da legenda, no mesmo desenho da marca do gráfico. */
export function Amostra({
  forma, degrau, tipo = 'marca',
}: {
  forma?: 'circulo' | 'losango'
  degrau?: number
  tipo?: 'marca' | 'barra' | 'linha'
  }) {
  const cls = degrau == null ? '' : ` degrau-${degrau}`
  if (tipo === 'linha') {
    return (
      <svg width="18" height="12" aria-hidden="true">
        <line className={`amostra-linha${cls}`} x1="1" y1="6" x2="17" y2="6" />
      </svg>
    )
  }
  if (tipo === 'barra') {
    return (
      <svg width="12" height="12" aria-hidden="true">
        <rect className={`amostra-barra${cls}`} x="1" y="1" width="10" height="10" rx="2" />
      </svg>
    )
  }
  return (
    <svg width="14" height="14" aria-hidden="true">
      <g className={cls.trim()}>
        <Marca className="marca amostra-marca" forma={forma ?? 'circulo'} cx={7} cy={7} r={4} />
      </g>
    </svg>
  )
}
