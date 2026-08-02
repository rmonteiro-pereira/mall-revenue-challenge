/* Qualidade de dado com o RESULTADO real de cada checagem.
 *
 * Um selo verde constante é o pior artefato de qualidade possível: ele dá exatamente a
 * garantia que não tem. Cada linha aqui foi recalculada sobre `fato_loja_mes.csv` no
 * momento de gerar o JSON, com os mesmos nomes de `validate_fato` (src/pipeline/__main__.py) para o
 * revisor conseguir procurá-los no código, e o detalhe ao lado é o valor obtido — não
 * o esperado. */

import { qualidade } from './dados'
import { Inline } from '../Markdown'

export default function Qualidade() {
  return (
    <>
      <div className="placar">
        <span className="placar-valor">{qualidade.n_ok}/{qualidade.n}</span>
        <span className="placar-rotulo">
          checagens de <code>{qualidade.origem}</code>, refeitas sobre o CSV
        </span>
      </div>
      <ul className="checagens">
        {qualidade.checagens.map((c) => (
          <li key={c.nome}>
            <span className={c.ok ? 'marca-ok' : 'marca-nao'} aria-hidden="true">
              {c.ok ? '✔' : '✕'}
            </span>
            <span className="checagem-nome">{c.nome}</span>
            <span className="checagem-detalhe" title={c.detalhe}>{c.detalhe}</span>
            <span className="checagem-desc">{c.descricao}</span>
          </li>
        ))}
      </ul>
      <details className="tabela-fonte">
        <summary>Por que refeitas aqui e não lidas de um log</summary>
        <p className="dic-nota"><Inline texto={qualidade.porque_refeito} /></p>
      </details>
    </>
  )
}
