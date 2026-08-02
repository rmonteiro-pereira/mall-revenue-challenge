/* Multiplicador por mês, e o confundimento dito na cara.
 *
 * A base do gráfico divergente é a média geométrica dos próprios multiplicadores —
 * não o literal 1. Cai no mesmo lugar e chega lá por medição, que é a regra da casa. */

import { useMemo, useRef } from 'react'
import { baseGeometrica, eventoDoMes, lojas, meses, ordemPorNivel, sazonal } from './dados'
import { comSinal, extensao, folga, linear, marcadores, num, pct } from './formato'
import { CaixaDica, useDica, useLargura } from './grafico'

const MARGEM = { cima: 22, direita: 14, baixo: 52, esquerda: 56 }
const LARGURA_MINIMA = 420

export default function SazonalPainel() {
  const caixa = useRef<HTMLDivElement>(null)
  const largura = useLargura(caixa, LARGURA_MINIMA)
  const altura = Math.round(Math.min(360, Math.max(260, largura * 0.4)))
  const { dica, mostrar, esconder } = useDica()

  const serie = useMemo(
    () => meses.map((m) => ({ mes: m, valor: sazonal.multiplicadores[String(m)] })),
    [],
  )
  const base = useMemo(() => baseGeometrica(serie.map((s) => s.valor)), [serie])

  const dy = folga(extensao([...serie.map((s) => s.valor), base]), 0.12)
  const ey = linear(dy[0], dy[1], altura - MARGEM.baixo, MARGEM.cima)
  const marcasY = marcadores(dy[0], dy[1], 5)

  const faixa = (largura - MARGEM.esquerda - MARGEM.direita) / serie.length
  const larguraBarra = Math.max(6, faixa * 0.62)

  const ultimoAbaixo = serie[serie.length - 1].valor < base
  const primeiroAbaixo = serie[0].valor < base
  const ancoraBase: { x: number; ancora: 'start' | 'end'; acima: boolean } = ultimoAbaixo
    ? { x: largura - MARGEM.direita, ancora: 'end', acima: true }
    : { x: MARGEM.esquerda + 4, ancora: 'start', acima: primeiroAbaixo }

  const eventosDistintos = new Set(
    meses.map((m) => eventoDoMes.get(m)).filter(Boolean),
  ).size

  const efeitosOrdenados = useMemo(
    () => [...ordemPorNivel].reverse().map((l) => ({ loja: l, efeito: sazonal.efeitos_loja[l] })),
    [],
  )
  const maiorEfeito = Math.max(...efeitosOrdenados.map((e) => Math.abs(e.efeito)))

  return (
    <>
      <div className="tela-grafico" ref={caixa}>
        <svg
          width={largura}
          height={altura}
          role="img"
          aria-label={`Multiplicador sazonal de cada um dos ${serie.length} meses`}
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

          {serie.map((s, i) => {
            const cx = MARGEM.esquerda + faixa * (i + 0.5)
            const acima = s.valor >= base
            const y = ey(Math.max(s.valor, base))
            const h = Math.abs(ey(s.valor) - ey(base))
            return (
              <g
                key={s.mes}
                onMouseEnter={() => mostrar({
                  x: cx,
                  y: Math.min(y, ey(base)) - 6,
                  conteudo: (
                    <>
                      <strong>Mês {s.mes}</strong>
                      <span className="dica-linha">{eventoDoMes.get(s.mes)}</span>
                      <span className="dica-linha">
                        Multiplicador {num(s.valor, 4)} · {comSinal((s.valor / base - 1) * 100, 1)}% ante a base
                      </span>
                    </>
                  ),
                })}
              >
                <rect
                  className={`barra-svg ${acima ? 'positivo' : 'negativo'}`}
                  x={cx - larguraBarra / 2}
                  y={y}
                  width={larguraBarra}
                  height={Math.max(h, 1)}
                  rx={3}
                />
                <rect
                  className="alvo"
                  x={cx - faixa / 2} y={MARGEM.cima}
                  width={faixa} height={altura - MARGEM.baixo - MARGEM.cima}
                />
                <text className="rotulo-eixo" x={cx} y={altura - MARGEM.baixo + 18} textAnchor="middle">
                  {s.mes}
                </text>
              </g>
            )
          })}

          <line
            className="linha-base"
            x1={MARGEM.esquerda} x2={largura - MARGEM.direita}
            y1={ey(base)} y2={ey(base)}
          />
          {/* O rótulo da base escolhe o canto pelo DADO: encosta na ponta cujo mês
              está abaixo da base, onde o espaço acima da linha está livre. Fixá-lo à
              direita fazia dezembro — a barra mais alta do ano — passar por cima. */}
          <text
            className="rotulo-base"
            x={ancoraBase.x}
            y={ey(base) + (ancoraBase.acima ? -6 : 14)}
            textAnchor={ancoraBase.ancora}
          >
            base {num(base, 3)}
          </text>
          <text className="titulo-eixo" x={(MARGEM.esquerda + largura - MARGEM.direita) / 2} y={altura - 10} textAnchor="middle">
            Mês (número, como vem da base)
          </text>
        </svg>
        <CaixaDica dica={dica} largura={largura} />
      </div>

      <ul className="legenda-grafico">
        <li>
          <span className="legenda-marca">
            <svg width="12" height="12" aria-hidden="true">
              <rect className="amostra-barra positivo" x="1" y="1" width="10" height="10" rx="2" />
            </svg>
          </span>
          Mês acima da base — multiplica as vendas para cima
        </li>
        <li>
          <span className="legenda-marca">
            <svg width="12" height="12" aria-hidden="true">
              <rect className="amostra-barra negativo" x="1" y="1" width="10" height="10" rx="2" />
            </svg>
          </span>
          Mês abaixo da base
        </li>
      </ul>

      <p className="medida-nota">
        A base é a média geométrica dos {serie.length} multiplicadores do próprio
        modelo — {num(base, 4)}. {sazonal.unidade}.
      </p>

      <div className="notas">
        <div className="nota nota-alerta">
          <p className="rotulo-bloco">Confundimento: mês e evento são a mesma coluna</p>
          <p>
            São {meses.length} meses e {eventosDistintos} eventos distintos — exatamente
            um por mês. Nenhum modelo ajustado sobre este ano consegue dizer se novembro
            é forte por ser novembro ou por ter Black Friday: as duas variáveis carregam
            a mesma informação. O multiplicador abaixo é do MÊS; ler qualquer um deles
            como efeito do evento é uma inferência que estes dados não sustentam.
          </p>
          <ul className="calendario">
            {meses.map((m) => (
              <li key={m}>
                <span className="calendario-mes">{m}</span>
                <span className="calendario-evento">{eventoDoMes.get(m)}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="nota">
          <p className="rotulo-bloco">O modelo</p>
          <dl className="ficha">
            <div><dt>Especificação</dt><dd><code>{sazonal.formula}</code></dd></div>
            <div><dt>R² dentro da amostra</dt><dd>{pct(sazonal.r2_in_sample, 2)}</dd></div>
            <div><dt>Observações</dt><dd>{sazonal.n_obs}</dd></div>
            <div><dt>Parâmetros</dt><dd>{sazonal.n_parametros}</dd></div>
          </dl>
          <p className="porque">
            {sazonal.n_parametros} parâmetros para {sazonal.n_obs} observações. O R²
            dentro da amostra não é evidência de nada — a evidência está na validação
            fora da loja, mais abaixo.
          </p>
        </div>
      </div>

      <details className="tabela-fonte">
        <summary>Ver os efeitos fixos das {lojas.length} lojas</summary>
        <ul className="barras barras-divergentes">
          {efeitosOrdenados.map((e) => (
            <li key={e.loja}>
              <span className="barra-rotulo">{e.loja}</span>
              <span className="barra-trilho">
                <span className="marca-zero" />
                <span
                  className={`barra ${e.efeito >= 0 ? 'positivo' : 'negativo'}`}
                  style={
                    e.efeito >= 0
                      ? { left: '50%', width: `${(e.efeito / maiorEfeito) * 50}%` }
                      : { right: '50%', width: `${(-e.efeito / maiorEfeito) * 50}%` }
                  }
                />
              </span>
              <span className="barra-valor">{comSinal(e.efeito, 4)}</span>
            </li>
          ))}
        </ul>
        <p className="medida-nota">
          Em {sazonal.unidade.split(';')[0]}. É esta ordem que a rampa de cor da
          dispersão usa: a cor codifica o nível da loja, e a forma da marca desempata
          as lojas que dividem um degrau.
        </p>
      </details>
    </>
  )
}
