/* Forma do `dados.json` gerado por `python -m src.reporting painel`.
 *
 * Os tipos são escritos à mão de propósito. `resolveJsonModule` já inferiria a
 * forma exata do arquivo — inclusive as chaves "1".."12" dos multiplicadores como
 * literais — e aí qualquer acesso por variável passaria a ser erro de tipo. Um tipo
 * declarado descreve o CONTRATO do gerador; o tipo inferido descreveria o conteúdo
 * de uma rodada. É o contrato que a interface consome. */

export type Metrica = {
  chave: string
  rotulo: string
  unidade: string
  casas: number
}

/* A linha da tabela analítica. O índice aberto existe porque a interface deixa o
 * usuário escolher a métrica (`Metrica.chave`) e o componente não pode conhecer as
 * colunas: quem decide quais existem é `METRICAS`, no gerador. */
export type LinhaFato = {
  loja: string
  mes_num: number
  evento?: string
  [coluna: string]: number | string | undefined
}

export type LinhaMensal = {
  mes_num: number
  evento: string
  indice_vendas?: number
  indice_fluxo?: number
  vendas_por_visitante?: number
}

export type EscalaPCA = {
  chave: string
  rotulo: string
  porque: string
  var_explicada: number[]
  cargas_pc1: Record<string, number>
  leitura: string
}

export type PCA = {
  escalas: EscalaPCA[]
  aviso: string
  por_que_dois: string
}

export type Elasticidade = {
  elasticidade: number
  ic95: number[]
  ic95_metodo: string
  ic95_cluster_mes: number[]
  r2: number
  n_obs: number
  com_fe_mes: number
  corr_por_loja: Record<string, number>
  interpretacao: string
  aviso: string
  por_que_nao_empilhar: string
}

export type Sazonal = {
  r2_in_sample: number
  n_obs: number
  n_parametros: number
  efeitos_loja: Record<string, number>
  multiplicadores: Record<string, number>
  formula: string
  unidade: string
}

export type Erros = {
  mae_pct: number
  mediana_ape_pct: number
  p90_ape_pct: number
  pior_ape_pct: number
  mae_pct_por_loja?: Record<string, number>
  estimador?: string
  descricao?: string
}

export type BracoValidacao = {
  linear: Erros
  gradient_boosting: Erros
  veredito: string
  ganho_sobre_baseline_pp: number
}

export type Validacao = {
  protocolo: {
    metodo: string
    n_folds: number
    nivel: string
    metrica: string
    mesmo_protocolo_para_gbm?: boolean
  }
  baseline: Erros
  sazonal: BracoValidacao
  elasticidade: BracoValidacao
  sem_vazamento: {
    descricao: string
    baseline_mae_pct: number
    sazonal_mae_pct: number
    ganho_sobre_baseline_pp: number
    leitura: string
  }
  por_que_gbm_nao_ganha: string
  nao_validavel: Record<string, string>
}

export type ParCorrelacao = {
  agrupada: number
  within_media_das_correlacoes_por_loja: number
  within_demeanado: number
}

export type Aluguel = {
  pergunta: string
  resposta: string
  motivos: { motivo: string; leitura: string }[]
  /* `estimadores` é uma nota em prosa no meio do dicionário de pares. A união com
   * `string` obriga o componente a separar os dois casos em vez de imprimir a nota
   * como se fosse um par. */
  correlacoes: Record<string, ParCorrelacao | string>
  conclusao: string
}

export type Fonte = {
  rotulo: string
  descricao: string
  sintetico: boolean
}

export type Dados = {
  gerado_por: string
  fonte: Fonte
  metricas: Metrica[]
  lojas: string[]
  tabela: LinhaFato[]
  serie_mensal: LinhaMensal[]
  pca: PCA
  elasticidade: Elasticidade
  sazonal: Sazonal
  validacao: Validacao
  aluguel: Aluguel
}
