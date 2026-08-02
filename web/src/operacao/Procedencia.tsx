/* Procedência: qual arquivo, qual hash, quando.
 *
 * O sha256 do arquivo de origem é RECOMPUTADO pelo gerador e comparado com o que o
 * manifesto afirma. Publicar o hash que o arquivo diz de si mesmo não prova nada;
 * recomputar transforma a linha de procedência de declaração em medição — que é a
 * regra do projeto inteiro, aplicada à própria procedência. */

import { procedencia } from './dados'
import { Inline } from '../Markdown'

function Curto({ hash }: { hash: string | null }) {
  if (!hash) return <>—</>
  return <span title={hash}>{hash.slice(0, 16)}…</span>
}

export default function Procedencia() {
  return (
    <>
      <dl className="op-ficha">
        <div>
          <dt>rótulo</dt>
          <dd>{procedencia.rotulo ?? '—'}</dd>
        </div>
        <div>
          <dt>arquivo de origem</dt>
          <dd className="mono">{procedencia.origem ?? '—'}</dd>
        </div>
        <div>
          <dt>sha256 declarado</dt>
          <dd className="mono"><Curto hash={procedencia.sha256_declarado} /></dd>
        </div>
        <div>
          <dt>sha256 recomputado</dt>
          <dd className="mono">
            <Curto hash={procedencia.sha256_conferido} />{' '}
            <span className={procedencia.sha256_confere ? 'confere' : 'diverge'}>
              {procedencia.sha256_confere ? '✔ confere' : '✕ diverge'}
            </span>
          </dd>
        </div>
        <div>
          <dt>gerado em</dt>
          <dd>{procedencia.gerado_em ?? '—'}</dd>
        </div>
        <div>
          <dt>manifesto</dt>
          <dd className="mono">{procedencia.manifesto}</dd>
        </div>
      </dl>

      <p className="dic-nota" style={{ marginTop: '8px' }}>
        Hash de cada tabela publicada — é o que permite dizer que o número na tela saiu
        <em> destes</em> arquivos e não de uma regeneração posterior:
      </p>
      <dl className="op-ficha">
        {procedencia.processados.map((f) => (
          <div key={f.caminho}>
            <dt className="mono">{f.caminho.split('/').pop()}</dt>
            <dd className="mono">
              <Curto hash={f.sha256 ?? null} />
              {f.linhas != null && <> · {f.linhas} linhas</>}
              {f.bytes != null && <> · {f.bytes} B</>}
            </dd>
          </div>
        ))}
      </dl>

      {procedencia.nota && <p className="dic-nota"><Inline texto={procedencia.nota} /></p>}
    </>
  )
}
