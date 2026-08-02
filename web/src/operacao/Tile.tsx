/* O cromo repetido. É a repetição — mesma borda, mesmo raio, mesmo respiro, título
 * curto no alto à esquerda — que faz uma grade ler como painel em vez de como página.
 * Texto aqui rotula; não explica. A explicação longa, quando existe, vai para o
 * `<details>` do rodapé do tile. */

import type { ReactNode } from 'react'

export default function Tile({
  titulo, sub, meta, classe, rola = false, rodape, children,
}: {
  titulo: string
  sub?: string
  meta?: ReactNode
  classe?: string
  rola?: boolean
  rodape?: ReactNode
  children: ReactNode
}) {
  return (
    <section className={`tile${classe ? ` ${classe}` : ''}`}>
      <header className="tile-cabeca">
        <h3>{titulo}</h3>
        {sub && <p className="tile-sub">{sub}</p>}
        {meta && <p className="tile-meta">{meta}</p>}
      </header>
      <div className={`tile-corpo${rola ? ' rola' : ''}`}>{children}</div>
      {rodape && <p className="tile-rodape">{rodape}</p>}
    </section>
  )
}
