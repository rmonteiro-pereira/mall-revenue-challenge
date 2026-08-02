/* Forma do `dados.json` gerado por `python -m src.reporting painel` para a tela de operação.
 *
 * Escrito à mão pelo mesmo motivo do painel narrativo (ver `src/painel/tipos.ts`): o
 * tipo inferido do JSON descreveria o conteúdo de UMA rodada — inclusive travando as
 * chaves de métrica em literais, o que quebraria todo acesso por variável. O tipo
 * declarado descreve o CONTRATO do gerador, que é o que a interface consome. */

export type Metrica = {
  chave: string
  rotulo: string
  unidade: string
  casas: number
  coluna_de: string
  formula: string | null
  nota: string
  permitidas: string[]
  /* A operação ILEGAL, com a razão junto. Vem de `_SEM_SOMA` em `src/agent/tools.py`:
   * governança de métrica declarada em código, não em wiki. `null` quando a métrica
   * não tem operação proibida. */
  proibida: { operacao: string; razao: string } | null
}

export type Agregacao = { chave: string; rotulo: string }

export type Dicionario = {
  origem: string
  metricas: Metrica[]
  agregacoes: Agregacao[]
  redutoras: Agregacao[]
  n_metricas: number
  n_agregacoes: number
  n_proibidas: number
}

/* Índice aberto: a interface escolhe a coluna pela chave da métrica e o componente não
 * pode conhecer os nomes — quem decide quais existem é o modelo semântico do agente. */
export type Linha = {
  loja: string
  mes_num: number
  mes_nome: string
  evento: string
  [coluna: string]: number | string
}

export type Mes = { mes_num: number; mes_nome: string; evento: string }

export type Arquivo = {
  caminho: string
  existe: boolean
  bytes?: number
  linhas?: number
  sha256?: string | null
}

export type Procedencia = {
  manifesto: string
  manifesto_existe: boolean
  rotulo: string | null
  nota: string | null
  origem: string | null
  sha256_declarado: string | null
  sha256_conferido: string | null
  sha256_confere: boolean
  linhas: number | null
  lojas: number | null
  gerado_em: string | null
  processados: Arquivo[]
}

export type Coluna = {
  nome: string
  tipo: string
  papel: string
  distintos: number
}

export type TabelaModelo = {
  arquivo: string
  papel: string
  grao: string
  chave: string[]
  linhas: number
  colunas: Coluna[]
  esquema_contratual: string[]
  esquema_confere: boolean
}

export type Relacao = {
  de: string
  para: string
  chave: string
  cardinalidade: string
  direcao: string
  nota: string
}

export type Modelo = {
  origem_do_esquema: string
  tabelas: TabelaModelo[]
  relacoes: Relacao[]
  dimensao_degenerada: { nome: string; mora_em: string; porque: string }
}

export type Checagem = {
  nome: string
  ok: boolean
  detalhe: string
  descricao: string
}

export type Qualidade = {
  origem: string
  recalculado_em: string
  checagens: Checagem[]
  n: number
  n_ok: number
  tudo_ok: boolean
  porque_refeito: string
}

export type FatoContrato = {
  nome: string
  ok: boolean
  detalhe: string
  estrutural: boolean
}

/* Duas formas, e a união obriga o componente a tratar a indisponibilidade em vez de
 * cair para um placar vazio que pareceria zero de trinta e seis. */
export type Contrato =
  | { disponivel: false; comando: string; motivo: string }
  | {
      disponivel: true
      comando: string
      origem: string
      checagens: FatoContrato[]
      n: number
      n_ok: number
      estruturais_n: number
      estruturais_ok: number
      codigo_saida: number
      leitura: string
    }

export type NoLinhagem = {
  id: string
  col: number
  rotulo: string
  nota: string
  arquivos: Arquivo[]
}

export type Linhagem = {
  nos: NoLinhagem[]
  arestas: { de: string; para: string; rotulo: string }[]
  regra: string
}

export type Fonte = { rotulo: string; descricao: string; sintetico: boolean }

export type Dados = {
  gerado_por: string
  fonte: Fonte
  lojas: string[]
  meses: Mes[]
  eventos: string[]
  tabela: Linha[]
  dicionario: Dicionario
  procedencia: Procedencia
  modelo: Modelo
  qualidade: Qualidade
  contrato: Contrato
  linhagem: Linhagem
}
