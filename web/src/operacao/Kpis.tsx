/* Faixa de KPI: número grande, rótulo curto, e o TOTAL ao lado do filtrado.
 *
 * Mostrar só o valor filtrado esconde o efeito da seleção — o usuário vê 1.847 e não
 * tem contra o que comparar. Mostrar os dois lado a lado é o que transforma o clique
 * em informação: "vendas/m² 2.410 · shopping 2.410" vira "1.847 · shopping 2.410" e a
 * diferença é a resposta.
 *
 * Quando a agregação escolhida é ilegal para a métrica, o cartão não mostra número: ele
 * mostra a recusa. A razão vem de `_SEM_SOMA`, em `src/agent/tools.py` — o mesmo texto
 * que o agente devolve quando alguém pede a soma. Um dashboard que somasse a razão
 * calada seria a mesma falha que o guardrail existe para pegar, em outra camada. */

import { agregar, metricas, tabela } from './dados'
import type { Estado } from './filtro'
import { num } from '../painel/formato'
import type { Linha, Metrica } from './tipos'

function Cartao({
  metrica, selecionadas, agregacao, destacada,
}: {
  metrica: Metrica
  selecionadas: Linha[]
  agregacao: string
  destacada: boolean
}) {
  const barrada = metrica.proibida?.operacao === agregacao
  const filtrado = barrada ? Number.NaN : agregar(selecionadas, metrica.chave, agregacao)
  const total = barrada ? Number.NaN : agregar(tabela, metrica.chave, agregacao)
  const mudou = Number.isFinite(filtrado) && Number.isFinite(total)
    && Math.abs(filtrado - total) > Number.EPSILON

  return (
    <article className="kpi">
      <p className="kpi-rotulo" title={metrica.rotulo}>
        {destacada ? '▸ ' : ''}{metrica.chave}
      </p>
      {barrada ? (
        <>
          <p className="kpi-bloqueado">operação proibida</p>
          <p className="kpi-apoio" title={metrica.proibida!.razao}>
            {metrica.proibida!.operacao} não tem significado aqui
          </p>
        </>
      ) : (
        <>
          <p className={`kpi-valor${mudou ? ' filtrado' : ''}`}>
            {num(filtrado, metrica.casas)}
          </p>
          <p className="kpi-apoio">
            shopping {num(total, metrica.casas)} · {metrica.unidade}
          </p>
        </>
      )}
    </article>
  )
}

export default function Kpis({
  estado, selecionadas,
}: {
  estado: Estado
  selecionadas: Linha[]
}) {
  return (
    <div className="op-kpis">
      <article className="kpi">
        <p className="kpi-rotulo">Observações</p>
        <p className={`kpi-valor${selecionadas.length !== tabela.length ? ' filtrado' : ''}`}>
          {selecionadas.length}
        </p>
        <p className="kpi-apoio">
          de {tabela.length} · {new Set(selecionadas.map((l) => l.loja)).size} lojas
          × {new Set(selecionadas.map((l) => l.mes_num)).size} meses
        </p>
      </article>
      {metricas.map((m) => (
        <Cartao
          key={m.chave}
          metrica={m}
          selecionadas={selecionadas}
          agregacao={estado.agregacao}
          destacada={m.chave === estado.metrica}
        />
      ))}
    </div>
  )
}
