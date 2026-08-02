/* Distribuição da métrica dentro de cada loja: caixa de quartis com bigodes, uma por
 * loja, na mesma régua horizontal.
 *
 * A média do ranking ao lado responde "quem está na frente"; esta responde "quanto a
 * loja varia ao longo do ano", que é a pergunta que a média apaga — e é a diferença
 * entre variação ENTRE lojas e variação DENTRO da loja, que é o eixo de toda a
 * análise deste projeto.
 *
 * Possui a dimensão loja: o corte de mês entra no cálculo, o de loja só realça. */

import { useMemo, useRef } from 'react'
import { lojas, metricaPor, quantil, valor } from './dados'
import { extensao, folga, linear, num } from '../painel/formato'
import { aditivo, alternar, type Estado } from './filtro'
import { encurtar, useTamanho } from './medida'
import type { Recorte } from './selecao'

const ROTULO = 108
const DIREITA = 8

export default function Distribuicao({
  estado, setEstado, recorte,
}: {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  recorte: Recorte
}) {
  const caixa = useRef<HTMLDivElement>(null)
  const { largura, altura } = useTamanho(caixa, 240, 120)
  const metrica = metricaPor(estado.metrica)

  const caixas = useMemo(() => lojas.map((loja) => {
    const vs = recorte.semLoja
      .filter((l) => l.loja === loja)
      .map((l) => valor(l, estado.metrica))
      .filter(Number.isFinite)
      .sort((a, b) => a - b)
    return {
      loja,
      n: vs.length,
      min: vs[0] ?? Number.NaN,
      q1: quantil(vs, 0.25),
      mediana: quantil(vs, 0.5),
      q3: quantil(vs, 0.75),
      max: vs[vs.length - 1] ?? Number.NaN,
    }
  }), [recorte.semLoja, estado.metrica])

  const passo = altura / caixas.length
  const espessura = Math.max(5, Math.min(13, passo - 6))
  const todos = caixas.flatMap((c) => [c.min, c.max]).filter(Number.isFinite)
  const dom = folga(extensao(todos.length ? todos : [0, 1]), 0.04)
  const x = linear(dom[0], dom[1], ROTULO, largura - DIREITA)

  return (
    <div ref={caixa} style={{ height: '100%' }}>
      <svg width={largura} height={altura} role="img"
           aria-label={`Distribuição de ${metrica.rotulo} dentro de cada loja`}>
        {caixas.map((c, i) => {
          const ativo = !recorte.lojasAtivas || recorte.lojasAtivas.has(c.loja)
          const y = passo * i
          const meio = y + passo / 2
          if (!c.n) return null
          return (
            <g key={c.loja} className={`op-clicavel${ativo ? '' : ' op-apagado'}`}
               onClick={(e) => setEstado((s) => ({
                 ...s, lojas: alternar(s.lojas, c.loja, aditivo(e)),
               }))}>
              <title>
                {`${c.loja} (${c.n} meses) — mín ${num(c.min, metrica.casas)}`
                  + ` · Q1 ${num(c.q1, metrica.casas)}`
                  + ` · mediana ${num(c.mediana, metrica.casas)}`
                  + ` · Q3 ${num(c.q3, metrica.casas)}`
                  + ` · máx ${num(c.max, metrica.casas)}`}
              </title>
              <rect x={0} y={y} width={largura} height={passo} fill="transparent" />
              <text className={`rotulo-tile${ativo && recorte.lojasAtivas ? ' forte' : ''}`}
                    x={0} y={meio + 3.5}>
                {encurtar(c.loja, 18)}
              </text>
              <line className="bigode-op" x1={x(c.min)} x2={x(c.max)} y1={meio} y2={meio} />
              <line className="bigode-op" x1={x(c.min)} x2={x(c.min)}
                    y1={meio - espessura / 3} y2={meio + espessura / 3} />
              <line className="bigode-op" x1={x(c.max)} x2={x(c.max)}
                    y1={meio - espessura / 3} y2={meio + espessura / 3} />
              <rect className="caixa-op degrau-2" fill="var(--cor)"
                    x={x(c.q1)} y={meio - espessura / 2}
                    width={Math.max(1, x(c.q3) - x(c.q1))} height={espessura} rx={2} />
              <line className="mediana-op" x1={x(c.mediana)} x2={x(c.mediana)}
                    y1={meio - espessura / 2} y2={meio + espessura / 2} />
            </g>
          )
        })}
      </svg>
    </div>
  )
}
