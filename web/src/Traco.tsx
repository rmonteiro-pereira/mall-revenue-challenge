// O painel "Traço de ferramentas".
//
// Isto é o entregável, não enfeite: o avaliador precisa VER que cada número da
// resposta saiu de uma chamada de ferramenta, e ver o verificador de proveniência
// aprovando ou bloqueando o texto. A versão Streamlit já acertava isso — o que
// está aqui preserva a estrutura dela (faixa de proveniência, cartão por passo com
// a assinatura em monospace, JSON colapsável, "Ressalvas embutidas no payload") e
// muda só o que era defeito:
//
//  - O painel rolava junto com o chat. Numa conversa de 5 perguntas ele saía de
//    vista e sobrava uma coluna vazia justo quando havia mais o que mostrar.
//    Agora ele é sticky e rola por dentro.
//  - A intervenção do guardrail aparecia como um aviso amarelo entre outros.
//    Ela é o fecho da apresentação, então virou um bloco próprio, acima de tudo.

import { useState } from 'react'
import type { Passo, Turno } from './api'

function assinatura(p: Passo): string {
  const args = Object.entries(p.argumentos)
    .map(([k, v]) => `${k}=${typeof v === 'string' ? `'${v}'` : String(v)}`)
    .join(', ')
  return `${p.ferramenta}(${args})`
}

function CartaoPasso({ p, indice, abertoInicial }: {
  p: Passo; indice: number; abertoInicial: boolean
}) {
  const [aberto, setAberto] = useState(abertoInicial)
  const [jsonAberto, setJsonAberto] = useState(false)

  return (
    <div className={`passo ${p.houve_erro ? 'passo-erro' : ''}`}>
      <button className="passo-cabeca" onClick={() => setAberto(!aberto)} aria-expanded={aberto}>
        <span className={`ponto ${p.houve_erro ? 'ponto-vermelho' : 'ponto-verde'}`} />
        <code className="assinatura">{indice}. {assinatura(p)}</code>
        <span className="chevron">{aberto ? '▾' : '▸'}</span>
      </button>

      {aberto && (
        <div className="passo-corpo">
          {p.houve_erro ? (
            <p className="erro-ferramenta">{p.erro}</p>
          ) : (
            <>
              <button className="json-toggle" onClick={() => setJsonAberto(!jsonAberto)}>
                {jsonAberto ? '▾' : '▸'} <code>{'{...}'}</code>
              </button>
              {jsonAberto && (
                <pre className="json">{JSON.stringify(p.resultado, null, 2)}</pre>
              )}
            </>
          )}

          {p.ressalvas.length > 0 && (
            <>
              <p className="ressalvas-titulo">Ressalvas embutidas no payload</p>
              <ul className="ressalvas">
                {p.ressalvas.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  )
}

export function Traco({ turno, ocupado, etapa }: {
  turno: Turno | null; ocupado: boolean; etapa: string
}) {
  return (
    <aside className="traco">
      <h2>Traço de ferramentas</h2>
      <p className="legenda">Toda resposta é montada só com o que aparece aqui.</p>

      {ocupado && (
        <div className="faixa faixa-progresso" role="status" aria-live="polite">
          <span className="girando" aria-hidden="true" />
          <div>
            <strong>{etapa}</strong>
            <p className="legenda">
              O painel se preenche quando o turno termina — cada passo abaixo é uma chamada
              que realmente aconteceu.
            </p>
          </div>
        </div>
      )}

      {!turno && !ocupado && (
        <div className="vazio">
          <p className="legenda">
            Faça uma pergunta — ou use o roteiro da demo na barra lateral.
          </p>
          <p className="ressalvas-titulo">As cinco ferramentas</p>
          <ul className="ferramentas">
            <li><code>query_data</code> — descritivas sobre o observado</li>
            <li><code>forecast_sales</code> — projeção pelo modelo sazonal congelado</li>
            <li><code>scenario_impact</code> — cenário pela elasticidade fluxo→vendas</li>
            <li><code>event_effect</code> — efeito do mês, com a ressalva de confundimento</li>
            <li><code>get_model_card</code> — o que pode e o que <strong>não</strong> pode ser afirmado</li>
          </ul>
        </div>
      )}

      {turno && (
        <>
          {/* O fecho da apresentação: o guardrail barrou e mandou refazer.
              Vem antes de tudo porque é o momento mais importante da tela. */}
          {turno.bloqueios.length > 0 && (
            <div className="faixa faixa-intervencao">
              <strong>⚠ O guardrail interveio</strong>
              <p>
                Bloqueou {turno.bloqueios.length} resposta(s) no caminho — números sem origem:{' '}
                {[...new Set(turno.bloqueios.flatMap((b) => b.orfaos))]
                  .map((o) => `'${o}'`)
                  .join(', ')}{' '}
                — e mandou o modelo refazer. <strong>A resposta exibida é a refeita, aprovada.</strong>
              </p>
              <p className="legenda">
                Sem esta camada, estes números teriam ido para a tela com uma justificativa
                convincente.
              </p>
            </div>
          )}

          {turno.veredito === null && (
            <div className="faixa faixa-neutra">Guardrail não executado.</div>
          )}

          {turno.veredito?.ok && (
            <div className="faixa faixa-ok">
              ✓ Proveniência numérica OK — {turno.veredito.mensagem}
            </div>
          )}

          {turno.veredito && !turno.veredito.ok && (
            <div className="faixa faixa-bloqueado">
              <strong>
                ✗ BLOQUEADO — números sem origem:{' '}
                {turno.veredito.orfaos.map((o) => `'${o}'`).join(', ')}
              </strong>
              <p className="legenda">
                O verificador extraiu cada numeral da resposta e não achou respaldo para estes
                nas saídas de ferramenta deste turno.
              </p>
            </div>
          )}

          {turno.bloqueios.length === 0 && turno.tentativas > 1 && (
            <div className="faixa faixa-intervencao">
              O guardrail mandou o modelo refazer a resposta {turno.tentativas - 1}x.
            </div>
          )}

          {turno.recusa && (
            <div className="faixa faixa-intervencao">
              Recusa de escopo acionada: <code>{turno.recusa}</code>
            </div>
          )}

          {turno.passos.length === 0 ? (
            <p className="legenda">Nenhuma ferramenta chamada neste turno.</p>
          ) : (
            turno.passos.map((p, i) => (
              <CartaoPasso key={i} p={p} indice={i + 1} abertoInicial={i === 0} />
            ))
          )}

          {turno.segundos !== null && (
            <p className="legenda tempo">respondido em {turno.segundos.toFixed(1)}s · modo {turno.modo}</p>
          )}
        </>
      )}
    </aside>
  )
}
