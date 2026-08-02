/* O que um visual mostra quando a agregação pedida é ilegal para a métrica.
 *
 * Não é um estado de erro: é a ontologia respondendo. A razão é o texto de `_SEM_SOMA`
 * em `src/agent/tools.py` — o mesmo que o agente devolve a quem pede a soma. O gráfico
 * some porque desenhar a soma de uma razão seria desenhar uma quantidade que não
 * existe; o motivo fica no lugar dele. */

import type { Metrica } from './tipos'

export default function Barrado({ metrica }: { metrica: Metrica }) {
  if (!metrica.proibida) return null
  return (
    <p className="dic-proibida">
      <strong>{metrica.proibida.operacao} sobre {metrica.chave} é proibida.</strong>{' '}
      {metrica.proibida.razao}
    </p>
  )
}
