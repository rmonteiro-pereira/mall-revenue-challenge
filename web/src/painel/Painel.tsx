/* A casca do painel: fonte anunciada, resumo antes do detalhe, seções operáveis.
 *
 * A ordem é de dashboard e não de relatório — quem abre isto escaneia, não lê de
 * cima a baixo. Os quatro números que decidem alguma coisa ficam acima da dobra; o
 * caminho até cada um deles fica na seção correspondente, a um clique de âncora. */

import { useEffect, useState, type ReactNode } from 'react'
import { Inline } from '../Markdown'
import {
  aluguel, dados, elasticidade, fonte, lojas, meses, tabela, validacao,
} from './dados'
import type { ParCorrelacao } from './tipos'
import { num, pontosPct, pp } from './formato'
import Dispersao from './Dispersao'
import Pca from './Pca'
import SazonalPainel from './Sazonal'
import Ranking from './Ranking'
import ElasticidadePainel from './Elasticidade'
import Aluguel from './Aluguel'
import ValidacaoPainel from './Validacao'

type Tema = 'auto' | 'light' | 'dark'
const CICLO: Tema[] = ['auto', 'light', 'dark']
const NOME_TEMA: Record<Tema, string> = { auto: 'Sistema', light: 'Claro', dark: 'Escuro' }

const SECOES = [
  { id: 'dispersao', rotulo: 'Dispersão' },
  { id: 'elasticidade', rotulo: 'Elasticidade' },
  { id: 'pca', rotulo: 'PCA' },
  { id: 'sazonalidade', rotulo: 'Sazonalidade' },
  { id: 'ranking', rotulo: 'Ranking' },
  { id: 'aluguel', rotulo: 'Aluguel' },
  { id: 'validacao', rotulo: 'Validação' },
]

function Secao({
  id, indice, titulo, resumo, children,
}: {
  id: string
  indice: number
  titulo: string
  resumo: ReactNode
  children: ReactNode
}) {
  return (
    <section id={id} className="secao">
      <header className="secao-cabeca">
        <span className="secao-indice">{String(indice).padStart(2, '0')}</span>
        <div>
          <h2>{titulo}</h2>
          <p>{resumo}</p>
        </div>
      </header>
      <div className="secao-corpo">{children}</div>
    </section>
  )
}

function Ficha({ rotulo, valor, apoio }: { rotulo: string; valor: ReactNode; apoio: ReactNode }) {
  return (
    <article className="ficha-resumo">
      <p className="ficha-rotulo">{rotulo}</p>
      <p className="ficha-valor">{valor}</p>
      <p className="ficha-apoio">{apoio}</p>
    </article>
  )
}

export default function Painel() {
  const [tema, setTema] = useState<Tema>(() => {
    const atual = document.documentElement.dataset.theme
    return atual === 'light' || atual === 'dark' ? atual : 'auto'
  })

  useEffect(() => {
    if (tema === 'auto') delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = tema
  }, [tema])

  const parAluguel = Object.entries(aluguel.correlacoes)
    .find((e): e is [string, ParCorrelacao] =>
      typeof e[1] !== 'string' && e[0].includes('aluguel'))

  return (
    <div className="painel">
      {/* A fonte é a primeira coisa da página, não um rodapé. Quem lê um número
          sintético achando que é do empregador foi enganado pela interface — este
          bloco é a proteção contra isso, e ele grita quando precisa gritar. */}
      <div className={`faixa-fonte${fonte.sintetico ? ' faixa-fonte-sintetica' : ''}`}>
        <div className="faixa-fonte-interno">
          <span className="selo" aria-hidden="true">
            {fonte.sintetico ? (
              <svg viewBox="0 0 24 24" width="20" height="20">
                <path d="M12 3.2 22 20.5H2Z" fill="none" strokeWidth="2" strokeLinejoin="round" />
                <path d="M12 9.5v5" strokeWidth="2" strokeLinecap="round" />
                <circle cx="12" cy="17.6" r="1.2" strokeWidth="0" fill="currentColor" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" width="20" height="20">
                <circle cx="12" cy="12" r="9" fill="none" strokeWidth="2" />
                <path d="m7.5 12.3 3.1 3.1 6-6.3" fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            )}
          </span>
          <div>
            <p className="faixa-fonte-titulo">
              {fonte.sintetico
                ? 'Estes números são do substituto sintético'
                : 'Estes números são da base do empregador'}
              <span className="etiqueta-fonte">fonte: {fonte.rotulo}</span>
            </p>
            <p className="faixa-fonte-texto"><Inline texto={fonte.descricao} /></p>
          </div>
        </div>
      </div>

      <header className="topo">
        <div className="topo-interno">
          <div>
            <p className="sobrescrito">Receita de shopping center · {lojas.length} lojas × {meses.length} meses</p>
            <h1>O que move as vendas por m²</h1>
            <p className="subtitulo">
              {tabela.length} observações, {SECOES.length} perguntas, e a medição atrás de cada
              afirmação. Nenhum número desta tela foi digitado: todos vêm do JSON que
              o pipeline gera — <code>{dados.gerado_por}</code>.
            </p>
          </div>
          <button
            type="button"
            className="botao-tema"
            onClick={() => setTema(CICLO[(CICLO.indexOf(tema) + 1) % CICLO.length])}
            aria-label={`Tema: ${NOME_TEMA[tema]}. Clique para alternar.`}
          >
            <span className="botao-tema-rotulo">Tema</span>
            <span className="botao-tema-valor">{NOME_TEMA[tema]}</span>
          </button>
        </div>

        <div className="resumo">
          <Ficha
            rotulo="Elasticidade fluxo → vendas"
            valor={num(elasticidade.elasticidade, 3)}
            apoio={`IC 95% de ${num(elasticidade.ic95[0], 3)} a ${num(elasticidade.ic95[1], 3)} · dentro da mesma loja`}
          />
          <Ficha
            rotulo="Erro do modelo sazonal"
            valor={pontosPct(validacao.sazonal.linear.mae_pct, 2)}
            apoio={`${validacao.protocolo.metrica}, ${validacao.protocolo.metodo}`}
          />
          <Ficha
            rotulo="Ganho sobre o baseline"
            valor={pp(validacao.sazonal.ganho_sobre_baseline_pp, 2)}
            apoio={`sem vazamento de nível o ganho sobe para ${pp(validacao.sem_vazamento.ganho_sobre_baseline_pp, 2)}`}
          />
          {parAluguel && (
            <Ficha
              rotulo="Correlação vendas × aluguel"
              valor={
                <>
                  {num(parAluguel[1].agrupada, 3)}
                  <span className="seta" aria-label="cai para"> → </span>
                  {num(parAluguel[1].within_demeanado, 3)}
                </>
              }
              apoio="agrupada → within. O que sobra é seleção de loja, não alavanca."
            />
          )}
        </div>
      </header>

      <nav className="navegacao" aria-label="Seções do painel">
        <ul>
          {SECOES.map((s) => (
            <li key={s.id}><a href={`#${s.id}`}>{s.rotulo}</a></li>
          ))}
        </ul>
      </nav>

      <main>
        <Secao
          id="dispersao"
          indice={1}
          titulo="Fluxo e vendas, dois estimadores"
          resumo="Troque o estimador e veja a mesma nuvem responder outra pergunta. É o paradoxo de Simpson, e é o motivo de todo o resto do painel existir."
        >
          <Dispersao />
        </Secao>

        <Secao
          id="elasticidade"
          indice={2}
          titulo="Quanto de venda cada ponto de fluxo traz"
          resumo="A estimativa, o intervalo, e o número que a especificação errada produziria."
        >
          <ElasticidadePainel />
        </Secao>

        <Secao
          id="pca"
          indice={3}
          titulo="Componentes principais, três escalas"
          resumo="A mesma decomposição sobre três centragens. As cargas mudam porque as perguntas mudam — e a carga do aluguel é onde isso fica visível."
        >
          <Pca />
        </Secao>

        <Secao
          id="sazonalidade"
          indice={4}
          titulo="O perfil do ano"
          resumo="Multiplicador de cada mês, e o confundimento que impede lê-lo como efeito de evento."
        >
          <SazonalPainel />
        </Secao>

        <Secao
          id="ranking"
          indice={5}
          titulo="Ranking de lojas"
          resumo="Escolha a métrica e o recorte de mês. O traço na barra é a média do shopping."
        >
          <Ranking />
        </Secao>

        <Secao
          id="aluguel"
          indice={6}
          titulo="Por que o aluguel não é alavanca"
          resumo={aluguel.resposta}
        >
          <Aluguel />
        </Secao>

        <Secao
          id="validacao"
          indice={7}
          titulo="Validação fora da loja"
          resumo="Baseline contra sazonal, com e sem vazamento de nível, na mesma régua."
        >
          <ValidacaoPainel />
        </Secao>
      </main>

      <footer className="rodape">
        <p>
          Gerado por <code>{dados.gerado_por}</code>. Fonte: <strong>{fonte.rotulo}</strong>.
          Sem CDN, sem fonte remota, sem chamada de rede — a página desenha o que está
          no bundle.
        </p>
      </footer>
    </div>
  )
}
