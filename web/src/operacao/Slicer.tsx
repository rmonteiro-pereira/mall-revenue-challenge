/* Barra de fatias fixa. Primeira coisa que o olho encontra, e o que convida ao clique.
 *
 * Cinco fatias: métrica, agregação, loja, mês e evento. As três últimas são listas
 * marcáveis, com rolagem interna quando não cabem — a barra inteira precisa caber na
 * altura da tela sem empurrar a grade para baixo da dobra.
 *
 * A fatia de agregação é a peça de governança: as operações vêm de `AGREGACOES` em
 * `src/agent/tools.py` e a que `_SEM_SOMA` proíbe para a métrica escolhida aparece
 * marcada como proibida, com a razão no `title` e no dicionário. Ela não é escondida:
 * esconder a operação ilegal ensina menos do que mostrá-la barrada. */

import { useEffect, useRef } from 'react'
import { eventos, lojas, meses, mesesDoEvento, metricas, metricaPor, redutoras } from './dados'
import { aditivo, alternar, temFiltro, type Estado } from './filtro'

type Props = {
  estado: Estado
  setEstado: (f: (e: Estado) => Estado) => void
  limpar: () => void
}

function Item({
  ativo, rotulo, num, aoClicar, titulo,
}: {
  ativo: boolean
  rotulo: string
  num?: string
  titulo?: string
  aoClicar: (aditivo: boolean) => void
}) {
  const ref = useRef<HTMLButtonElement>(null)

  /* Quando a seleção vem de FORA da fatia — um clique numa barra, num rótulo da
   * matriz, ou o estado que veio na URL — o item marcado pode estar na parte rolada
   * da lista, e a fatia passa a mentir por omissão: mostra dez lojas, seis visíveis,
   * nenhuma marcada. Rolar só o container da lista conserta isso sem nunca mexer na
   * rolagem da página, que é o que `scrollIntoView` faria. */
  useEffect(() => {
    const el = ref.current
    const lista = el?.parentElement
    if (!ativo || !el || !lista) return
    const topo = el.offsetTop - lista.offsetTop
    const fora = topo < lista.scrollTop
      || topo + el.offsetHeight > lista.scrollTop + lista.clientHeight
    if (fora) lista.scrollTop = topo - (lista.clientHeight - el.offsetHeight) / 2
  }, [ativo])

  return (
    <button
      ref={ref}
      type="button"
      className={`op-fatia-item${ativo ? ' ativo' : ''}`}
      title={titulo ?? rotulo}
      aria-pressed={ativo}
      onClick={(e) => aoClicar(aditivo(e))}
    >
      <span className="op-fatia-caixa" aria-hidden="true" />
      {num && <span className="op-fatia-num">{num}</span>}
      <span className="op-fatia-texto">{rotulo}</span>
    </button>
  )
}

export default function Slicer({ estado, setEstado, limpar }: Props) {
  const metrica = metricaPor(estado.metrica)

  return (
    <aside className="op-slicer" aria-label="Filtros">
      <div className="op-slicer-topo">
        <h2>Filtros</h2>
        <button
          type="button"
          className="op-limpar"
          onClick={limpar}
          disabled={!temFiltro(estado)}
        >
          Limpar filtros
        </button>
      </div>

      <label className="op-fatia">
        <span className="op-fatia-titulo">Métrica</span>
        <select
          value={estado.metrica}
          onChange={(e) => setEstado((a) => ({ ...a, metrica: e.target.value }))}
        >
          {metricas.map((m) => (
            <option key={m.chave} value={m.chave}>{m.rotulo}</option>
          ))}
        </select>
      </label>

      <div className="op-fatia">
        <span className="op-fatia-titulo">
          Agregação
          {metrica.proibida && (
            <span className="op-fatia-conta" title={metrica.proibida.razao}>
              1 proibida
            </span>
          )}
        </span>
        <div className="op-fatia-lista" role="group" aria-label="Agregação">
          {redutoras.map((a) => {
            const barrada = metrica.proibida?.operacao === a.chave
            return (
              <button
                key={a.chave}
                type="button"
                className={`op-fatia-item${estado.agregacao === a.chave ? ' ativo' : ''}`}
                title={barrada ? metrica.proibida!.razao : a.rotulo}
                aria-pressed={estado.agregacao === a.chave}
                onClick={() => setEstado((e) => ({ ...e, agregacao: a.chave }))}
              >
                <span className="op-fatia-caixa" aria-hidden="true" />
                <span className="op-fatia-texto">{a.rotulo}</span>
                {barrada && <span className="op-fatia-num">proibida</span>}
              </button>
            )
          })}
        </div>
      </div>

      <div className="op-fatia">
        <span className="op-fatia-titulo">
          Loja
          <span className="op-fatia-conta">
            {estado.lojas.length || lojas.length}/{lojas.length}
          </span>
        </span>
        <div className="op-fatia-lista" role="group" aria-label="Loja">
          {lojas.map((l) => (
            <Item
              key={l}
              rotulo={l}
              ativo={estado.lojas.includes(l)}
              aoClicar={() => setEstado((e) => ({ ...e, lojas: alternar(e.lojas, l, true) }))}
            />
          ))}
        </div>
      </div>

      <div className="op-fatia">
        <span className="op-fatia-titulo">
          Mês
          <span className="op-fatia-conta">
            {estado.meses.length || meses.length}/{meses.length}
          </span>
        </span>
        <div className="op-fatia-lista" role="group" aria-label="Mês">
          {meses.map((m) => (
            <Item
              key={m.mes_num}
              num={String(m.mes_num).padStart(2, '0')}
              rotulo={m.mes_nome}
              ativo={estado.meses.includes(m.mes_num)}
              aoClicar={() =>
                setEstado((e) => ({ ...e, meses: alternar(e.meses, m.mes_num, true) }))}
            />
          ))}
        </div>
      </div>

      <div className="op-fatia">
        <span className="op-fatia-titulo">
          Evento
          <span className="op-fatia-conta">
            {estado.eventos.length || eventos.length}/{eventos.length}
          </span>
        </span>
        <div className="op-fatia-lista" role="group" aria-label="Evento">
          {eventos.map((v) => (
            <Item
              key={v}
              num={(mesesDoEvento.get(v) ?? []).map((m) => String(m)).join(',')}
              rotulo={v}
              ativo={estado.eventos.includes(v)}
              aoClicar={() =>
                setEstado((e) => {
                  // A nota logo abaixo PROMETE que clicar num evento acende o mês
                  // dele, e por um tempo não acendia — a fatia MÊS continuava em
                  // 12/12. Numa tela cujo argumento é "evento e mês são a mesma
                  // dimensão", a fatia que não reage desmente o texto ao lado dela.
                  const eventos = alternar(e.eventos, v, true)
                  const dele = mesesDoEvento.get(v) ?? []
                  const ligou = eventos.includes(v)
                  const meses = ligou
                    ? [...new Set([...e.meses, ...dele])]
                    : e.meses.filter((m) => !dele.includes(m))
                  return { ...e, eventos, meses }
                })}
            />
          ))}
        </div>
        <p className="op-fatia-nota">
          Evento é função do mês nesta base: {meses.length} eventos para {meses.length} meses,
          um por mês. Clicar num evento acende o mês dele — as duas fatias cortam a mesma
          dimensão, e cruzá-las é interseção.
        </p>
      </div>
    </aside>
  )
}
