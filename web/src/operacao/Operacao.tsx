/* A casca do painel de operação.
 *
 * Ordem: fonte anunciada, título, fatias à esquerda, faixa do que está filtrado, faixa
 * de KPI, grade de visuais. O grosso do valor cabe numa tela de 1440×900 sem rolar; a
 * rolagem existe para o DETALHE — tabela das 120 linhas, linhagem, modelo dimensional,
 * qualidade, dicionário semântico e o placar do contrato.
 *
 * Sem numeração de seção e sem sobrescrito de capítulo: dashboard não tem capítulo.
 * O texto aqui rotula; quem argumenta é a outra tela. */

import { useEffect, useMemo, useState } from 'react'
import { Inline } from '../Markdown'
import { dados, fonte, lojas, meses, metricaPor, tabela } from './dados'
import { temFiltro, useEstado } from './filtro'
import { recortar } from './selecao'
import Slicer from './Slicer'
import Kpis from './Kpis'
import Tile from './Tile'
import SerieMensal from './SerieMensal'
import RankingLojas from './RankingLojas'
import Matriz from './Matriz'
import Distribuicao from './Distribuicao'
import Tabela from './Tabela'
import Linhagem from './Linhagem'
import Modelo from './Modelo'
import Qualidade from './Qualidade'
import Dicionario from './Dicionario'
import Contrato from './Contrato'
import Procedencia from './Procedencia'

type Tema = 'auto' | 'light' | 'dark'
const CICLO: Tema[] = ['auto', 'light', 'dark']
const NOME_TEMA: Record<Tema, string> = { auto: 'Sistema', light: 'Claro', dark: 'Escuro' }

function Marca({ rotulo, aoRemover }: { rotulo: string; aoRemover: () => void }) {
  return (
    <span className="op-marca">
      <span title={rotulo}>{rotulo}</span>
      <button type="button" onClick={aoRemover} aria-label={`Remover ${rotulo}`}>×</button>
    </span>
  )
}

export default function Operacao() {
  const [tema, setTema] = useState<Tema>(() => {
    const atual = document.documentElement.dataset.theme
    return atual === 'light' || atual === 'dark' ? atual : 'auto'
  })
  useEffect(() => {
    if (tema === 'auto') delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = tema
  }, [tema])

  const { estado, setEstado, limpar } = useEstado()
  const recorte = useMemo(() => recortar(estado), [estado])
  const metrica = metricaPor(estado.metrica)
  const agregacao = estado.agregacao
  const ativo = temFiltro(estado)

  return (
    <div className="op">
      {/* A fonte é a primeira coisa da página, não um rodapé. Quem lê um número
          sintético achando que é do empregador foi enganado pela interface. */}
      <div className={`faixa-fonte${fonte.sintetico ? ' faixa-fonte-sintetica' : ''}`}>
        <div className="faixa-fonte-interno">
          <span className="selo" aria-hidden="true">
            {fonte.sintetico ? (
              <svg viewBox="0 0 24 24" width="18" height="18">
                <path d="M12 3.2 22 20.5H2Z" fill="none" strokeWidth="2" strokeLinejoin="round" />
                <path d="M12 9.5v5" strokeWidth="2" strokeLinecap="round" />
                <circle cx="12" cy="17.6" r="1.2" strokeWidth="0" fill="currentColor" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" width="18" height="18">
                <circle cx="12" cy="12" r="9" fill="none" strokeWidth="2" />
                <path d="m7.5 12.3 3.1 3.1 6-6.3" fill="none" strokeWidth="2"
                      strokeLinecap="round" strokeLinejoin="round" />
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

      <header className="op-topo">
        <h1>Operação — {lojas.length} lojas × {meses.length} meses</h1>
        <p className="op-sub">
          {tabela.length} observações · filtro cruzado · nenhum número digitado:
          {' '}<code>{dados.gerado_por}</code>
        </p>
        <div className="op-topo-fim">
          <a className="op-elo" href="./painel.html">Painel narrativo →</a>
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
      </header>

      <div className="op-corpo">
        <Slicer estado={estado} setEstado={setEstado} limpar={limpar} />

        <main className="op-main">
          <div className={`op-estado${ativo ? ' ativo' : ''}`}>
            <span className="op-estado-rotulo">Filtrando</span>
            {!ativo && <span>nada — a tela mostra as {tabela.length} observações</span>}
            {estado.lojas.map((l) => (
              <Marca key={`loja-${l}`} rotulo={l}
                     aoRemover={() => setEstado((e) => ({
                       ...e, lojas: e.lojas.filter((x) => x !== l),
                     }))} />
            ))}
            {estado.meses.map((m) => (
              <Marca key={`mes-${m}`} rotulo={`mês ${m}`}
                     aoRemover={() => setEstado((e) => ({
                       ...e, meses: e.meses.filter((x) => x !== m),
                     }))} />
            ))}
            {estado.eventos.map((v) => (
              <Marca key={`ev-${v}`} rotulo={v}
                     aoRemover={() => setEstado((e) => ({
                       ...e, eventos: e.eventos.filter((x) => x !== v),
                     }))} />
            ))}
            <span className="op-estado-conta">
              {recorte.selecionadas.length}/{tabela.length} linhas ·
              {' '}{metrica.chave} · {agregacao}
            </span>
          </div>

          <Kpis estado={estado} selecionadas={recorte.selecionadas} />

          <div className="op-grade">
            <Tile
              classe="col-7"
              titulo="Série mensal"
              sub={`${agregacao} de ${metrica.chave} por mês`}
              meta={recorte.lojasAtivas ? 'tracejado = shopping inteiro' : undefined}
            >
              <SerieMensal estado={estado} setEstado={setEstado} recorte={recorte} />
            </Tile>

            <Tile
              classe="col-5"
              titulo="Ranking de lojas"
              sub={`${agregacao} de ${metrica.chave}`}
              meta={metrica.unidade}
            >
              <RankingLojas estado={estado} setEstado={setEstado} recorte={recorte} />
            </Tile>

            <Tile
              classe="col-7"
              titulo="Matriz loja × mês"
              sub={`${metrica.chave}, sem agregação — o grão da base`}
              meta={`${tabela.length} células`}
            >
              <Matriz estado={estado} setEstado={setEstado} recorte={recorte} />
            </Tile>

            <Tile
              classe="col-5"
              titulo="Distribuição dentro da loja"
              sub={`quartis de ${metrica.chave} nos ${meses.length} meses`}
              meta="caixa = Q1–Q3"
            >
              <Distribuicao estado={estado} setEstado={setEstado} recorte={recorte} />
            </Tile>
          </div>

          <div className="op-detalhe">
            {/* Ligado ao recorte, e não fixo em 120: com o filtro ativo, um título
                que insiste em "as 120 linhas" contradiz na mesma tela o contador de
                cima e a legenda da tabela — e o leitor conclui que o filtro quebrou,
                não que o título mentiu. */}
            <h2>
              Detalhe · {recorte.selecionadas.length === tabela.length
                ? 'as 120 linhas'
                : `${recorte.selecionadas.length} de ${tabela.length} linhas`}
            </h2>
            <Tile
              classe="col-12"
              titulo="Tabela analítica"
              sub="clique na linha para filtrar a loja; no mês ou no evento para filtrá-los"
              meta={`${recorte.selecionadas.length} de ${tabela.length} no recorte`}
              rola
            >
              <Tabela estado={estado} setEstado={setEstado} recorte={recorte} />
            </Tile>

            <h2>Engenharia analítica · como o número chegou na tela</h2>
            <Tile
              classe="col-12"
              titulo="Linhagem"
              sub="origem → pipeline → tabelas → modelos → relatórios → entregáveis"
              meta="existência de cada arquivo conferida na geração"
            >
              <Linhagem />
            </Tile>

            <Tile classe="col-6" titulo="Modelo dimensional"
                  sub="fato, dimensões, grão, chaves" rola>
              <Modelo />
            </Tile>
            <Tile classe="col-6" titulo="Qualidade de dado"
                  sub="as validações do pipeline, com o resultado real" rola>
              <Qualidade />
            </Tile>
            <Tile classe="col-6" titulo="Dicionário de métricas"
                  sub="modelo semântico fechado, com a operação proibida" rola>
              <Dicionario />
            </Tile>
            <Tile classe="col-6" titulo="Fatos do contrato"
                  sub="re-derivados do zero e comparados" rola>
              <Contrato />
            </Tile>
            <Tile classe="col-12" titulo="Procedência"
                  sub="rótulo, sha256 recomputado, quando" rola>
              <Procedencia />
            </Tile>
          </div>
        </main>
      </div>

      <footer className="op-rodape">
        Gerado por <code>{dados.gerado_por}</code>. Fonte: <strong>{fonte.rotulo}</strong>.
        {' '}Sem CDN, sem fonte remota, sem chamada de rede — a página desenha o que está
        no bundle, e abre por <code>file://</code> com duplo clique. O estado do filtro
        vive na URL: recarregue ou mande o link e o recorte volta.
      </footer>
    </div>
  )
}
