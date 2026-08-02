/* A peça central do painel: a mesma nuvem, dois estimadores.
 *
 * No AGRUPADO cada ponto é uma observação crua e a nuvem responde "o que distingue
 * uma loja da outra". No WITHIN cada série perde a média da própria loja e a nuvem
 * passa a responder "o que acontece dentro de uma loja ao longo do ano". São
 * perguntas diferentes, dão inclinações diferentes, e é o paradoxo de Simpson — a
 * coisa mais difícil de explicar em prosa neste projeto e a mais fácil de mostrar
 * em movimento. Por isso o gerador manda as 120 linhas cruas: a troca acontece no
 * navegador, sem ida ao servidor. */

import { useMemo, useRef, useState } from 'react'
import {
  degrauDaLoja, formaDaLoja, lojas, meses, metricaPor, metricas,
  ordemPorNivel, pontos, reta, tabela, valor, eventoDoMes,
} from './dados'
import { casasDoPasso, extensao, folga, linear, marcadores, num } from './formato'
import { Amostra, CaixaDica, Marca, useDica, useLargura } from './grafico'

/* Colunas do eixo, por chave — não por valor. Quem define quais colunas existem é
 * `METRICAS`, no gerador; o rótulo, a unidade e a precisão vêm de lá. */
const CHAVE_X = 'fluxo_mil'
const CHAVE_Y_INICIAL = 'vendas_m2'

const MARGEM = { cima: 18, direita: 16, baixo: 46, esquerda: 62 }
const LARGURA_MINIMA = 380

export default function Dispersao() {
  const caixa = useRef<HTMLDivElement>(null)
  const largura = useLargura(caixa, LARGURA_MINIMA)
  const altura = Math.round(Math.min(430, Math.max(300, largura * 0.52)))

  const [within, setWithin] = useState(false)
  const [chaveY, setChaveY] = useState(CHAVE_Y_INICIAL)
  const [retasLoja, setRetasLoja] = useState(true)
  const [foco, setFoco] = useState<string | null>(null)
  const { dica, mostrar, esconder } = useDica()

  const mx = metricaPor(CHAVE_X)
  const my = metricaPor(chaveY)

  const ps = useMemo(() => pontos(CHAVE_X, chaveY, within), [chaveY, within])

  const [dx, dy] = useMemo(() => [
    folga(extensao(ps.map((p) => p.x))),
    folga(extensao(ps.map((p) => p.y))),
  ], [ps])

  const ex = linear(dx[0], dx[1], MARGEM.esquerda, largura - MARGEM.direita)
  const ey = linear(dy[0], dy[1], altura - MARGEM.baixo, MARGEM.cima)

  const marcasX = marcadores(dx[0], dx[1], 6)
  const marcasY = marcadores(dy[0], dy[1], 5)
  const casasX = casasDoPasso(marcasX)
  const casasY = casasDoPasso(marcasY)

  /* Uma reta por loja e uma reta sobre tudo. A comparação das duas inclinações é o
   * conteúdo do gráfico: quando elas discordam, agregar mudou a resposta. */
  const retas = useMemo(() => {
    const porLoja = new Map<string, { a: number; b: number; x0: number; x1: number }>()
    for (const loja of lojas) {
      const meus = ps.filter((p) => p.loja === loja)
      const r = reta(meus)
      if (!r) continue
      const [x0, x1] = extensao(meus.map((p) => p.x))
      porLoja.set(loja, { ...r, x0, x1 })
    }
    return { porLoja, agrupada: reta(ps) }
  }, [ps])

  const inclinacaoMedia = useMemo(() => {
    const bs = [...retas.porLoja.values()].map((r) => r.b)
    return bs.length ? bs.reduce((s, b) => s + b, 0) / bs.length : Number.NaN
  }, [retas])

  return (
    <div className="dispersao">
      <div className="controles">
        <div
          className="segmentado"
          role="group"
          aria-label="Estimador da nuvem de pontos"
        >
          <button
            type="button"
            className={!within ? 'ativo' : ''}
            aria-pressed={!within}
            onClick={() => setWithin(false)}
          >
            Agrupado
          </button>
          <button
            type="button"
            className={within ? 'ativo' : ''}
            aria-pressed={within}
            onClick={() => setWithin(true)}
          >
            Within
          </button>
        </div>

        <label className="campo">
          <span>Eixo vertical</span>
          <select value={chaveY} onChange={(e) => setChaveY(e.target.value)}>
            {metricas.filter((m) => m.chave !== CHAVE_X).map((m) => (
              <option key={m.chave} value={m.chave}>{m.rotulo}</option>
            ))}
          </select>
        </label>

        <label className="caixa-marcar">
          <input
            type="checkbox"
            checked={retasLoja}
            onChange={(e) => setRetasLoja(e.target.checked)}
          />
          <span>Retas por loja</span>
        </label>

        {foco && (
          <button type="button" className="botao-fraco" onClick={() => setFoco(null)}>
            Limpar destaque
          </button>
        )}
      </div>

      <p className="explica">
        {within
          ? `Cada série perdeu a média da própria loja. O que sobra é a variação DENTRO
             da loja ao longo dos ${meses.length} meses — o nível de cada loja saiu de cena,
             e com ele o gradiente de cor da nuvem.`
          : `As ${tabela.length} observações cruas, todas as ${lojas.length} lojas juntas.
             A cor cresce com o nível da loja, então o gradiente que atravessa a nuvem
             é a componente ENTRE lojas — a que o estimador within remove.`}
      </p>

      <div className="tela-grafico" ref={caixa}>
        <svg
          width={largura}
          height={altura}
          role="img"
          aria-label={`Dispersão de ${my.rotulo} contra ${mx.rotulo}, estimador ${within ? 'within' : 'agrupado'}`}
          onMouseLeave={esconder}
        >
          {marcasY.map((v) => (
            <g key={`gy${v}`}>
              <line
                className="grade"
                x1={MARGEM.esquerda} x2={largura - MARGEM.direita}
                y1={ey(v)} y2={ey(v)}
              />
              <text className="rotulo-eixo" x={MARGEM.esquerda - 8} y={ey(v)} textAnchor="end" dominantBaseline="middle">
                {num(v, casasY)}
              </text>
            </g>
          ))}
          {marcasX.map((v) => (
            <text
              key={`gx${v}`}
              className="rotulo-eixo"
              x={ex(v)} y={altura - MARGEM.baixo + 18}
              textAnchor="middle"
            >
              {num(v, casasX)}
            </text>
          ))}
          <line
            className="eixo"
            x1={MARGEM.esquerda} x2={largura - MARGEM.direita}
            y1={altura - MARGEM.baixo} y2={altura - MARGEM.baixo}
          />

          <text
            className="titulo-eixo"
            x={(MARGEM.esquerda + largura - MARGEM.direita) / 2}
            y={altura - 8}
            textAnchor="middle"
          >
            {mx.rotulo} ({mx.unidade}){within ? ' — desvio da média da loja' : ''}
          </text>
          <text
            className="titulo-eixo"
            transform={`translate(14 ${(MARGEM.cima + altura - MARGEM.baixo) / 2}) rotate(-90)`}
            textAnchor="middle"
          >
            {my.rotulo} ({my.unidade}){within ? ' — desvio' : ''}
          </text>

          {retasLoja && [...retas.porLoja].map(([loja, r]) => (
            <line
              key={`r${loja}`}
              className={`linha-loja degrau-${degrauDaLoja(loja)}${
                foco && foco !== loja ? ' apagado' : ''}${foco === loja ? ' realce' : ''}`}
              x1={ex(r.x0)} y1={ey(r.a + r.b * r.x0)}
              x2={ex(r.x1)} y2={ey(r.a + r.b * r.x1)}
            />
          ))}

          {retas.agrupada && (
            <line
              className="linha-agrupada"
              x1={ex(dx[0])} y1={ey(retas.agrupada.a + retas.agrupada.b * dx[0])}
              x2={ex(dx[1])} y2={ey(retas.agrupada.a + retas.agrupada.b * dx[1])}
            />
          )}

          {ps.map((p) => (
            <g
              key={`${p.loja}-${p.mes_num}`}
              className={`degrau-${degrauDaLoja(p.loja)}${
                foco && foco !== p.loja ? ' apagado' : ''}`}
              onMouseEnter={() => mostrar({
                x: ex(p.x),
                y: ey(p.y),
                conteudo: (
                  <>
                    <strong>{p.loja}</strong>
                    <span className="dica-linha">Mês {p.mes_num} · {eventoDoMes.get(p.mes_num)}</span>
                    <span className="dica-linha">
                      {my.rotulo}: {num(p.yBruto, my.casas)} {my.unidade}
                      {within && <em> ({num(p.y, my.casas)} de desvio)</em>}
                    </span>
                    <span className="dica-linha">
                      {mx.rotulo}: {num(p.xBruto, mx.casas)} {mx.unidade}
                      {within && <em> ({num(p.x, mx.casas)} de desvio)</em>}
                    </span>
                  </>
                ),
              })}
            >
              <Marca className="marca" forma={formaDaLoja(p.loja)} cx={ex(p.x)} cy={ey(p.y)} r={4.5} />
              <Marca className="alvo" forma="circulo" cx={ex(p.x)} cy={ey(p.y)} r={9} />
            </g>
          ))}
        </svg>
        <CaixaDica dica={dica} largura={largura} />
      </div>

      <div className="legenda-lojas">
        <p className="legenda-titulo">
          Lojas, em ordem de efeito fixo — a cor é o nível, a forma desempata
        </p>
        <ul>
          {ordemPorNivel.map((loja) => (
            <li key={loja}>
              <button
                type="button"
                className={`chip-loja${foco === loja ? ' ativo' : ''}`}
                aria-pressed={foco === loja}
                onClick={() => setFoco(foco === loja ? null : loja)}
              >
                <Amostra forma={formaDaLoja(loja)} degrau={degrauDaLoja(loja)} />
                {loja}
              </button>
            </li>
          ))}
        </ul>
        <ul className="legenda-grafico">
          <li>
            <span className="legenda-marca"><Amostra tipo="linha" degrau={2} /></span>
            Mínimos quadrados dentro de cada loja
          </li>
          <li>
            <span className="legenda-marca">
              <svg width="18" height="12" aria-hidden="true">
                <line className="amostra-linha agrupada" x1="1" y1="6" x2="17" y2="6" />
              </svg>
            </span>
            Mínimos quadrados sobre tudo
          </li>
        </ul>
      </div>

      <div className="par-medida">
        <div>
          <span className="medida-rotulo">Inclinação da reta agrupada</span>
          <span className="medida-valor">{num(retas.agrupada?.b, 2)}</span>
        </div>
        <div>
          <span className="medida-rotulo">Média das inclinações por loja</span>
          <span className="medida-valor">{num(inclinacaoMedia, 2)}</span>
        </div>
        <p className="medida-nota">
          Em {my.unidade} por {mx.unidade}. As duas retas são calculadas no navegador
          sobre a tabela em nível, e servem só para tornar visível a diferença de
          inclinação. A elasticidade publicada é estimada em log e está no cartão
          abaixo — não confunda uma com a outra.
        </p>
      </div>

      <details className="tabela-fonte">
        <summary>Ver as {tabela.length} observações como tabela</summary>
        <div className="rolagem">
          <table>
            <thead>
              <tr>
                <th scope="col">Loja</th>
                <th scope="col">Mês</th>
                <th scope="col">Evento</th>
                {metricas.map((m) => (
                  <th key={m.chave} scope="col" className="numero">
                    {m.rotulo} ({m.unidade})
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tabela.map((r) => (
                <tr key={`${r.loja}-${r.mes_num}`}>
                  <th scope="row">{r.loja}</th>
                  <td className="numero">{r.mes_num}</td>
                  <td>{r.evento}</td>
                  {metricas.map((m) => (
                    <td key={m.chave} className="numero">{num(valor(r, m.chave), m.casas)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
