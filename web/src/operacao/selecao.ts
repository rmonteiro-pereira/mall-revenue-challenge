/* O que está selecionado, e — mais importante — o que cada visual deve mostrar.
 *
 * A regra que dá a sensação de Power BI não é "clicar filtra". É que um visual **não
 * se filtra pela própria dimensão**: ele realça. Clicar numa loja no ranking não pode
 * deixar o ranking com uma barra só, senão o usuário perde a régua contra a qual a
 * loja escolhida faz sentido. O ranking continua com as dez barras, as outras nove
 * esmaecem, e o resto da tela — que NÃO tem loja como dimensão própria — filtra de
 * verdade.
 *
 * Daí os três recortes: um por dimensão que um visual pode possuir, mais o cruzamento
 * completo para os cartões e para a tabela. */

import { mesesDoEvento, tabela } from './dados'
import type { Estado } from './filtro'
import type { Linha } from './tipos'

export type Recorte = {
  /** `null` = sem restrição nesta dimensão. */
  lojasAtivas: Set<string> | null
  mesesAtivos: Set<number> | null
  /** Cruzamento completo: é o que os KPIs e a tabela usam. */
  selecionadas: Linha[]
  /** Filtro aplicado MENOS a dimensão mês — para o visual que tem mês no eixo. */
  semMes: Linha[]
  /** Filtro aplicado MENOS a dimensão loja — para os visuais por loja. */
  semLoja: Linha[]
  todas: Linha[]
}

export function recortar(estado: Estado): Recorte {
  const lojasAtivas = estado.lojas.length ? new Set(estado.lojas) : null

  /* Mês e evento são a MESMA dimensão nesta base — 12 eventos para 12 meses. Duas
   * fatias sobre a mesma dimensão se cruzam por interseção, como duas fatias do Power
   * BI sobre a mesma coluna: selecionar "Natal" e "Março" ao mesmo tempo não devolve
   * nada, e devolver nada é a resposta certa. */
  const deEvento = estado.eventos.length
    ? new Set(estado.eventos.flatMap((e) => mesesDoEvento.get(e) ?? []))
    : null
  const deMes = estado.meses.length ? new Set(estado.meses) : null
  const mesesAtivos =
    deMes && deEvento
      ? new Set([...deMes].filter((m) => deEvento.has(m)))
      : (deMes ?? deEvento)

  const naLoja = (l: Linha) => !lojasAtivas || lojasAtivas.has(l.loja)
  const noMes = (l: Linha) => !mesesAtivos || mesesAtivos.has(l.mes_num)

  return {
    lojasAtivas,
    mesesAtivos,
    selecionadas: tabela.filter((l) => naLoja(l) && noMes(l)),
    semMes: tabela.filter(naLoja),
    semLoja: tabela.filter(noMes),
    todas: tabela,
  }
}

export function dentro(r: Recorte, linha: Linha): boolean {
  return (
    (!r.lojasAtivas || r.lojasAtivas.has(linha.loja)) &&
    (!r.mesesAtivos || r.mesesAtivos.has(linha.mes_num))
  )
}
