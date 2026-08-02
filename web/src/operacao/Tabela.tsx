/* As 120 linhas, ordenáveis por qualquer coluna, participando do filtro cruzado.
 *
 * A tabela nunca esconde linha. Ela realça: o que está fora da seleção fica esmaecido
 * e continua rolável. Some o contexto, some a informação — e some também a pista de
 * que existe alguma coisa fora do recorte.
 *
 * Os alvos de clique são três e explícitos: a linha inteira alterna a LOJA, a célula
 * do mês alterna o MÊS, a do evento alterna o EVENTO. */

import { useMemo, useState } from 'react'
import { metricas, tabela, valor } from './dados'
import { num } from '../painel/formato'
import { aditivo, alternar, type Estado } from './filtro'
import { dentro, type Recorte } from './selecao'

type Ordem = { coluna: string; desc: boolean }

const FIXAS = [
  { chave: 'loja', rotulo: 'Loja', numero: false },
  { chave: 'mes_num', rotulo: 'Mês', numero: true },
  { chave: 'evento', rotulo: 'Evento', numero: false },
]

export default function Tabela({
  estado, setEstado, recorte,
}: {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  recorte: Recorte
}) {
  const [ordem, setOrdem] = useState<Ordem>({ coluna: 'loja', desc: false })

  const colunas = useMemo(
    () => [...FIXAS, ...metricas.map((m) => ({
      chave: m.chave, rotulo: m.chave, numero: true, casas: m.casas,
    }))],
    [],
  )

  const linhas = useMemo(() => {
    const copia = [...tabela]
    const c = ordem.coluna
    copia.sort((a, b) => {
      const va = a[c]
      const vb = b[c]
      const cmp = typeof va === 'number' && typeof vb === 'number'
        ? va - vb
        : String(va).localeCompare(String(vb), 'pt-BR')
      return ordem.desc ? -cmp : cmp
    })
    return copia
  }, [ordem])

  function ordenar(chave: string) {
    setOrdem((o) => (o.coluna === chave ? { coluna: chave, desc: !o.desc }
                                        : { coluna: chave, desc: false }))
  }

  return (
    <table className="op-tabela">
      <thead>
        <tr>
          {colunas.map((c) => (
            <th
              key={c.chave}
              className={`${c.numero ? 'numero' : ''}${ordem.coluna === c.chave ? ' ordenando' : ''}`}
              onClick={() => ordenar(c.chave)}
              title={`Ordenar por ${c.rotulo}`}
              scope="col"
              aria-sort={ordem.coluna === c.chave
                ? (ordem.desc ? 'descending' : 'ascending')
                : 'none'}
            >
              {c.rotulo}{ordem.coluna === c.chave ? (ordem.desc ? ' ▾' : ' ▴') : ''}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {linhas.map((l) => {
          const ok = dentro(recorte, l)
          return (
            <tr
              key={`${l.loja}|${l.mes_num}`}
              className={ok ? 'dentro' : 'fora'}
              onClick={(e) => setEstado((s) => ({
                ...s, lojas: alternar(s.lojas, l.loja, aditivo(e)),
              }))}
              title={`Clique: filtrar por ${l.loja}`}
            >
              <td>{l.loja}</td>
              <td className="numero">
                <button
                  type="button"
                  className="cel-botao"
                  title={`Filtrar pelo mês ${l.mes_num} (${l.mes_nome})`}
                  onClick={(e) => {
                    e.stopPropagation()
                    setEstado((s) => ({
                      ...s, meses: alternar(s.meses, l.mes_num, aditivo(e)),
                    }))
                  }}
                >
                  {l.mes_num}
                </button>
              </td>
              <td>
                <button
                  type="button"
                  className="cel-botao"
                  title={`Filtrar pelo evento ${l.evento}`}
                  onClick={(e) => {
                    e.stopPropagation()
                    setEstado((s) => ({
                      ...s, eventos: alternar(s.eventos, l.evento, aditivo(e)),
                    }))
                  }}
                >
                  {l.evento}
                </button>
              </td>
              {metricas.map((m) => (
                <td key={m.chave}
                    className={`numero${m.chave === estado.metrica ? ' ordenando' : ''}`}>
                  {num(valor(l, m.chave), m.casas)}
                </td>
              ))}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
