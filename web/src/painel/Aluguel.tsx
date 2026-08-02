/* Por que o aluguel não é alavanca — e por que o fluxo é.
 *
 * O gráfico é de inclinação porque a resposta ESTÁ na inclinação: trocar o estimador
 * derruba a correlação do aluguel e levanta a do fluxo, e as duas linhas se cruzam.
 * Duas barras lado a lado mostrariam os mesmos quatro números sem mostrar a troca. */

import { useRef } from 'react'
import { aluguel, metricaPor } from './dados'
import type { ParCorrelacao } from './tipos'
import { extensao, folga, humanizar, linear, marcadores, num } from './formato'
import { Amostra, CaixaDica, Marca, useDica, useLargura } from './grafico'

/* Rótulos são texto de interface e podem ser escritos; números, não. Chave que não
 * estiver aqui cai no humanizador e aparece como veio do arquivo. */
const ROTULO_ESTIMADOR: Record<string, string> = {
  agrupada: 'Agrupada',
  within_media_das_correlacoes_por_loja: 'Within — média das lojas',
  within_demeanado: 'Within — demeanado',
}

const MARGEM = { cima: 26, direita: 30, baixo: 60, esquerda: 52 }
const LARGURA_MINIMA = 460

function rotuloDoPar(chave: string): string {
  const partes = chave.split('~')
  if (partes.length !== 2) return humanizar(chave)
  return `${metricaPor(partes[0]).rotulo} × ${metricaPor(partes[1]).rotulo}`
}

export default function Aluguel() {
  const caixa = useRef<HTMLDivElement>(null)
  const largura = useLargura(caixa, LARGURA_MINIMA)
  const altura = Math.round(Math.min(360, Math.max(280, largura * 0.42)))
  const { dica, mostrar, esconder } = useDica()

  const pares = Object.entries(aluguel.correlacoes)
    .filter((e): e is [string, ParCorrelacao] => typeof e[1] !== 'string')
  const nota = aluguel.correlacoes.estimadores
  const estimadores = pares.length ? Object.keys(pares[0][1]) : []

  const dy = folga(extensao(pares.flatMap(([, v]) => Object.values(v))), 0.14)
  const ey = linear(dy[0], dy[1], altura - MARGEM.baixo, MARGEM.cima)
  const ex = linear(0, Math.max(1, estimadores.length - 1), MARGEM.esquerda, largura - MARGEM.direita)
  const marcasY = marcadores(dy[0], dy[1], 5)

  return (
    <>
      <p className="pergunta">{aluguel.pergunta}</p>
      <p className="resposta">{aluguel.resposta}</p>

      <ol className="motivos">
        {aluguel.motivos.map((m, i) => (
          <li key={m.motivo}>
            <span className="motivo-indice">{i + 1}</span>
            <div>
              <h3>{m.motivo}</h3>
              <p>{m.leitura}</p>
            </div>
          </li>
        ))}
      </ol>

      <p className="rotulo-bloco">
        A mesma correlação, três estimadores
      </p>
      <div className="tela-grafico" ref={caixa}>
        <svg
          width={largura} height={altura}
          role="img"
          aria-label="Correlação com vendas por m², do estimador agrupado ao within, para aluguel e para fluxo"
          onMouseLeave={esconder}
        >
          {marcasY.map((v) => (
            <g key={v}>
              <line className="grade" x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={ey(v)} y2={ey(v)} />
              <text className="rotulo-eixo" x={MARGEM.esquerda - 8} y={ey(v)} textAnchor="end" dominantBaseline="middle">
                {num(v, 2)}
              </text>
            </g>
          ))}

          {estimadores.map((chave, i) => (
            <g key={chave}>
              <line className="grade grade-vertical" x1={ex(i)} x2={ex(i)} y1={MARGEM.cima} y2={altura - MARGEM.baixo} />
              <text
                className="rotulo-eixo rotulo-quebrado"
                x={ex(i)}
                y={altura - MARGEM.baixo + 20}
                textAnchor={i === 0 ? 'start' : i === estimadores.length - 1 ? 'end' : 'middle'}
              >
                {(ROTULO_ESTIMADOR[chave] ?? humanizar(chave)).split(' — ').map((linha, k) => (
                  <tspan key={k} x={ex(i)} dy={k === 0 ? 0 : 15}>{linha}</tspan>
                ))}
              </text>
            </g>
          ))}

          {pares.map(([chavePar, valores], s) => {
            const serie = `serie-${(s % 2) + 1}`
            const pontos = estimadores.map((e, i) => ({
              i,
              chave: e,
              v: valores[e as keyof ParCorrelacao],
            }))
            return (
              <g key={chavePar} className={serie}>
                <polyline
                  className="linha-inclinacao"
                  points={pontos.map((p) => `${ex(p.i)},${ey(p.v)}`).join(' ')}
                />
                {pontos.map((p) => (
                  <g
                    key={p.chave}
                    onMouseEnter={() => mostrar({
                      x: ex(p.i),
                      y: ey(p.v) - 8,
                      conteudo: (
                        <>
                          <strong>{rotuloDoPar(chavePar)}</strong>
                          <span className="dica-linha">
                            {ROTULO_ESTIMADOR[p.chave] ?? humanizar(p.chave)}
                          </span>
                          <span className="dica-linha">Correlação {num(p.v, 4)}</span>
                        </>
                      ),
                    })}
                  >
                    <Marca className="marca" forma={s === 0 ? 'circulo' : 'losango'} cx={ex(p.i)} cy={ey(p.v)} r={5.5} />
                    <Marca className="alvo" forma="circulo" cx={ex(p.i)} cy={ey(p.v)} r={11} />
                  </g>
                ))}
                <text
                  className="rotulo-direto"
                  x={ex(0)}
                  y={ey(valores[estimadores[0] as keyof ParCorrelacao]) - 14}
                  textAnchor="start"
                >
                  {rotuloDoPar(chavePar)}
                </text>
              </g>
            )
          })}

          <line className="eixo" x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={altura - MARGEM.baixo} y2={altura - MARGEM.baixo} />
          <text
            className="titulo-eixo"
            transform={`translate(14 ${(MARGEM.cima + altura - MARGEM.baixo) / 2}) rotate(-90)`}
            textAnchor="middle"
          >
            Correlação de Pearson
          </text>
        </svg>
        <CaixaDica dica={dica} largura={largura} />
      </div>

      {/* Rótulo direto no gráfico E legenda: quem escaneia pega no gráfico, quem
          precisa conferir a codificação pega na legenda. */}
      <ul className="legenda-grafico">
        {pares.map(([chavePar], s) => (
          <li key={chavePar}>
            <span className={`legenda-marca serie-${(s % 2) + 1}`}>
              <Amostra forma={s === 0 ? 'circulo' : 'losango'} />
            </span>
            {rotuloDoPar(chavePar)}
          </li>
        ))}
      </ul>

      {typeof nota === 'string' && <p className="medida-nota">{nota}</p>}

      <div className="nota nota-conclusao">
        <p className="rotulo-bloco">Conclusão</p>
        <p>{aluguel.conclusao}</p>
      </div>
    </>
  )
}
