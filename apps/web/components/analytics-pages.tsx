"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, BadgeCheck, CircleHelp, FlaskConical, TrendingUp } from "lucide-react";
import { api, decimal, LeaderboardRow, ValidationPredictionRow } from "@/lib/api";
import { ErrorState, Loading } from "./status";

export function AnalyticsOverview() {
  const query = useQuery({ queryKey: ["eda"], queryFn: () => api<Record<string, number | boolean>>("/analytics/eda-summary") });
  if (query.isPending) return <Loading />;
  if (query.error) return <ErrorState message={query.error.message} />;
  const cards = [
    ["Registros", query.data.rows], ["Lojas", query.data.stores], ["Meses", query.data.months],
    ["Eventos", query.data.events], ["Valores ausentes", query.data.null_values], ["Chaves duplicadas", query.data.duplicate_store_month],
  ];
  return <Page title="Analytics" subtitle="Perfil reproduzível da camada Silver.">
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{cards.map(([label, value]) => <div className="card" key={String(label)}><p className="metric-label">{label}</p><p className="metric-value">{String(value)}</p></div>)}</div>
    <div className="card"><h2 className="font-semibold">Estrutura da amostra</h2><p className="mt-2 text-sm leading-6 text-slate-600">Cada loja possui doze meses e cada mês possui dez lojas. A relação mês–evento é perfeitamente confundida e aparece como limitação, não como conclusão causal.</p></div>
  </Page>;
}

type PcaConfig = {
  kmo_overall: number;
  bartlett_p_value: number;
  interpretation: string;
  observations: number;
  rows_excluded_without_lag: number;
  variables: string[];
  standardization: string;
  bootstrap: string;
};
type PcaVariance = { component: string; explained_variance_ratio: number; cumulative_variance_ratio: number };
type PcaLoading = Record<string, string | number> & { variable: string };
type PcaPayload = { config: PcaConfig; explained_variance: PcaVariance[]; loadings: PcaLoading[] };

const VARIABLE_LABELS: Record<string, string> = {
  rent_per_sqm: "Aluguel/m²",
  sales_lag1: "Vendas/m² no mês anterior",
  visitor_flow_lag1: "Fluxo no mês anterior",
  month_sin: "Sazonalidade (seno)",
  month_cos: "Sazonalidade (cosseno)",
  promotional_period: "Período promocional",
  rent_increased: "Aumento de aluguel",
};

export function PcaOverview() {
  const query = useQuery({ queryKey: ["pca"], queryFn: () => api<PcaPayload>("/analytics/pca") });
  const [component, setComponent] = useState("PC1");
  if (query.isPending) return <Loading />;
  if (query.error) return <ErrorState message={query.error.message} />;

  const variance = query.data.explained_variance.map((row) => ({
    ...row,
    individual: 100 * row.explained_variance_ratio,
    cumulative: 100 * row.cumulative_variance_ratio,
  }));
  const pc2Cumulative = variance[1]?.cumulative ?? variance[0]?.cumulative ?? 0;
  const loadings = query.data.loadings
    .map((row) => ({ variable: VARIABLE_LABELS[row.variable] ?? row.variable, loading: Number(row[component]) }))
    .sort((left, right) => Math.abs(right.loading) - Math.abs(left.loading));
  const leading = loadings[0];

  return <Page title="PCA" subtitle="Como as variáveis se organizam juntas — sem converter associação em causalidade.">
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Stat label="Observações analisadas" value={decimal(query.data.config.observations, 0)} note={`${query.data.config.rows_excluded_without_lag} registros iniciais sem defasagem foram excluídos`} />
      <Stat label="Variância em PC1" value={`${decimal(variance[0]?.individual ?? 0)}%`} note="Primeiro eixo de covariação" />
      <Stat label="Variância acumulada PC1–PC2" value={`${decimal(pc2Cumulative)}%`} note="Dois eixos para leitura executiva" />
      <Stat label="KMO global" value={decimal(query.data.config.kmo_overall, 3)} note="Adequação modesta; interpretar com cautela" />
    </div>

    <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
      <section className="card min-h-[390px]" data-testid="pca-variance-chart">
        <SectionHeading title="Variância explicada" subtitle="As barras mostram o ganho de cada componente; a linha, o total acumulado." />
        <div className="mt-5 h-[285px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={variance} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="component" tick={{ fontSize: 12 }} />
              <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(value) => `${decimal(Number(value), 0)}%`} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(value) => `${decimal(Number(value ?? 0))}%`} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="individual" name="Individual" fill="#123f7b" radius={[5, 5, 0, 0]} isAnimationActive={false} />
              <Line dataKey="cumulative" name="Acumulada" stroke="#069b9b" strokeWidth={3} dot={{ r: 3 }} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card min-h-[390px]" data-testid="pca-loadings-chart">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <SectionHeading title="Cargas por componente" subtitle="Sinal indica direção; magnitude indica quanto a variável define o eixo." />
          <div className="flex rounded-lg bg-slate-100 p-1" aria-label="Selecionar componente">
            {variance.slice(0, 3).map((row) => <button key={row.component} onClick={() => setComponent(row.component)} className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${component === row.component ? "bg-white text-navy shadow-sm" : "text-slate-500 hover:text-navy"}`}>{row.component}</button>)}
          </div>
        </div>
        <div className="mt-5 h-[285px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={loadings} layout="vertical" margin={{ top: 0, right: 25, left: 25, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" domain={[-1, 1]} tick={{ fontSize: 10 }} />
              <YAxis type="category" dataKey="variable" width={145} tick={{ fontSize: 10 }} />
              <ReferenceLine x={0} stroke="#64748b" />
              <Tooltip formatter={(value) => decimal(Number(value ?? 0), 3)} />
              <Bar dataKey="loading" name={`Carga em ${component}`} radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {loadings.map((row) => <Cell key={row.variable} fill={row.loading >= 0 ? "#069b9b" : "#123f7b"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>

    <div className="grid gap-5 lg:grid-cols-3">
      <InsightCard icon={TrendingUp} title={`Leitura de ${component}`} tone="teal">
        {leading ? <><strong>{leading.variable}</strong> tem a maior carga absoluta ({decimal(leading.loading, 3)}) neste eixo. Variáveis com o mesmo sinal se movem na mesma direção dentro do componente; sinais opostos indicam contraste.</> : "Não há cargas publicadas para este componente."}
      </InsightCard>
      <InsightCard icon={CircleHelp} title="O que são os scores?">
        Cada observação recebe uma coordenada, ou score, em cada componente. O cálculo publicou {decimal(query.data.config.observations, 0)} scores observacionais; eles localizam loja–mês no espaço multivariado, mas não são nota de desempenho nem ranking.
      </InsightCard>
      <InsightCard icon={AlertTriangle} title="Limites da leitura" tone="amber">
        Bartlett é significativo (p = {query.data.config.bartlett_p_value.toExponential(2)}), mas meses repetidos dentro de cada loja não são independentes. PCA descreve covariação, não importância preditiva nem efeito causal.
      </InsightCard>
    </div>
    <p className="text-xs leading-5 text-slate-500">Método: padronização {query.data.config.standardization}; estabilidade por bootstrap em conglomerados de loja, com alinhamento de componentes e sinais.</p>
  </Page>;
}

type RichLeaderboardRow = LeaderboardRow & {
  strategy: string;
  r2: number;
  smape: number;
  bias: number;
  mae_ci_low: number;
  mae_ci_high: number;
  unseen_history_mae: number;
  cold_start_mae: number;
};
type ModelMetadata = {
  model_name: string;
  model_version: string;
  validation: string;
  selection_rule: string;
  interval_method: string;
  final_holdout: { strategy: string; mae: number; rmse: number; r2: number; smape: number; bias: number; residual_band_coverage: number };
  selection_uncertainty: { method: string; champion_minus_challenger: Record<string, { rmse_diff_ci_low: number; rmse_diff_ci_high: number; prob_champion_better: number }> };
  conditional_nowcast: { model_name: string; oof_validation: string; oof_mae: number; oof_rmse: number; purpose: string };
  limitations: string[];
};
type MetadataPayload = { model: ModelMetadata | null };

export function ModelsOverview() {
  const leaderboard = useQuery({ queryKey: ["models"], queryFn: () => api<RichLeaderboardRow[]>("/models/leaderboard") });
  const validation = useQuery({ queryKey: ["validation-predictions"], queryFn: () => api<ValidationPredictionRow[]>("/models/validation-predictions") });
  const metadata = useQuery({ queryKey: ["metadata"], queryFn: () => api<MetadataPayload>("/metadata") });
  if (leaderboard.isPending || validation.isPending || metadata.isPending) return <Loading />;
  const error = leaderboard.error ?? validation.error ?? metadata.error;
  if (error) return <ErrorState message={error.message} />;

  const rows = [...(leaderboard.data ?? [])].sort((left, right) => left.rmse - right.rmse);
  const model = metadata.data?.model ?? null;
  const champion = rows.find((row) => row.model === model?.model_name) ?? rows[0];
  const validationByMonth = aggregateValidation(validation.data ?? []);
  const challenger = rows.find((row) => row.model !== champion.model);
  const separation = challenger && model?.selection_uncertainty.champion_minus_challenger[challenger.model];
  const isSeparated = separation ? separation.rmse_diff_ci_high < 0 : false;

  return <Page title="Modelos" subtitle="Seleção temporal auditável, desempenho fora da amostra e limites de transferência.">
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Stat label="Modelo publicado" value={modelLabel(champion.model)} note="Menor RMSE nas janelas de seleção" />
      <Stat label="RMSE de seleção" value={decimal(champion.rmse)} note={`IC exploratório ${decimal(champion.rmse_ci_low)}–${decimal(champion.rmse_ci_high)}`} />
      <Stat label="MAE de seleção" value={decimal(champion.mae)} note={`IC exploratório ${decimal(champion.mae_ci_low)}–${decimal(champion.mae_ci_high)}`} />
      <Stat label="Holdout final · MAE" value={model ? decimal(model.final_holdout.mae) : "—"} note="Out–Dez, preservados da seleção" />
    </div>

    <div className="grid gap-5 xl:grid-cols-[1.05fr_1fr]">
      <section className="card min-h-[400px]" data-testid="model-leaderboard-chart">
        <SectionHeading title="Leaderboard de seleção" subtitle="Menor RMSE é melhor. Todos os candidatos usam as mesmas seis janelas temporais." />
        <div className="mt-5 h-[300px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" margin={{ top: 5, right: 28, left: 12, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="model" tickFormatter={modelLabel} width={110} tick={{ fontSize: 11 }} />
              <Tooltip labelFormatter={(value) => modelLabel(String(value ?? ""))} formatter={(value) => decimal(Number(value ?? 0))} />
              <Bar dataKey="rmse" name="RMSE" isAnimationActive={false} activeBar={false}>
                {rows.map((row) => <Cell key={row.model} fill={row.model === champion.model ? "#069b9b" : "#123f7b"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card min-h-[400px]" data-testid="validation-fit-chart">
        <SectionHeading title="Observado × previsto" subtitle="Médias mensais das previsões rolling origin do modelo publicado." />
        <div className="mt-5 h-[300px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={validationByMonth} margin={{ top: 10, right: 10, left: -8, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="month" tickFormatter={(value) => MONTHS[Number(value) - 1] ?? String(value)} tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip labelFormatter={(value) => MONTHS[Number(value) - 1] ?? String(value)} formatter={(value) => decimal(Number(value ?? 0))} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="observed" name="Observado" stroke="#123f7b" strokeWidth={3} isAnimationActive={false} />
              <Line type="monotone" dataKey="predicted" name="Previsto" stroke="#069b9b" strokeWidth={3} strokeDasharray="6 4" isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>

    <section className="card overflow-x-auto">
      <SectionHeading title="Métricas por estratégia de uso" subtitle="A mesma arquitetura pode se comportar de modo diferente quando a loja não apareceu no treino." />
      <table className="mt-4 w-full min-w-[840px] text-left text-sm">
        <thead className="text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-3">Modelo</th><th>MAE</th><th>RMSE</th><th>R²</th><th>sMAPE</th><th>Loja inédita<br />com histórico · RMSE</th><th>Cold start<br />sem histórico · RMSE</th></tr></thead>
        <tbody>{rows.map((row) => <tr className="border-t border-slate-100" key={row.model}><td className="py-4 font-semibold">{modelLabel(row.model)}{row.model === champion.model && <span className="ml-2 rounded-full bg-teal/10 px-2 py-1 text-[10px] uppercase text-teal">publicado</span>}</td><td>{decimal(row.mae)}</td><td>{decimal(row.rmse)}</td><td>{decimal(row.r2, 3)}</td><td>{decimal(100 * row.smape)}%</td><td>{decimal(row.unseen_history_rmse)}</td><td>{decimal(row.cold_start_rmse)}</td></tr>)}</tbody>
      </table>
    </section>

    <div className="grid gap-5 lg:grid-cols-3">
      <InsightCard icon={BadgeCheck} title="Por que este modelo?" tone="teal">
        O {modelLabel(champion.model)} obteve o menor RMSE nas janelas temporais. Quando dois candidatos ficam praticamente empatados, a seleção favorece o modelo mais simples. {challenger && separation ? `Contra ${modelLabel(challenger.model)}, a probabilidade bootstrap de RMSE menor foi ${decimal(100 * separation.prob_champion_better)}%.` : ""}
      </InsightCard>
      <InsightCard icon={FlaskConical} title="Incerteza da seleção">
        {challenger && separation ? isSeparated ? `O intervalo da diferença contra ${modelLabel(challenger.model)} fica abaixo de zero; há separação nesta reamostragem.` : `O intervalo da diferença contra ${modelLabel(challenger.model)} cruza zero. A liderança pontual não é estatisticamente separável nessa amostra.` : "A API não publicou a comparação pareada."}
      </InsightCard>
      <InsightCard icon={AlertTriangle} title="Como operar" tone="amber">
        Use o modelo publicado para previsão de um passo. O simulador usa outro estimador, {model ? modelLabel(model.conditional_nowcast.model_name) : "condicional"}, para cenários no mesmo mês. Intervalos são bandas empíricas exploratórias, não garantias.
      </InsightCard>
    </div>
  </Page>;
}

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

function aggregateValidation(rows: ValidationPredictionRow[]) {
  const grouped = new Map<number, { observed: number[]; predicted: number[] }>();
  rows.forEach((row) => {
    const bucket = grouped.get(row.month_number) ?? { observed: [], predicted: [] };
    bucket.observed.push(row.sales_per_sqm);
    bucket.predicted.push(row.prediction);
    grouped.set(row.month_number, bucket);
  });
  return Array.from(grouped, ([month, values]) => ({
    month,
    observed: average(values.observed),
    predicted: average(values.predicted),
  })).sort((left, right) => left.month - right.month);
}

function average(values: number[]) { return values.reduce((total, value) => total + value, 0) / values.length; }
function modelLabel(value: string) { return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }

function Page({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return <div className="mx-auto max-w-[1600px] space-y-6"><header><p className="page-kicker">Shopping Intelligence</p><h1 className="page-title">{title}</h1><p className="mt-2 max-w-3xl text-slate-500">{subtitle}</p></header>{children}</div>;
}

function SectionHeading({ title, subtitle }: { title: string; subtitle: string }) {
  return <div><h2 className="font-semibold text-ink">{title}</h2><p className="mt-1 text-xs leading-5 text-slate-500">{subtitle}</p></div>;
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return <div className="card"><p className="metric-label">{label}</p><p className="metric-value">{value}</p>{note && <p className="mt-2 text-xs leading-5 text-slate-500">{note}</p>}</div>;
}

function InsightCard({ icon: Icon, title, children, tone = "navy" }: { icon: typeof AlertTriangle; title: string; children: React.ReactNode; tone?: "navy" | "teal" | "amber" }) {
  const colors = tone === "teal" ? "bg-teal/10 text-teal" : tone === "amber" ? "bg-amber-50 text-amber-700" : "bg-blue-50 text-navy";
  return <article className="card text-sm leading-6 text-slate-600"><div className="mb-3 flex items-center gap-2 font-semibold text-ink"><span className={`rounded-lg p-2 ${colors}`}><Icon size={17} /></span>{title}</div><p>{children}</p></article>;
}
