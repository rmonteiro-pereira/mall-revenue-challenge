"use client";

import { useQuery } from "@tanstack/react-query";
import { api, decimal, LeaderboardRow } from "@/lib/api";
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

type PcaPayload = { config: { kmo_overall: number; bartlett_p_value: number; interpretation: string }; explained_variance: Array<{ component: string; explained_variance_ratio: number; cumulative_variance_ratio: number }>; loadings: Array<Record<string, string | number>> };

export function PcaOverview() {
  const query = useQuery({ queryKey: ["pca"], queryFn: () => api<PcaPayload>("/analytics/pca") });
  if (query.isPending) return <Loading />;
  if (query.error) return <ErrorState message={query.error.message} />;
  return <Page title="PCA" subtitle="Estrutura multivariada, diagnósticos e interpretação responsável.">
    <div className="grid gap-4 md:grid-cols-3"><Stat label="KMO global" value={decimal(query.data.config.kmo_overall, 3)} /><Stat label="Bartlett — p-valor" value={query.data.config.bartlett_p_value.toExponential(2)} /><Stat label="Variância em PC1" value={`${decimal(100 * query.data.explained_variance[0].explained_variance_ratio)}%`} /></div>
    <div className="card overflow-x-auto"><h2 className="mb-4 font-semibold">Variância explicada</h2><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-2">Componente</th><th>Individual</th><th>Acumulada</th></tr></thead><tbody>{query.data.explained_variance.map((row) => <tr className="border-t" key={row.component}><td className="py-3 font-medium">{row.component}</td><td>{decimal(100 * row.explained_variance_ratio)}%</td><td>{decimal(100 * row.cumulative_variance_ratio)}%</td></tr>)}</tbody></table></div>
    <div className="card text-sm leading-6 text-slate-600">{query.data.config.interpretation}</div>
  </Page>;
}

export function ModelsOverview() {
  const query = useQuery({ queryKey: ["models"], queryFn: () => api<LeaderboardRow[]>("/models/leaderboard") });
  if (query.isPending) return <Loading />;
  if (query.error) return <ErrorState message={query.error.message} />;
  return <Page title="Modelos" subtitle="Comparação temporal em rolling origin, de abril a setembro.">
    <div className="card overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-2">Modelo</th><th>MAE</th><th>RMSE (IC exploratório)</th><th>Loja inédita com histórico</th><th>Cold start real</th></tr></thead><tbody>{query.data.map((row, index) => <tr className="border-t" key={row.model}><td className="py-4 font-semibold capitalize">{row.model.replace("_", " ")}{index === 0 && <span className="ml-2 rounded-full bg-teal/10 px-2 py-1 text-xs text-teal">champion</span>}</td><td>{decimal(row.mae)}</td><td>{decimal(row.rmse)} ({decimal(row.rmse_ci_low)} – {decimal(row.rmse_ci_high)})</td><td>{decimal(row.unseen_history_rmse)}</td><td>{decimal(row.cold_start_rmse)}</td></tr>)}</tbody></table></div>
    <div className="card text-sm leading-6 text-slate-600">A seleção usa somente previsões para meses posteriores ao treino. A transferência para loja inédita é mostrada em dois cenários distintos: com histórico operacional conhecido e sem qualquer histórico da nova loja. Outubro a dezembro ficam reservados para a avaliação temporal final.</div>
  </Page>;
}

function Page({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return <div className="space-y-6"><header><p className="page-kicker">Shopping Intelligence</p><h1 className="page-title">{title}</h1><p className="mt-2 text-slate-500">{subtitle}</p></header>{children}</div>;
}
function Stat({ label, value }: { label: string; value: string }) { return <div className="card"><p className="metric-label">{label}</p><p className="metric-value">{value}</p></div>; }
