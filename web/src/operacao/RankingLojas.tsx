/* Ranking das lojas na métrica escolhida. Este visual POSSUI a dimensão loja: o corte
 * de mês/evento entra no cálculo, o de loja só realça. Clicar numa barra filtra a tela
 * inteira; as outras nove continuam visíveis, esmaecidas, porque sem elas a barra
 * escolhida perde a régua. */

import { useMemo, useRef } from 'react'
import { agregar, lojas, metricaPor } from './dados'
import { num } from '../painel/formato'
import { aditivo, alternar, type Estado } from './filtro'
import { encurtar, useTamanho } from './medida'
import type { Recorte } from './selecao'
import Barrado from './Barrado'

const ROTULO = 108
const VALOR = 54

export default function RankingLojas({
  estado, setEstado, recorte,
}: {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  recorte: Recorte
}) {
  const caixa = useRef<HTMLDivElement>(null)
  const { largura, altura } = useTamanho(caixa, 240, 120)
  const metrica = metricaPor(estado.metrica)
  const barrada = metrica.proibida?.operacao === estado.agregacao

  const itens = useMemo(() => {
    const linhas = lojas.map((loja) => ({
      loja,
      v: agregar(recorte.semLoja.filter((l) => l.loja === loja),
                 estado.metrica, estado.agregacao),
    }))
    linhas.sort((a, b) => (Number.isFinite(b.v) ? b.v : -Infinity)
                        - (Number.isFinite(a.v) ? a.v : -Infinity))
    return linhas
  }, [recorte, estado.metrica, estado.agregacao])

  if (barrada) {
    return <div ref={caixa} style={{ height: '100%' }}><Barrado metrica={metrica} /></div>
  }

  const passo = altura / itens.length
  const espessura = Math.max(6, Math.min(14, passo - 5))
  const teto = Math.max(...itens.map((i) => (Number.isFinite(i.v) ? i.v : 0)), 0) || 1
  const trilho = Math.max(20, largura - ROTULO - VALOR)

  return (
    <div ref={caixa} style={{ height: '100%' }}>
      <svg width={largura} height={altura} role="img"
           aria-label={`Ranking de lojas por ${metrica.rotulo}`}>
        {itens.map((i, pos) => {
          const ativo = !recorte.lojasAtivas || recorte.lojasAtivas.has(i.loja)
          const y = passo * pos
          const w = Math.max(1, (i.v / teto) * trilho)
          return (
            <g key={i.loja} className={`op-clicavel${ativo ? '' : ' op-apagado'}`}
               onClick={(e) => setEstado((s) => ({
                 ...s, lojas: alternar(s.lojas, i.loja, aditivo(e)),
               }))}>
              <title>{`${i.loja}: ${num(i.v, metrica.casas)} ${metrica.unidade}`}</title>
              <rect x={0} y={y} width={largura} height={passo} fill="transparent" />
              <text className={`rotulo-tile${ativo && recorte.lojasAtivas ? ' forte' : ''}`}
                    x={0} y={y + passo / 2 + 3.5}>
                {encurtar(i.loja, 18)}
              </text>
              <rect className="barra-op selecionada" x={ROTULO}
                    y={y + (passo - espessura) / 2} width={w} height={espessura} rx={2} />
              <text className="rotulo-tile" x={largura} y={y + passo / 2 + 3.5}
                    textAnchor="end">
                {num(i.v, metrica.casas)}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
