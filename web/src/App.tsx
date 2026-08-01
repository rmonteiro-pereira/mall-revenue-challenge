import { useEffect, useRef, useState } from 'react'
import { buscarEstado, ehErroAmigavel, perguntar } from './api'
import type { ErroAmigavel, Estado, Turno } from './api'
import { Markdown } from './Markdown'
import { Resposta } from './Resposta'
import { Traco } from './Traco'

// Etapas que o gateway realmente conhece. Não inclui "executando query_data"
// porque `Agente.responder()` é síncrono e não expõe gancho de progresso — o
// acoplamento está reportado no PR em vez de contornado aqui.
const ETAPAS = [
  'Montando o agente e carregando os dados…',
  'Consultando o modelo e executando as ferramentas…',
  'Verificando a proveniência de cada número…',
]

function Aviso({ erro, onFechar }: { erro: ErroAmigavel; onFechar?: () => void }) {
  return (
    <div className="erro-card" role="alert">
      <div className="erro-cabeca">
        <strong>{erro.titulo}</strong>
        {onFechar && (
          <button className="fechar" onClick={onFechar} aria-label="Fechar">×</button>
        )}
      </div>
      <p>{erro.detalhe}</p>
      <p className="erro-comofazer"><Markdown texto={erro.comofazer} /></p>
      <p className="erro-codigo">código: <code>{erro.codigo}</code></p>
    </div>
  )
}

export default function App() {
  const [modo, setModo] = useState('auto')
  const [forcarFixture, setForcarFixture] = useState(false)
  const [violacao, setViolacao] = useState(false)

  const [estado, setEstado] = useState<Estado | null>(null)
  const [turnos, setTurnos] = useState<Turno[]>([])
  const [ocupado, setOcupado] = useState(false)
  const [etapa, setEtapa] = useState(ETAPAS[0])
  const [erro, setErro] = useState<ErroAmigavel | null>(null)
  const [texto, setTexto] = useState('')
  const fimDoChat = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let vivo = true
    buscarEstado(modo, forcarFixture)
      .then((e) => vivo && setEstado(e))
      .catch((e) => vivo && ehErroAmigavel(e) && setErro(e))
    return () => { vivo = false }
  }, [modo, forcarFixture])

  useEffect(() => {
    fimDoChat.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turnos, ocupado])

  // Nunca ficar em silêncio: se a resposta demora, a etapa avança sozinha.
  useEffect(() => {
    if (!ocupado) return
    let i = 0
    setEtapa(ETAPAS[0])
    const id = setInterval(() => {
      i = Math.min(i + 1, ETAPAS.length - 1)
      setEtapa(ETAPAS[i])
    }, 2500)
    return () => clearInterval(id)
  }, [ocupado])

  async function enviar(pergunta: string) {
    const p = pergunta.trim()
    if (!p || ocupado) return
    setErro(null)
    setTexto('')
    setOcupado(true)
    try {
      const r = await perguntar({ pergunta: p, modo, forcar_fixture: forcarFixture, violacao })
      setTurnos((ts) => [...ts, r.turno])
    } catch (e) {
      if (ehErroAmigavel(e)) setErro(e)
      else
        setErro({
          codigo: 'falha_no_navegador',
          titulo: 'Algo falhou no navegador',
          detalhe: String(e),
          comofazer: 'Recarregue a página. Se persistir, use o modo **offline**.',
        })
    } finally {
      setOcupado(false)
    }
  }

  const ultimo = turnos.length ? turnos[turnos.length - 1] : null

  // As premissas da sessão menos as que já têm faixa própria acima. Sem este filtro
  // o aviso de fixture sairia duas vezes na mesma tela — que é exatamente o defeito
  // que esta reorganização veio consertar dentro da resposta.
  const premissasDaSessao = (estado?.ressalvas_sessao ?? []).filter(
    (r) => r !== estado?.aviso_dados && !r.startsWith('Integridade dos dados:'),
  )

  return (
    <div className="app">
      <nav className="lateral">
        <h1>🛍️ Agente do Shopping</h1>
        <p className="legenda">Lane CH-3 · ferramentas determinísticas em mundo fechado</p>

        <fieldset>
          <legend>Modo</legend>
          {['auto', 'offline', 'online'].map((m) => (
            <label key={m}>
              <input type="radio" name="modo" checked={modo === m}
                     onChange={() => setModo(m)} disabled={ocupado} />
              {m}
            </label>
          ))}
          <p className="ajuda">
            <strong>offline</strong> não usa LLM nem rede — é o caminho à prova de queda de
            internet.
          </p>
        </fieldset>

        <label className="check">
          <input type="checkbox" checked={forcarFixture} disabled={ocupado}
                 onChange={(e) => setForcarFixture(e.target.checked)} />
          Forçar fixtures
        </label>
        <label className="check">
          <input type="checkbox" checked={violacao} disabled={ocupado}
                 onChange={(e) => setViolacao(e.target.checked)} />
          Plantar violação na próxima resposta
        </label>

        <hr />

        <h2>Roteiro da demo</h2>
        {(estado?.roteiro ?? []).map((r, i) => (
          <button key={r.rotulo} className="botao-roteiro" disabled={ocupado}
                  onClick={() => enviar(r.pergunta)}>
            {i + 1}. {r.rotulo}
          </button>
        ))}
        <button className="botao-roteiro limpar" disabled={ocupado}
                onClick={() => setTurnos([])}>
          Limpar conversa
        </button>

        {estado?.ok && (
          <>
            <hr />
            <p className="legenda"><strong>Modo ativo:</strong> {estado.modo_ativo}</p>
            {estado.aviso_modo && <p className="ajuda aviso">{estado.aviso_modo}</p>}
            <p className="legenda">
              <strong>Dados:</strong>{' '}
              {Object.entries(estado.origem_dados ?? {})
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([k, v]) => `${k}=${v}`)
                .join(', ')}
            </p>
          </>
        )}
      </nav>

      <main className="conversa">
        <h1>Agente do Shopping</h1>
        <p className="legenda">
          Perguntas sobre 10 lojas × 12 meses. Todo número vem de ferramenta.
        </p>

        {estado?.aviso_dados && <div className="faixa faixa-intervencao">{estado.aviso_dados}</div>}
        {(estado?.avisos_integridade ?? []).map((a, i) => (
          <div key={i} className="faixa faixa-intervencao">Integridade dos dados: {a}</div>
        ))}
        {premissasDaSessao.length > 0 && (
          <details className="premissas-sessao">
            <summary>
              Premissas desta base — valem para todas as respostas{' '}
              <span className="contagem">{premissasDaSessao.length}</span>
            </summary>
            <ul>
              {premissasDaSessao.map((p, i) => <li key={i}>{p}</li>)}
            </ul>
          </details>
        )}
        {estado && !estado.ok && estado.erro && <Aviso erro={estado.erro} />}
        {erro && <Aviso erro={erro} onFechar={() => setErro(null)} />}

        <div className="mensagens">
          {turnos.map((t, i) => (
            <div key={i}>
              <div className="bolha usuario"><span className="avatar">🧑</span>
                <div>{t.pergunta}</div>
              </div>
              <div className="bolha agente"><span className="avatar">🤖</span>
                <div>
                  <Resposta turno={t} />
                  {t.veredito && !t.veredito.ok && (
                    <p className="alerta-bloqueio">
                      ⚠️ Resposta bloqueada pelo verificador de proveniência numérica — veja o
                      painel ao lado.
                    </p>
                  )}
                </div>
              </div>
            </div>
          ))}
          {ocupado && (
            <div className="bolha agente"><span className="avatar">🤖</span>
              <div className="pensando"><span className="girando" /> {etapa}</div>
            </div>
          )}
          <div ref={fimDoChat} />
        </div>

        <form className="entrada" onSubmit={(e) => { e.preventDefault(); enviar(texto) }}>
          <input value={texto} onChange={(e) => setTexto(e.target.value)} disabled={ocupado}
                 placeholder="Ex.: qual loja teve a maior venda por m² em dezembro?" />
          <button type="submit" disabled={ocupado || !texto.trim()} aria-label="Enviar">↑</button>
        </form>
      </main>

      <Traco turno={ultimo} ocupado={ocupado} etapa={etapa} />
    </div>
  )
}
