/* Matriz loja × mês: as 120 observações, uma célula cada, sem agregação nenhuma.
 *
 * É o único visual da tela onde o grão da base aparece inteiro — e é por isso que ele
 * existe. A cor é a rampa ordinal de um matiz só (cinco degraus): a variável é
 * quantitativa, então ordem importa e identidade não, e dez matizes categóricos não
 * passariam no piso de separação para daltonismo.
 *
 * Este visual possui as DUAS dimensões, então ele nunca filtra a si mesmo: as 120
 * células continuam desenhadas e as fora da seleção esmaecem. Clicar numa célula
 * seleciona a loja E o mês dela; clicar num cabeçalho seleciona a linha ou a coluna. */

import { useMemo, useRef } from 'react'
import { degrauDe, lojas, meses, metricaPor, valor } from './dados'
import { num } from '../painel/formato'
import { aditivo, alternar, type Estado } from './filtro'
import { encurtar, useTamanho } from './medida'
import type { Recorte } from './selecao'

const ROTULO = 108
const CABECA = 14

export default function Matriz({
  estado, setEstado, recorte,
}: {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  recorte: Recorte
}) {
  const caixa = useRef<HTMLDivElement>(null)
  const { largura, altura } = useTamanho(caixa, 300, 120)
  const metrica = metricaPor(estado.metrica)

  const { celulas, min, max } = useMemo(() => {
    const mapa = new Map<string, number>()
    let mn = Infinity
    let mx = -Infinity
    for (const l of recorte.todas) {
      const v = valor(l, estado.metrica)
      mapa.set(`${l.loja}|${l.mes_num}`, v)
      if (Number.isFinite(v)) {
        if (v < mn) mn = v
        if (v > mx) mx = v
      }
    }
    return { celulas: mapa, min: mn, max: mx }
  }, [recorte.todas, estado.metrica])

  const alturaLinha = (altura - CABECA) / lojas.length
  const largCol = (largura - ROTULO) / meses.length

  return (
    <div ref={caixa} style={{ height: '100%' }}>
      <svg width={largura} height={altura} role="img"
           aria-label={`Matriz loja por mês de ${metrica.rotulo}`}>
        {meses.map((m, j) => {
          const ativo = !recorte.mesesAtivos || recorte.mesesAtivos.has(m.mes_num)
          return (
            <text key={m.mes_num}
                  className={`rotulo-tile op-clicavel${ativo && recorte.mesesAtivos ? ' forte' : ''}${ativo ? '' : ' op-apagado'}`}
                  x={ROTULO + largCol * j + largCol / 2} y={10} textAnchor="middle"
                  onClick={(e) => setEstado((s) => ({
                    ...s, meses: alternar(s.meses, m.mes_num, aditivo(e)),
                  }))}>
              <title>{`Mês ${m.mes_num} — ${m.evento}`}</title>
              {m.mes_num}
            </text>
          )
        })}

        {lojas.map((loja, i) => {
          const lojaAtiva = !recorte.lojasAtivas || recorte.lojasAtivas.has(loja)
          const y = CABECA + alturaLinha * i
          return (
            <g key={loja}>
              <text
                className={`rotulo-tile op-clicavel${lojaAtiva && recorte.lojasAtivas ? ' forte' : ''}${lojaAtiva ? '' : ' op-apagado'}`}
                x={0} y={y + alturaLinha / 2 + 3.5}
                onClick={(e) => setEstado((s) => ({
                  ...s, lojas: alternar(s.lojas, loja, aditivo(e)),
                }))}>
                {encurtar(loja, 18)}
              </text>
              {meses.map((m, j) => {
                const v = celulas.get(`${loja}|${m.mes_num}`) ?? Number.NaN
                const dentro = lojaAtiva
                  && (!recorte.mesesAtivos || recorte.mesesAtivos.has(m.mes_num))
                return (
                  <g key={m.mes_num}
                     className={`op-clicavel${dentro ? '' : ' op-apagado'}`}
                     onClick={(e) => setEstado((s) => {
                       const acumula = aditivo(e)
                       return {
                         ...s,
                         lojas: alternar(s.lojas, loja, acumula),
                         meses: alternar(s.meses, m.mes_num, acumula),
                       }
                     })}>
                    <title>
                      {`${loja} · mês ${m.mes_num}: ${num(v, metrica.casas)} ${metrica.unidade}`}
                    </title>
                    <rect
                      className={`celula-op degrau-${degrauDe(v, min, max)}`}
                      fill="var(--cor)"
                      x={ROTULO + largCol * j} y={y}
                      width={Math.max(1, largCol - 1)}
                      height={Math.max(1, alturaLinha - 1)} />
                  </g>
                )
              })}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
