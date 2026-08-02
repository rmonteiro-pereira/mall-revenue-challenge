/* Os fatos do contrato, re-derivados do zero por `src/eda/verify_contract_facts.py`.
 *
 * O placar é o número inteiro, com as checagens ESTRUTURAIS separadas — e a separação
 * é o que impede a leitura errada. Sobre o substituto sintético a maioria dos fatos
 * DIVERGE, e divergir ali é o resultado correto: os "Fatos medidos" do contrato são
 * medidas da base do empregador, e o gerador reproduz a estrutura do problema, nunca
 * os valores. O que nunca pode divergir são as estruturais. */

import { contrato } from './dados'
import { Inline } from '../Markdown'

export default function Contrato() {
  if (!contrato.disponivel) {
    return (
      <>
        <p className="dic-proibida">
          <strong>Placar não apurado nesta geração.</strong> {contrato.motivo}
        </p>
        <p className="dic-nota">
          O verificador roda como <code>python {contrato.comando}</code> e precisa do
          virtualenv da CH-1. Sem ele a tela diz que não sabe, em vez de inventar um
          placar.
        </p>
      </>
    )
  }

  return (
    <>
      <div className="placar">
        <span className="placar-valor">{contrato.n_ok}/{contrato.n}</span>
        <span className="placar-rotulo">fatos re-derivados que conferem</span>
        <span className="placar-valor">{contrato.estruturais_ok}/{contrato.estruturais_n}</span>
        <span className="placar-rotulo">estruturais — estas têm que passar sempre</span>
      </div>
      <p className="dic-nota"><Inline texto={contrato.leitura} /></p>
      <ul className="checagens">
        {contrato.checagens.map((c) => (
          <li key={c.nome}>
            <span className={c.ok ? 'marca-ok' : 'marca-nao'} aria-hidden="true">
              {c.ok ? '✔' : '✕'}
            </span>
            <span className="checagem-nome">
              {c.nome}{' '}
              {c.estrutural && <span className="selo-estrutural">estrutural</span>}
            </span>
            <span className="checagem-detalhe" title={c.detalhe}>{c.detalhe}</span>
          </li>
        ))}
      </ul>
      <p className="dic-nota">
        Fonte: <code>{contrato.origem}</code> — executado como
        {' '}<code>python {contrato.comando}</code>, saída {contrato.codigo_saida}.
      </p>
    </>
  )
}
