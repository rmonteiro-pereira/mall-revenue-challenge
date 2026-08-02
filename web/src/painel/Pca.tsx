/* Três escalas, lado a lado, com o MESMO domínio de barra.
 *
 * Alternar entre elas esconderia o achado; comparadas na mesma régua, a carga do
 * aluguel no PC1 despenca de uma escala para a outra e o leitor vê por que existem
 * três. A terceira não está aqui por capricho: as duas primeiras respondem perguntas
 * diferentes, e sem a escala preservada a magnitude fica irrecuperável. */

import { metricaPor, pca } from './dados'
import { num, pct } from './formato'

export default function Pca() {
  /* Régua compartilhada: comparar barras em escalas próprias seria comparar nada. */
  const maiorCarga = Math.max(
    ...pca.escalas.flatMap((e) => Object.values(e.cargas_pc1).map(Math.abs)),
  )

  return (
    <>
      <div className="grade-escalas">
        {pca.escalas.map((e) => {
          const total = e.var_explicada.reduce((s, v) => s + v, 0)
          return (
            <article className="escala" key={e.chave}>
              <header>
                <h3>{e.rotulo}</h3>
                <p className="destaque-numero">
                  <span className="valor">{pct(e.var_explicada[0])}</span>
                  <span className="unidade">da variância no PC1</span>
                </p>
              </header>

              <div
                className="pilha-variancia"
                role="img"
                aria-label={e.var_explicada
                  .map((v, i) => `PC${i + 1} ${pct(v)}`)
                  .join(', ')}
              >
                {e.var_explicada.map((v, i) => (
                  <span
                    key={i}
                    className={`fatia degrau-${Math.max(0, 4 - i * 2)}`}
                    style={{ width: `${(v / total) * 100}%` }}
                  />
                ))}
              </div>
              <p className="legenda-pilha">
                {e.var_explicada.map((v, i) => (
                  <span key={i}>
                    <span className={`ponto-legenda degrau-${Math.max(0, 4 - i * 2)}`} />
                    PC{i + 1} {pct(v)}
                  </span>
                ))}
              </p>

              <p className="rotulo-bloco">Cargas do PC1</p>
              <ul className="barras">
                {Object.entries(e.cargas_pc1).map(([chave, carga]) => (
                  <li key={chave}>
                    <span className="barra-rotulo">{metricaPor(chave).rotulo}</span>
                    <span className="barra-trilho">
                      <span
                        className="barra degrau-3"
                        style={{ width: `${(Math.abs(carga) / maiorCarga) * 100}%` }}
                      />
                    </span>
                    <span className="barra-valor">{num(carga, 3)}</span>
                  </li>
                ))}
              </ul>

              <p className="porque">{e.porque}</p>
              <p className="leitura">{e.leitura}</p>
            </article>
          )
        })}
      </div>

      <div className="notas">
        <div className="nota">
          <p className="rotulo-bloco">Por que duas leituras</p>
          <p>{pca.por_que_dois}</p>
        </div>
        <div className="nota nota-alerta">
          <p className="rotulo-bloco">Ressalva</p>
          <p>{pca.aviso}</p>
        </div>
      </div>
    </>
  )
}
