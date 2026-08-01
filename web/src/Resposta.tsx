// A resposta com hierarquia — a contraparte de tela do `apresentacao.py`.
//
// A referência é o `dashboard/index.html`, que já tinha resolvido isto: o número
// grande primeiro, e a premissa que o qualifica numa caixa `.nota` que se lê depois.
// O agente fazia o inverso — abria com aviso e enterrava o número no meio de quatro
// parágrafos de ressalva. Aqui a ordem é manchete, uma linha de destaque, e o resto
// recolhido atrás de um marcador que diz quantos itens tem.
//
// Recolhido não é escondido: os blocos são <details>, ficam a um clique, e o resumo
// anuncia a contagem. Nenhuma ressalva sai da tela — muda o peso, não o conteúdo.

import type { Turno } from './api'
import { Inline, Markdown } from './Markdown'

export function Resposta({ turno }: { turno: Turno }) {
  const a = turno.apresentacao

  // Caminho online: o texto é prosa do LLM e não vem separado. Renderiza inteiro —
  // a hierarquia, ali, é pedida pelo prompt de sistema, não imposta pela tela.
  if (!a) return <Markdown texto={turno.resposta} />

  return (
    <>
      <div className="manchete">
        <Markdown texto={a.manchete} />
      </div>

      {a.destaque && (
        <p className="destaque">
          <span className="destaque-marca">Antes de usar</span>
          <Inline texto={a.destaque} />
        </p>
      )}

      {a.blocos
        .filter((b) => b.itens.length > 0)
        .map((b) => (
          <details className="subordinado" key={b.rubrica}>
            <summary>
              {b.rubrica} <span className="contagem">{b.itens.length}</span>
            </summary>
            <ul>
              {b.itens.map((item, i) => (
                <li key={i}>
                  <Inline texto={item} />
                </li>
              ))}
            </ul>
          </details>
        ))}
    </>
  )
}
