// Renderizador mínimo do subconjunto que o agente realmente emite: parágrafos,
// listas com "- ", **negrito** e `código`.
//
// Uma dependência de markdown resolveria mais casos, mas cada dependência é um
// passo a mais que pode quebrar no build do CI, e o mandato pede prazo. Se o
// agente passar a emitir tabelas ou títulos, este arquivo cresce — ou aí sim
// entra uma biblioteca.
//
// Não há dangerouslySetInnerHTML aqui de propósito: o texto vem de um LLM, e
// montar nós do React em vez de injetar HTML tira a classe inteira de injeção
// da jogada.

import { Fragment, type ReactNode } from 'react'

function inline(texto: string, chave: string): ReactNode[] {
  const partes: ReactNode[] = []
  // Alterna entre **negrito** e `código`, preservando o resto literal.
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let ultimo = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(texto)) !== null) {
    if (m.index > ultimo) partes.push(texto.slice(ultimo, m.index))
    const tk = m[0]
    if (tk.startsWith('**')) {
      partes.push(<strong key={`${chave}-b${i}`}>{tk.slice(2, -2)}</strong>)
    } else {
      partes.push(<code key={`${chave}-c${i}`}>{tk.slice(1, -1)}</code>)
    }
    ultimo = m.index + tk.length
    i += 1
  }
  if (ultimo < texto.length) partes.push(texto.slice(ultimo))
  return partes
}

export function Markdown({ texto }: { texto: string }) {
  const linhas = texto.split('\n')
  const blocos: ReactNode[] = []
  let paragrafo: string[] = []
  let lista: string[] = []
  let citacao: string[] = []

  const fecharParagrafo = () => {
    if (paragrafo.length) {
      const t = paragrafo.join(' ')
      blocos.push(<p key={`p${blocos.length}`}>{inline(t, `p${blocos.length}`)}</p>)
      paragrafo = []
    }
  }
  const fecharLista = () => {
    if (lista.length) {
      blocos.push(
        <ul key={`u${blocos.length}`}>
          {lista.map((item, j) => (
            <li key={j}>{inline(item, `u${blocos.length}-${j}`)}</li>
          ))}
        </ul>,
      )
      lista = []
    }
  }

  // O agente abre a resposta com "> ATENÇÃO: …" quando está sobre fixtures.
  // Sem tratar a citação, esse aviso aparecia com o '>' literal na tela.
  const fecharCitacao = () => {
    if (citacao.length) {
      const t = citacao.join(' ')
      blocos.push(
        <blockquote key={`q${blocos.length}`}>{inline(t, `q${blocos.length}`)}</blockquote>,
      )
      citacao = []
    }
  }

  for (const linha of linhas) {
    const t = linha.trim()
    if (!t) {
      fecharLista()
      fecharCitacao()
      fecharParagrafo()
      continue
    }
    if (t.startsWith('>')) {
      fecharLista()
      fecharParagrafo()
      citacao.push(t.replace(/^>\s?/, ''))
      continue
    }
    if (t.startsWith('- ') || t.startsWith('* ')) {
      fecharParagrafo()
      fecharCitacao()
      lista.push(t.slice(2))
      continue
    }
    fecharLista()
    fecharCitacao()
    paragrafo.push(t)
  }
  fecharLista()
  fecharCitacao()
  fecharParagrafo()

  return <Fragment>{blocos}</Fragment>
}
