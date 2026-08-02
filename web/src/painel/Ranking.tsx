/* Ranking operável: escolha a métrica, escolha o mês.
 *
 * Barras horizontais e ordenadas porque a pergunta é "quem está na frente" — para
 * comparar magnitude entre categorias nomeadas, o comprimento a partir de uma base
 * comum é a codificação que se lê sem esforço. Uma cor por loja aqui não somaria
 * nada: o nome já está coladinho na barra. */

import { useMemo, useState } from 'react'
import { eventoDoMes, lojas, meses, metricas, tabela, valor } from './dados'
import { comSinal, num } from './formato'

const TODOS = 'todos'

export default function Ranking() {
  const [chave, setChave] = useState(metricas[0].chave)
  const [mes, setMes] = useState<string>(TODOS)

  const metrica = metricas.find((m) => m.chave === chave) ?? metricas[0]

  const linhas = useMemo(() => {
    const filtradas = mes === TODOS
      ? tabela
      : tabela.filter((r) => r.mes_num === Number(mes))
    const soma = new Map<string, number>()
    const n = new Map<string, number>()
    for (const r of filtradas) {
      soma.set(r.loja, (soma.get(r.loja) ?? 0) + valor(r, chave))
      n.set(r.loja, (n.get(r.loja) ?? 0) + 1)
    }
    const itens = lojas.map((loja) => ({
      loja,
      valor: (soma.get(loja) ?? 0) / (n.get(loja) || 1),
      meses: n.get(loja) ?? 0,
    }))
    itens.sort((a, b) => b.valor - a.valor)
    const media = itens.reduce((s, i) => s + i.valor, 0) / (itens.length || 1)
    const teto = Math.max(...itens.map((i) => i.valor))
    return { itens, media, teto }
  }, [chave, mes])

  return (
    <>
      <div className="controles">
        <label className="campo">
          <span>Métrica</span>
          <select value={chave} onChange={(e) => setChave(e.target.value)}>
            {metricas.map((m) => (
              <option key={m.chave} value={m.chave}>{m.rotulo}</option>
            ))}
          </select>
        </label>
        <label className="campo">
          <span>Mês</span>
          <select value={mes} onChange={(e) => setMes(e.target.value)}>
            <option value={TODOS}>Ano inteiro (média dos {meses.length})</option>
            {meses.map((m) => (
              <option key={m} value={m}>Mês {m} — {eventoDoMes.get(m)}</option>
            ))}
          </select>
        </label>
        <p className="controles-nota">
          Média do shopping: <strong>{num(linhas.media, metrica.casas)}</strong> {metrica.unidade}
        </p>
      </div>

      <ol className="ranking">
        {linhas.itens.map((i, pos) => {
          const desvio = (i.valor / linhas.media - 1) * 100
          return (
            <li key={i.loja}>
              <span className="ranking-pos">{pos + 1}</span>
              <span className="ranking-loja">{i.loja}</span>
              <span className="barra-trilho">
                <span
                  className="barra degrau-3"
                  style={{ width: `${(i.valor / linhas.teto) * 100}%` }}
                />
                <span
                  className="marca-media"
                  style={{ left: `${(linhas.media / linhas.teto) * 100}%` }}
                  aria-hidden="true"
                />
              </span>
              <span className="ranking-valor">{num(i.valor, metrica.casas)}</span>
              <span className={`ranking-desvio ${desvio >= 0 ? 'positivo' : 'negativo'}`}>
                {comSinal(desvio, 1)}%
              </span>
            </li>
          )
        })}
      </ol>
      <p className="medida-nota">
        Valores em {metrica.unidade}. O traço vertical em cada barra marca a média do
        shopping no recorte selecionado; a última coluna é o desvio da loja em relação
        a ela.
      </p>
    </>
  )
}
