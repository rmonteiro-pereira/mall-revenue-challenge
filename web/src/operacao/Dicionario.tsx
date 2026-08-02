/* Dicionário de métricas — a camada semântica, lida do modelo de MUNDO FECHADO do
 * agente (`src/agent/tools.py`, por AST, sem nunca executar o módulo).
 *
 * A peça que interessa não é a lista de métricas: é `_SEM_SOMA`. Ela declara, em
 * código, qual operação NÃO tem significado sobre cada métrica — e declara a razão
 * junto. Governança de métrica costuma morar numa wiki que ninguém lê e que ninguém
 * consegue provar que está em vigor; aqui ela mora no mesmo arquivo que o agente
 * executa, o agente recusa por causa dela, e esta tela apenas a exibe.
 *
 * Por isso a operação proibida aparece riscada em vez de omitida: esconder a operação
 * ilegal ensina menos do que mostrá-la barrada com o motivo colado. */

import { dicionario } from './dados'
import { Inline } from '../Markdown'

export default function Dicionario() {
  return (
    <>
      <div className="placar">
        <span className="placar-valor">{dicionario.n_metricas}</span>
        <span className="placar-rotulo">métricas — fora daqui nada existe para o agente</span>
        <span className="placar-valor">{dicionario.n_agregacoes}</span>
        <span className="placar-rotulo">agregações legais</span>
        <span className="placar-valor">{dicionario.n_proibidas}</span>
        <span className="placar-rotulo">proibições declaradas</span>
      </div>

      {dicionario.metricas.map((m) => (
        <div key={m.chave} className="dic-metrica">
          <div className="dic-cabeca">
            <span className="dic-chave">{m.chave}</span>
            <span className="dic-unidade">{m.unidade}</span>
            <span className="dic-unidade">← {m.coluna_de}</span>
            {m.formula && <span className="op-selo">{m.formula}</span>}
          </div>
          <p className="dic-def">{m.rotulo}</p>
          <div className="dic-ops">
            {m.permitidas.map((a) => (
              <span key={a} className="op-selo">{a}</span>
            ))}
            {m.proibida && (
              <span className="op-selo proibido" title={m.proibida.razao}>
                {m.proibida.operacao}
              </span>
            )}
          </div>
          {m.proibida && (
            <p className="dic-proibida">
              <strong>{m.proibida.operacao} é ilegal.</strong> {m.proibida.razao}
            </p>
          )}
          {m.nota && <p className="dic-nota"><Inline texto={m.nota} /></p>}
        </div>
      ))}

      <p className="dic-nota">Extraído de {dicionario.origem}.</p>
    </>
  )
}
