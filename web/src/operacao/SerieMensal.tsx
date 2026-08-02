/* Série mensal da métrica escolhida. O eixo é o mês, então este visual POSSUI a
 * dimensão mês: ele não se filtra por ela, realça. A linha pontilhada é o shopping
 * inteiro e só aparece quando há loja selecionada — sem ela o usuário vê a linha da
 * seleção subir e não sabe se subiu em relação a quê. */

import { useMemo, useRef } from 'react'
import { agregar, meses, metricaPor } from './dados'
import { casasDoPasso, extensao, folga, linear, marcadores, num } from '../painel/formato'
import { aditivo, alternar, type Estado } from './filtro'
import { useTamanho } from './medida'
import type { Recorte } from './selecao'
import Barrado from './Barrado'

const M = { cima: 10, direita: 10, baixo: 20, esquerda: 46 }

export default function SerieMensal({
  estado, setEstado, recorte,
}: {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  recorte: Recorte
}) {
  const caixa = useRef<HTMLDivElement>(null)
  const { largura, altura } = useTamanho(caixa, 260, 120)
  const metrica = metricaPor(estado.metrica)
  const barrada = metrica.proibida?.operacao === estado.agregacao

  const series = useMemo(() => {
    const dela = meses.map((m) => ({
      mes: m.mes_num,
      v: agregar(recorte.semMes.filter((l) => l.mes_num === m.mes_num),
                 estado.metrica, estado.agregacao),
    }))
    const contexto = meses.map((m) => ({
      mes: m.mes_num,
      v: agregar(recorte.todas.filter((l) => l.mes_num === m.mes_num),
                 estado.metrica, estado.agregacao),
    }))
    return { dela, contexto }
  }, [recorte, estado.metrica, estado.agregacao])

  if (barrada) {
    return <div ref={caixa} style={{ height: '100%' }}><Barrado metrica={metrica} /></div>
  }

  const l = largura - M.esquerda - M.direita
  const a = altura - M.cima - M.baixo
  const passo = l / meses.length
  const cx = (i: number) => M.esquerda + passo * i + passo / 2

  const vals = [...series.dela, ...series.contexto].map((p) => p.v).filter(Number.isFinite)
  const dom = folga(extensao(vals.length ? vals : [0, 1]), 0.1)
  const y = linear(dom[0], dom[1], M.cima + a, M.cima)
  const ticks = marcadores(dom[0], dom[1], 4)
  const casas = casasDoPasso(ticks)

  const caminho = (pts: { mes: number; v: number }[]) =>
    pts
      .map((p, i) => `${i ? 'L' : 'M'} ${cx(i).toFixed(1)} ${y(p.v).toFixed(1)}`)
      .join(' ')

  const temContexto = recorte.lojasAtivas !== null

  return (
    <div ref={caixa} style={{ height: '100%' }}>
      <svg width={largura} height={altura} role="img"
           aria-label={`Série mensal de ${metrica.rotulo}`}>
        {/* faixas dos meses selecionados: o realce vem do fundo, não da cor da marca */}
        {meses.map((m, i) =>
          recorte.mesesAtivos?.has(m.mes_num) ? (
            <rect key={m.mes_num} x={M.esquerda + passo * i} y={M.cima}
                  width={passo} height={a} fill="var(--acento-fraco)" />
          ) : null)}

        {ticks.map((t) => (
          <g key={t}>
            <line className="grade" x1={M.esquerda} x2={largura - M.direita}
                  y1={y(t)} y2={y(t)} />
            <text className="rotulo-tile" x={M.esquerda - 6} y={y(t) + 3.5}
                  textAnchor="end">{num(t, casas)}</text>
          </g>
        ))}

        {temContexto && (
          <path className="linha-op-contexto" d={caminho(series.contexto)} />
        )}
        <path className="linha-op" d={caminho(series.dela)} />

        {series.dela.map((p, i) => {
          const ativo = !recorte.mesesAtivos || recorte.mesesAtivos.has(p.mes)
          return (
            <g key={p.mes} className={`op-clicavel${ativo ? '' : ' op-apagado'}`}
               onClick={(e) => setEstado((s) => ({
                 ...s, meses: alternar(s.meses, p.mes, aditivo(e)),
               }))}>
              <title>{`Mês ${p.mes} — ${meses[i].evento}: ${num(p.v, metrica.casas)} ${metrica.unidade}`}</title>
              <rect x={M.esquerda + passo * i} y={M.cima} width={passo} height={a}
                    fill="transparent" />
              <circle className="ponto-op" cx={cx(i)} cy={y(p.v)} r={3.4} />
            </g>
          )
        })}

        {meses.map((m, i) => (
          <text key={m.mes_num}
                className={`rotulo-tile${recorte.mesesAtivos?.has(m.mes_num) ? ' forte' : ''}`}
                x={cx(i)} y={altura - 6} textAnchor="middle">
            {m.mes_num}
          </text>
        ))}
      </svg>
    </div>
  )
}
