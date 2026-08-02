/* Linhagem ponta a ponta, desenhada a partir do grafo que o gerador emitiu.
 *
 * A existência de cada arquivo foi conferida no momento de gerar o JSON, então um
 * arquivo ausente aparece em vermelho em vez de aparecer igual aos outros — que é a
 * diferença entre um diagrama de arquitetura e um diagrama de arquitetura que serve
 * para alguma coisa.
 *
 * A coluna de cada nó vem do dado (`col`), não da folha de estilo: a topologia é
 * propriedade do pipeline. O SVG só resolve onde isso cai em pixels. */

import { linhagem } from './dados'
import { encurtar } from './medida'

/* Sete camadas em pixels: as caixas são estreitas de propósito, para o diagrama
 * INTEIRO caber ao lado da barra de fatias num monitor de 1440 sem precisar rolar o
 * container. Um diagrama de linhagem cortado na sétima coluna não prova linhagem
 * nenhuma — prova que o nó final existe em algum lugar fora da tela. O caminho
 * completo de cada arquivo continua no `title` do nó. */
const LARG = 132
const VAO_X = 150
const ALT = 84
const VAO_Y = 20
const MARGEM = 8
const LINHAS_VISIVEIS = 4
const CARACTERES = 17

export default function Linhagem() {
  const porColuna = new Map<number, string[]>()
  for (const n of linhagem.nos) {
    const atual = porColuna.get(n.col) ?? []
    atual.push(n.id)
    porColuna.set(n.col, atual)
  }
  const colunas = [...porColuna.keys()].sort((a, b) => a - b)
  const maxLinhas = Math.max(...[...porColuna.values()].map((v) => v.length))

  const pos = new Map<string, { x: number; y: number }>()
  for (const n of linhagem.nos) {
    const fila = porColuna.get(n.col) ?? []
    const i = fila.indexOf(n.id)
    const alturaFila = fila.length * ALT + (fila.length - 1) * VAO_Y
    const alturaMax = maxLinhas * ALT + (maxLinhas - 1) * VAO_Y
    pos.set(n.id, {
      x: MARGEM + colunas.indexOf(n.col) * VAO_X,
      y: MARGEM + (alturaMax - alturaFila) / 2 + i * (ALT + VAO_Y),
    })
  }

  const largura = MARGEM * 2 + (colunas.length - 1) * VAO_X + LARG
  const altura = MARGEM * 2 + maxLinhas * ALT + (maxLinhas - 1) * VAO_Y

  return (
    <div className="tela-grafico" style={{ height: '100%' }}>
      <svg width={largura} height={altura} role="img"
           aria-label="Linhagem do dado, da base de origem aos entregáveis">
        {linhagem.arestas.map((a) => {
          const de = pos.get(a.de)
          const para = pos.get(a.para)
          if (!de || !para) return null
          const x1 = de.x + LARG
          const y1 = de.y + ALT / 2
          const x2 = para.x - 5
          const y2 = para.y + ALT / 2
          const meio = (x1 + x2) / 2
          return (
            <g key={`${a.de}-${a.para}`}>
              <title>{`${a.de} → ${a.para}: ${a.rotulo}`}</title>
              <path className="aresta"
                    d={`M ${x1} ${y1} C ${meio} ${y1}, ${meio} ${y2}, ${x2} ${y2}`} />
              <path className="aresta-ponta"
                    d={`M ${x2} ${y2} l -5 -3.4 l 0 6.8 Z`} />
            </g>
          )
        })}

        {linhagem.nos.map((n) => {
          const p = pos.get(n.id)!
          const visiveis = n.arquivos.slice(0, LINHAS_VISIVEIS)
          const resto = n.arquivos.length - visiveis.length
          return (
            <g key={n.id}>
              <title>
                {`${n.nota}\n\n`}
                {n.arquivos.map((f) => `${f.existe ? '' : 'AUSENTE '}${f.caminho}`).join('\n')}
              </title>
              <rect className="no-caixa" x={p.x} y={p.y} width={LARG} height={ALT} rx={7} />
              <text className="no-titulo" x={p.x + 8} y={p.y + 15}>{n.rotulo}</text>
              {visiveis.map((f, i) => (
                <text key={f.caminho}
                      className={`no-linha${f.existe ? '' : ' ausente'}`}
                      x={p.x + 8} y={p.y + 30 + i * 11}>
                  {f.existe ? '' : '✕ '}
                  {encurtar(f.caminho.split('/').pop() ?? '', CARACTERES)}
                  {f.linhas != null ? ` ·${f.linhas}` : ''}
                </text>
              ))}
              {resto > 0 && (
                <text className="no-linha" x={p.x + 8} y={p.y + 30 + visiveis.length * 11}>
                  +{resto}
                </text>
              )}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
