/* LOSO com e sem vazamento de nível, na MESMA régua.
 *
 * As duas leituras ficam lado a lado porque o achado é contraintuitivo: tirar o
 * vazamento AUMENTA a vantagem do sazonal. Ou seja, o vazamento estava subestimando
 * o ganho, não fabricando-o. Publicar só a manchete esconderia isso; publicar só a
 * versão limpa esconderia que a manchete é justa. As duas barras compartilham a
 * escala — em réguas diferentes a comparação seria decorativa. */

import { validacao } from './dados'
import { humanizar, num, pontosPct, pp } from './formato'
import { Amostra } from './grafico'

type Braco = { rotulo: string; baseline: number; sazonal: number; ganho: number; descricao: string }

export default function ValidacaoPainel() {
  const bracos: Braco[] = [
    {
      rotulo: 'Com vazamento de nível',
      baseline: validacao.baseline.mae_pct,
      sazonal: validacao.sazonal.linear.mae_pct,
      ganho: validacao.sazonal.ganho_sobre_baseline_pp,
      descricao: validacao.protocolo.nivel,
    },
    {
      rotulo: 'Sem vazamento de nível',
      baseline: validacao.sem_vazamento.baseline_mae_pct,
      sazonal: validacao.sem_vazamento.sazonal_mae_pct,
      ganho: validacao.sem_vazamento.ganho_sobre_baseline_pp,
      descricao: validacao.sem_vazamento.descricao,
    },
  ]
  const teto = Math.max(...bracos.flatMap((b) => [b.baseline, b.sazonal]))
  const delta = bracos[1].ganho - bracos[0].ganho

  const modelos = [
    { chave: 'sazonal', rotulo: 'Perfil sazonal', bloco: validacao.sazonal },
    { chave: 'elasticidade', rotulo: 'Resposta ao fluxo', bloco: validacao.elasticidade },
  ]

  return (
    <>
      <ul className="legenda-grafico">
        <li>
          <span className="legenda-marca"><Amostra tipo="barra" degrau={3} /></span>
          Baseline — {validacao.baseline.descricao}
        </li>
        <li>
          <span className="legenda-marca">
            <svg width="12" height="12" aria-hidden="true">
              <rect className="amostra-barra serie-secundaria" x="1" y="1" width="10" height="10" rx="2" />
            </svg>
          </span>
          Modelo com perfil sazonal
        </li>
      </ul>

      <div className="grade-bracos">
        {bracos.map((b) => (
          <article className="braco" key={b.rotulo}>
            <h3>{b.rotulo}</h3>
            <ul className="barras barras-erro">
              <li>
                <span className="barra-rotulo">Baseline</span>
                <span className="barra-trilho">
                  <span className="barra degrau-3" style={{ width: `${(b.baseline / teto) * 100}%` }} />
                </span>
                <span className="barra-valor">{pontosPct(b.baseline, 3)}</span>
              </li>
              <li>
                <span className="barra-rotulo">Sazonal</span>
                <span className="barra-trilho">
                  <span className="barra serie-secundaria" style={{ width: `${(b.sazonal / teto) * 100}%` }} />
                </span>
                <span className="barra-valor">{pontosPct(b.sazonal, 3)}</span>
              </li>
            </ul>
            <p className="ganho">
              <span className="ganho-valor">{pp(b.ganho, 3)}</span>
              <span className="ganho-rotulo">de erro a menos que o baseline</span>
            </p>
            <p className="porque">{b.descricao}</p>
          </article>
        ))}
      </div>

      <div className="nota nota-achado">
        <p className="rotulo-bloco">O achado contraintuitivo</p>
        <p className="achado-linha">
          Sem o vazamento, os dois braços erram mais — e o baseline erra mais ainda. A
          vantagem do sazonal vai de{' '}
          <strong>{pp(bracos[0].ganho, 3)}</strong> para{' '}
          <strong>{pp(bracos[1].ganho, 3)}</strong>, um ganho adicional de{' '}
          <strong>{pp(delta, 3)}</strong>. O vazamento estava{' '}
          <em>subestimando</em> a vantagem, não fabricando-a.
        </p>
        <p>{validacao.sem_vazamento.leitura}</p>
      </div>

      <p className="rotulo-bloco">Linear contra gradient boosting, no mesmo protocolo</p>
      <div className="rolagem">
        <table className="tabela-dados">
          <thead>
            <tr>
              <th scope="col">Modelo</th>
              <th scope="col">Estimador</th>
              <th scope="col" className="numero">MAE</th>
              <th scope="col" className="numero">Mediana APE</th>
              <th scope="col" className="numero">P90 APE</th>
              <th scope="col" className="numero">Pior APE</th>
              <th scope="col">Veredito</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row" rowSpan={1}>Baseline</th>
              <td>{validacao.baseline.descricao}</td>
              <td className="numero">{pontosPct(validacao.baseline.mae_pct, 3)}</td>
              <td className="numero">{pontosPct(validacao.baseline.mediana_ape_pct, 3)}</td>
              <td className="numero">{pontosPct(validacao.baseline.p90_ape_pct, 3)}</td>
              <td className="numero">{pontosPct(validacao.baseline.pior_ape_pct, 3)}</td>
              <td>—</td>
            </tr>
            {modelos.flatMap((m) =>
              ([['linear', m.bloco.linear], ['gradient_boosting', m.bloco.gradient_boosting]] as const)
                .map(([nome, e], i) => (
                  <tr key={`${m.chave}-${nome}`}>
                    {i === 0 && <th scope="row" rowSpan={2}>{m.rotulo}</th>}
                    <td>{humanizar(nome)}</td>
                    <td className="numero">{pontosPct(e.mae_pct, 3)}</td>
                    <td className="numero">{pontosPct(e.mediana_ape_pct, 3)}</td>
                    <td className="numero">{pontosPct(e.p90_ape_pct, 3)}</td>
                    <td className="numero">{pontosPct(e.pior_ape_pct, 3)}</td>
                    {i === 0 && <td rowSpan={2}>{m.bloco.veredito}</td>}
                  </tr>
                )),
            )}
          </tbody>
        </table>
      </div>

      <div className="notas">
        <div className="nota">
          <p className="rotulo-bloco">Protocolo</p>
          <dl className="ficha">
            <div><dt>Método</dt><dd>{validacao.protocolo.metodo}</dd></div>
            <div><dt>Folds</dt><dd>{validacao.protocolo.n_folds}</dd></div>
            <div><dt>Métrica</dt><dd>{validacao.protocolo.metrica}</dd></div>
          </dl>
          <p className="porque">{validacao.por_que_gbm_nao_ganha}</p>
        </div>
        <div className="nota nota-alerta">
          <p className="rotulo-bloco">O que esta validação não cobre</p>
          <dl className="ficha">
            {Object.entries(validacao.nao_validavel).map(([chave, texto]) => (
              <div key={chave}>
                <dt>{humanizar(chave)}</dt>
                <dd>{texto}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      <details className="tabela-fonte">
        <summary>Ver o erro do perfil sazonal loja a loja</summary>
        <ul className="barras">
          {Object.entries(validacao.sazonal.linear.mae_pct_por_loja ?? {})
            .sort((a, b) => a[1] - b[1])
            .map(([loja, v]) => {
              const maior = Math.max(...Object.values(validacao.sazonal.linear.mae_pct_por_loja ?? { x: 1 }))
              return (
                <li key={loja}>
                  <span className="barra-rotulo">{loja}</span>
                  <span className="barra-trilho">
                    <span className="barra serie-secundaria" style={{ width: `${(v / maior) * 100}%` }} />
                  </span>
                  <span className="barra-valor">{pontosPct(v, 3)}</span>
                </li>
              )
            })}
        </ul>
        <p className="medida-nota">
          Erro percentual médio de cada loja quando ela é a loja retida — {num(validacao.protocolo.n_folds, 0)} folds,
          um por loja.
        </p>
      </details>
    </>
  )
}
