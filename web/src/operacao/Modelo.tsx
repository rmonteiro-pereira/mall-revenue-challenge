/* Modelo dimensional: fato, dimensões, grão declarado, chaves e cardinalidade.
 *
 * O grão é a primeira linha de cada bloco de propósito — "uma linha por loja-mês" é a
 * frase que decide se uma medida pode ser somada, e um modelo sem ela é um desenho de
 * caixas. Os números (linhas, valores distintos por coluna) foram medidos nos CSVs, e
 * o esquema esperado foi lido de `src/pipeline/__init__.py`: a linha "esquema confere"
 * compara o arquivo com o contrato, ela não repete o contrato. */

import { modelo } from './dados'
import { Inline } from '../Markdown'

export default function Modelo() {
  return (
    <>
      {modelo.tabelas.map((t) => (
        <div key={t.arquivo} className="dic-metrica">
          <div className="dic-cabeca">
            <span className="dic-chave">{t.arquivo.split('/').pop()}</span>
            <span className="op-selo">{t.papel}</span>
            <span className="dic-unidade">
              {t.linhas} linhas · chave ({t.chave.join(', ')})
            </span>
            <span className={t.esquema_confere ? 'marca-ok' : 'marca-nao'}
                  title={`esquema contratual: ${t.esquema_contratual.join(', ')}`}>
              {t.esquema_confere ? '✔ esquema confere' : '✕ esquema diverge'}
            </span>
          </div>
          <p className="dic-def">Grão: <strong>{t.grao}</strong></p>
          <div className="dic-ops">
            {t.colunas.map((c) => (
              <span key={c.nome} className="op-selo"
                    title={`${c.tipo} · ${c.papel} · ${c.distintos} valores distintos`}>
                {c.nome}
                <span style={{ opacity: 0.6 }}> ·{c.distintos}</span>
              </span>
            ))}
          </div>
        </div>
      ))}

      <div className="dic-metrica">
        <div className="dic-cabeca">
          <span className="dic-chave">relações</span>
        </div>
        {modelo.relacoes.map((r) => (
          <p key={`${r.de}-${r.para}`} className="dic-def">
            <strong>{r.de}</strong> <span className="dic-unidade">{r.cardinalidade}</span>{' '}
            <strong>{r.para}</strong> por <code>{r.chave}</code>, filtro {r.direcao}.{' '}
            <span className="dic-unidade">{r.nota}</span>
          </p>
        ))}
      </div>

      <div className="dic-metrica">
        <div className="dic-cabeca">
          <span className="dic-chave">{modelo.dimensao_degenerada.nome}</span>
          <span className="op-selo proibido">dim_evento não existe</span>
          <span className="dic-unidade">{modelo.dimensao_degenerada.mora_em}</span>
        </div>
        <p className="dic-nota"><Inline texto={modelo.dimensao_degenerada.porque} /></p>
      </div>

      <p className="dic-nota">
        Esquema esperado lido de <Inline texto={modelo.origem_do_esquema} />.
      </p>
    </>
  )
}
