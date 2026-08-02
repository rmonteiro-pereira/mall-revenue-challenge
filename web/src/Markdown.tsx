// Renderizador mínimo do subconjunto que o agente realmente emite: parágrafos,
// listas com "- ", **negrito**, *itálico* e `código`.
//
// Tem um segundo consumidor: a faixa de procedência do painel e da operação. Ela
// vem de `src/reporting/sources.py`, que a redige em Markdown porque o RELATORIO.md a
// renderiza — e por um tempo as duas telas despejaram essa string como texto puro,
// deixando asteriscos e crases à mostra na PRIMEIRA frase que o leitor vê.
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

export function Inline({ texto }: { texto: string }) {
  return <Fragment>{inline(texto, 'i')}</Fragment>
}

function inline(texto: string, chave: string): ReactNode[] {
  const partes: ReactNode[] = []
  // Alterna entre **negrito**, *itálico* e `código`, preservando o resto literal.
  // A ordem da alternância importa: `**` tem de ser testado antes de `*`, senão o
  // negrito é lido como um itálico vazio.
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g
  let ultimo = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(texto)) !== null) {
    if (m.index > ultimo) partes.push(texto.slice(ultimo, m.index))
    const tk = m[0]
    if (tk.startsWith('**')) {
      partes.push(<strong key={`${chave}-b${i}`}>{tk.slice(2, -2)}</strong>)
    } else if (tk.startsWith('*')) {
      // Recursivo porque o itálico costuma envolver uma frase inteira, com crases
      // dentro — a faixa de procedência do painel é exatamente esse caso. Sem
      // descer de novo, o `código` aninhado sairia com as crases à mostra.
      partes.push(<em key={`${chave}-i${i}`}>{inline(tk.slice(1, -1), `${chave}-i${i}`)}</em>)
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
  let tabela: string[] = []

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

  // Ranking sai como tabela markdown (`| # | Loja | ... |`). Sem tratar aqui, a
  // resposta chegava à tela como uma sopa de pipes — ilegível pelo mesmo motivo
  // pelo qual as ressalvas afogavam o número: a informação estava lá e não dava
  // para ler. A linha de separador (`|---|`) é descartada.
  const fecharTabela = () => {
    if (!tabela.length) return
    const celulas = (l: string) =>
      l.replace(/^\||\|$/g, '').split('|').map((c) => c.trim())
    const [cabecalho, ...corpo] = tabela.filter((l) => !/^\|[\s|:-]+\|$/.test(l))
    const chave = `t${blocos.length}`
    blocos.push(
      <div className="tabela-rolavel" key={chave}>
        <table>
          <thead>
            <tr>{celulas(cabecalho).map((c, j) => (
              <th key={j}>{inline(c, `${chave}-h${j}`)}</th>
            ))}</tr>
          </thead>
          <tbody>
            {corpo.map((linha, i) => (
              <tr key={i}>{celulas(linha).map((c, j) => (
                <td key={j}>{inline(c, `${chave}-${i}-${j}`)}</td>
              ))}</tr>
            ))}
          </tbody>
        </table>
      </div>,
    )
    tabela = []
  }

  // O caminho online ainda pode abrir com "> …". O offline não abre mais: o aviso
  // de procedência virou ressalva de sessão e mora no cabeçalho.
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
      fecharTabela()
      fecharParagrafo()
      continue
    }
    if (t.startsWith('|') && t.endsWith('|')) {
      fecharLista()
      fecharCitacao()
      fecharParagrafo()
      tabela.push(t)
      continue
    }
    if (t.startsWith('>')) {
      fecharLista()
      fecharTabela()
      fecharParagrafo()
      citacao.push(t.replace(/^>\s?/, ''))
      continue
    }
    if (t.startsWith('- ') || t.startsWith('* ')) {
      fecharParagrafo()
      fecharCitacao()
      fecharTabela()
      lista.push(t.slice(2))
      continue
    }
    fecharLista()
    fecharCitacao()
    fecharTabela()
    paragrafo.push(t)
  }
  fecharLista()
  fecharCitacao()
  fecharTabela()
  fecharParagrafo()

  return <Fragment>{blocos}</Fragment>
}
