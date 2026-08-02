/* O ponto, o intervalo, e o valor que a especificação errada produziria.
 *
 * O `com_fe_mes` fica ao lado do estimado — não escondido numa nota — porque é a
 * armadilha desta base: efeito fixo de mês e log(fluxo) medem quase a mesma coisa,
 * e quem empilha os dois publica uma elasticidade inflada sem perceber. Ver os dois
 * na mesma régua é o que torna a ressalva verificável em vez de dita. */

import { useRef } from 'react'
import { elasticidade } from './dados'
import { casasDoPasso, extensao, folga, linear, marcadores, num, pct } from './formato'
import { CaixaDica, Marca, useDica, useLargura } from './grafico'

const MARGEM = { cima: 26, direita: 20, baixo: 34, esquerda: 20 }
const LARGURA_MINIMA = 320

export default function ElasticidadePainel() {
  const caixaIntervalo = useRef<HTMLDivElement>(null)
  const caixaLojas = useRef<HTMLDivElement>(null)
  const li = useLargura(caixaIntervalo, LARGURA_MINIMA)
  const ll = useLargura(caixaLojas, LARGURA_MINIMA)
  const dicaI = useDica()
  const dicaL = useDica()

  const alturaI = 132
  const alturaL = 96

  const dominio = folga(extensao([
    ...elasticidade.ic95,
    ...elasticidade.ic95_cluster_mes,
    elasticidade.elasticidade,
    elasticidade.com_fe_mes,
  ]), 0.16)
  const ex = linear(dominio[0], dominio[1], MARGEM.esquerda, li - MARGEM.direita)
  const marcas = marcadores(dominio[0], dominio[1], 5)
  const casas = Math.max(casasDoPasso(marcas), 2)

  const eixoY = alturaI - MARGEM.baixo
  const lojas = Object.entries(elasticidade.corr_por_loja)
    .sort((a, b) => a[1] - b[1])
  const dominioL = folga(extensao(lojas.map(([, v]) => v)), 0.35)
  const exl = linear(dominioL[0], dominioL[1], MARGEM.esquerda, ll - MARGEM.direita)
  const marcasL = marcadores(dominioL[0], dominioL[1], 4)

  return (
    <>
      <div className="elasticidade-topo">
        <p className="numero-heroi">
          <span className="valor">{num(elasticidade.elasticidade, 4)}</span>
          <span className="unidade">
            % de vendas/m² por % de fluxo, dentro da mesma loja
          </span>
        </p>
        <p className="interpretacao">{elasticidade.interpretacao}</p>
      </div>

      <div className="tela-grafico" ref={caixaIntervalo}>
        <svg
          width={li} height={alturaI}
          role="img"
          aria-label="Elasticidade estimada, intervalos de 95% e o valor com efeito fixo de mês"
          onMouseLeave={dicaI.esconder}
        >
          {marcas.map((v) => (
            <g key={v}>
              <line className="grade" x1={ex(v)} x2={ex(v)} y1={MARGEM.cima - 8} y2={eixoY} />
              <text className="rotulo-eixo" x={ex(v)} y={eixoY + 18} textAnchor="middle">
                {num(v, casas)}
              </text>
            </g>
          ))}

          <rect
            className="faixa-ic faixa-ic-larga"
            x={ex(elasticidade.ic95_cluster_mes[0])}
            y={MARGEM.cima + 4}
            width={Math.max(1, ex(elasticidade.ic95_cluster_mes[1]) - ex(elasticidade.ic95_cluster_mes[0]))}
            height={26}
            rx={4}
            onMouseEnter={() => dicaI.mostrar({
              x: (ex(elasticidade.ic95_cluster_mes[0]) + ex(elasticidade.ic95_cluster_mes[1])) / 2,
              y: MARGEM.cima,
              conteudo: (
                <>
                  <strong>IC 95% — cluster por mês</strong>
                  <span className="dica-linha">
                    {num(elasticidade.ic95_cluster_mes[0], 4)} a {num(elasticidade.ic95_cluster_mes[1], 4)}
                  </span>
                </>
              ),
            })}
          />
          <rect
            className="faixa-ic"
            x={ex(elasticidade.ic95[0])}
            y={MARGEM.cima + 10}
            width={Math.max(1, ex(elasticidade.ic95[1]) - ex(elasticidade.ic95[0]))}
            height={14}
            rx={4}
            onMouseEnter={() => dicaI.mostrar({
              x: (ex(elasticidade.ic95[0]) + ex(elasticidade.ic95[1])) / 2,
              y: MARGEM.cima,
              conteudo: (
                <>
                  <strong>IC 95% — {elasticidade.ic95_metodo}</strong>
                  <span className="dica-linha">
                    {num(elasticidade.ic95[0], 4)} a {num(elasticidade.ic95[1], 4)}
                  </span>
                </>
              ),
            })}
          />

          <g className="degrau-3">
            <Marca className="marca marca-grande" forma="circulo" cx={ex(elasticidade.elasticidade)} cy={MARGEM.cima + 17} r={7} />
          </g>
          <g className="serie-secundaria">
            <Marca className="marca marca-grande" forma="losango" cx={ex(elasticidade.com_fe_mes)} cy={MARGEM.cima + 17} r={7} />
          </g>

          <line className="eixo" x1={MARGEM.esquerda} x2={li - MARGEM.direita} y1={eixoY} y2={eixoY} />
        </svg>
        <CaixaDica dica={dicaI.dica} largura={li} />
      </div>

      <ul className="legenda-grafico">
        <li>
          <span className="legenda-marca">
            <svg width="14" height="14" aria-hidden="true">
              <g className="degrau-3">
                <Marca className="marca" forma="circulo" cx={7} cy={7} r={5} />
              </g>
            </svg>
          </span>
          Estimativa publicada — {num(elasticidade.elasticidade, 4)}
        </li>
        <li>
          <span className="legenda-marca">
            <svg width="14" height="14" aria-hidden="true">
              <g className="serie-secundaria">
                <Marca className="marca" forma="losango" cx={7} cy={7} r={5} />
              </g>
            </svg>
          </span>
          Com efeito fixo de mês — {num(elasticidade.com_fe_mes, 4)}
        </li>
        <li>
          <span className="legenda-marca">
            <svg width="18" height="12" aria-hidden="true">
              <rect className="faixa-ic" x="1" y="4" width="16" height="5" rx="2" />
            </svg>
          </span>
          IC 95% ({elasticidade.ic95_metodo})
        </li>
        <li>
          <span className="legenda-marca">
            <svg width="18" height="12" aria-hidden="true">
              <rect className="faixa-ic faixa-ic-larga" x="1" y="2" width="16" height="9" rx="2" />
            </svg>
          </span>
          IC 95% com cluster por mês
        </li>
      </ul>

      <div className="notas">
        <div className="nota nota-alerta">
          <p className="rotulo-bloco">Não empilhe efeito fixo de mês com log(fluxo)</p>
          <p>{elasticidade.aviso}</p>
          <p className="porque">{elasticidade.por_que_nao_empilhar}</p>
        </div>
        <div className="nota">
          <p className="rotulo-bloco">Ajuste</p>
          <dl className="ficha">
            <div><dt>R²</dt><dd>{pct(elasticidade.r2, 2)}</dd></div>
            <div><dt>Observações</dt><dd>{elasticidade.n_obs}</dd></div>
            <div><dt>Erro-padrão</dt><dd>{elasticidade.ic95_metodo}</dd></div>
          </dl>
          <p className="rotulo-bloco espaco">
            Correlação vendas × fluxo dentro de cada loja
          </p>
          <div className="tela-grafico" ref={caixaLojas}>
            <svg
              width={ll} height={alturaL}
              role="img"
              aria-label="Correlação entre vendas e fluxo dentro de cada loja"
              onMouseLeave={dicaL.esconder}
            >
              {marcasL.map((v) => (
                <g key={v}>
                  <line className="grade" x1={exl(v)} x2={exl(v)} y1={16} y2={alturaL - 30} />
                  <text className="rotulo-eixo" x={exl(v)} y={alturaL - 12} textAnchor="middle">
                    {num(v, 2)}
                  </text>
                </g>
              ))}
              <line className="eixo" x1={MARGEM.esquerda} x2={ll - MARGEM.direita} y1={alturaL - 30} y2={alturaL - 30} />
              {lojas.map(([loja, v], i) => (
                <g
                  key={loja}
                  className="degrau-3"
                  onMouseEnter={() => dicaL.mostrar({
                    x: exl(v),
                    y: 18,
                    conteudo: (
                      <>
                        <strong>{loja}</strong>
                        <span className="dica-linha">Correlação {num(v, 4)}</span>
                      </>
                    ),
                  })}
                >
                  <Marca className="marca" forma="circulo" cx={exl(v)} cy={38 + (i % 2) * 14} r={5} />
                  <Marca className="alvo" forma="circulo" cx={exl(v)} cy={38 + (i % 2) * 14} r={10} />
                </g>
              ))}
            </svg>
            <CaixaDica dica={dicaL.dica} largura={ll} />
          </div>
          <p className="medida-nota">
            Uma marca por loja, {lojas.length} no total. Passe o cursor para o nome. A
            relação não é média entre lojas — ela existe em cada uma delas.
          </p>
        </div>
      </div>
    </>
  )
}
