// Contrato com src/agent/api.py. Os nomes dos campos seguem o Turno do agente,
// não uma tradução: quem ler o painel e o `tipos.py` vê a mesma coisa.

export type Passo = {
  ferramenta: string
  argumentos: Record<string, unknown>
  houve_erro: boolean
  erro: string | null
  resultado: unknown
  ressalvas: string[]
}

export type Veredito = {
  ok: boolean
  mensagem: string
  orfaos: string[]
  numerais_conferidos: number
}

export type Bloqueio = { orfaos: string[]; tentativa: number | null }

/** A mesma resposta em três pesos — ver `src/agent/apresentacao.py`.
 *
 * `manchete` responde a pergunta e traz o número. `destaque` é a ÚNICA ressalva que
 * disputa espaço com ela. `blocos` é o resto, subordinado e recolhível. `de_sessao`
 * são as que já estão no cabeçalho e por isso não se repetem aqui.
 *
 * Vem nulo no caminho online: lá o texto é prosa do LLM e não há como separá-lo sem
 * adivinhar. A hierarquia, nesse caminho, é pedida pelo prompt.
 */
export type Apresentacao = {
  manchete: string
  destaque: string | null
  blocos: { rubrica: string; itens: string[] }[]
  de_sessao: string[]
}

export type Turno = {
  pergunta: string
  resposta: string
  modo: string
  recusa: string | null
  tentativas: number
  erro: string | null
  segundos: number | null
  passos: Passo[]
  veredito: Veredito | null
  bloqueios: Bloqueio[]
  apresentacao: Apresentacao | null
  marcos: Marco[]
}

/** Erro já traduzido pelo gateway. Nunca contém stack trace. */
export type ErroAmigavel = {
  codigo: string
  titulo: string
  detalhe: string
  comofazer: string
}

export type Estado = {
  ok: boolean
  erro?: ErroAmigavel
  modo_ativo?: string
  aviso_modo?: string | null
  origem_dados?: Record<string, string>
  aviso_dados?: string | null
  avisos_integridade?: string[]
  /** O que vale antes de qualquer pergunta. Mostrado UMA vez, no topo da conversa. */
  ressalvas_sessao?: string[]
  roteiro: { rotulo: string; pergunta: string }[]
  ferramentas?: { nome: string; o_que_faz: string }[]
}

const REDE_CAIU: ErroAmigavel = {
  codigo: 'servidor_fora',
  titulo: 'Não consegui falar com o servidor da demo',
  detalhe:
    'A página carregou, mas a API em /api não respondeu. Normalmente é o processo do ' +
    'FastAPI que parou.',
  comofazer: 'Suba de novo com `make demo`, que constrói o SPA e sobe o servidor num comando só.',
}

/** Toda falha vira ErroAmigavel — a tela nunca recebe exceção crua. */
async function pedir<T>(url: string, init?: RequestInit): Promise<T> {
  let resposta: Response
  try {
    resposta = await fetch(url, init)
  } catch {
    throw REDE_CAIU
  }

  let corpo: unknown = null
  try {
    corpo = await resposta.json()
  } catch {
    throw {
      codigo: 'resposta_ilegivel',
      titulo: 'O servidor respondeu algo que não consegui ler',
      detalhe: `HTTP ${resposta.status} sem corpo JSON válido.`,
      comofazer: 'Verifique o terminal onde o servidor está rodando.',
    } as ErroAmigavel
  }

  const comErro = corpo as { erro?: ErroAmigavel }
  if (!resposta.ok || comErro?.erro) {
    throw (comErro?.erro ?? REDE_CAIU)
  }
  return corpo as T
}

export function buscarEstado(modo: string, forcarFixture: boolean): Promise<Estado> {
  const q = new URLSearchParams({ modo, forcar_fixture: String(forcarFixture) })
  return pedir<Estado>(`api/estado?${q}`)
}

export function perguntar(body: {
  pergunta: string
  modo: string
  forcar_fixture: boolean
  violacao: boolean
}): Promise<{ ok: boolean; turno: Turno }> {
  return pedir(`api/perguntar`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

/** Um marco do turno, emitido enquanto ele acontece. Ver `_Progresso` em agent.py. */
export type Marco = {
  evento: string
  em_segundos: number
  ida?: number
  proposito?: string
  nome?: string
  argumentos?: Record<string, unknown>
  houve_erro?: boolean
  intencao?: string
  categoria?: string
  tentativa?: number
  orfaos?: string[]
}

/** Faz a pergunta recebendo os marcos ao vivo; resolve quando o turno fecha.
 *
 * Medido: 30 a 50s por pergunta no modelo local, TODO em geração. Não dá para
 * encurtar daqui — dá para parar de mentir sobre o que está acontecendo durante.
 *
 * `fetch` + leitura do corpo em vez de `EventSource` porque a pergunta é POST e o
 * `EventSource` só faz GET; mandar a pergunta na query string colocaria texto do
 * usuário na URL.
 */
export async function perguntarEmStream(
  body: { pergunta: string; modo: string; forcar_fixture: boolean; violacao: boolean },
  aoMarco: (m: Marco) => void,
): Promise<Turno> {
  let resposta: Response
  try {
    resposta = await fetch('api/perguntar/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw REDE_CAIU
  }
  if (!resposta.ok || !resposta.body) throw REDE_CAIU

  const leitor = resposta.body.getReader()
  const decodificador = new TextDecoder()
  let pendente = ''
  let turno: Turno | null = null

  for (;;) {
    const { done, value } = await leitor.read()
    if (done) break
    pendente += decodificador.decode(value, { stream: true })

    // SSE separa eventos por linha em branco. O último pedaço pode estar partido
    // no meio de um JSON, então ele volta para o buffer.
    const partes = pendente.split('\n\n')
    pendente = partes.pop() ?? ''
    for (const parte of partes) {
      const linha = parte.split('\n').find((l) => l.startsWith('data: '))
      if (!linha) continue
      const ev = JSON.parse(linha.slice(6))
      if (ev.evento === 'turno') turno = ev.turno as Turno
      else if (ev.evento === 'erro') throw ev.erro as ErroAmigavel
      else aoMarco(ev as Marco)
    }
  }

  if (!turno) throw REDE_CAIU
  return turno
}

export function ehErroAmigavel(e: unknown): e is ErroAmigavel {
  return typeof e === 'object' && e !== null && 'titulo' in e && 'comofazer' in e
}
