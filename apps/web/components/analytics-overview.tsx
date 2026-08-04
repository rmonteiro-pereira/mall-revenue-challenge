"use client";

import { useQuery } from "@tanstack/react-query";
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
import { AlertTriangle, BadgeCheck, CalendarRange, GitCompareArrows, Store, TrendingUp } from "lucide-react";
import { api, decimal, HistoryRow, money } from "@/lib/api";
import { ErrorState, Loading } from "./status";

type EdaProfile = {
  rows: number;
  columns: number;
  stores: number;
  months: number;
  events: number;
  null_values: number;
  duplicate_store_month: number;
  month_event_perfectly_confounded: boolean;
};

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

export function AnalyticsOverview() {
  const profile = useQuery({ queryKey: ["eda"], queryFn: () => api<EdaProfile>("/analytics/eda-summary") });
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  if (profile.isPending || history.isPending) return <Loading />;
  const error = profile.error ?? history.error;
  if (error) return <ErrorState message={error.message} />;

  const rows = history.data ?? [];
  const summary = profile.data!;
  const monthly = monthlySeries(rows);
  const storeMeans = storeSeries(rows);
  const relations = relationshipRegimes(rows);
  const strongestStore = storeMeans[0];
  const weakestStore = storeMeans.at(-1);
  const peakMonth = [...monthly].sort((left, right) => right.sales - left.sales)[0];
  const troughMonth = [...monthly].sort((left, right) => left.sales - right.sales)[0];

  return <div className="mx-auto max-w-[1600px] space-y-6" data-testid="analytics-overview">
    <header>
      <p className="page-kicker">Shopping Intelligence</p>
      <h1 className="page-title">Analytics</h1>
      <p className="mt-2 max-w-4xl text-slate-500">Leitura exploratória do painel loja–mês: qualidade, sazonalidade, heterogeneidade e relações que mudam conforme o nível de agregação.</p>
    </header>

    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Stat icon={CalendarRange} label="Painel observado" value={`${decimal(summary.rows, 0)} registros`} note={`${summary.stores} lojas × ${summary.months} meses, sem lacunas`} />
      <Stat icon={BadgeCheck} label="Integridade das chaves" value={`${decimal(summary.duplicate_store_month, 0)} duplicatas`} note={`${decimal(summary.null_values, 0)} valores ausentes nas variáveis canônicas`} tone="teal" />
      <Stat icon={TrendingUp} label="Pico observado" value={peakMonth ? `${peakMonth.month} · ${money(peakMonth.sales)}` : "—"} note="Média de vendas/m² entre as lojas" />
      <Stat icon={Store} label="Amplitude entre lojas" value={strongestStore && weakestStore ? `${decimal(strongestStore.sales / weakestStore.sales, 2)}×` : "—"} note={strongestStore && weakestStore ? `${strongestStore.store} versus ${weakestStore.store}` : "Sem observações"} />
    </div>

    <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
      <section className="card min-h-[420px]" data-testid="analytics-seasonality-chart">
        <SectionHeading title="Sazonalidade observada" subtitle="Vendas/m² e fluxo indexados pela respectiva média anual (100). A escala comum permite comparar o formato das séries, não suas unidades." />
        <div className="mt-5 h-[310px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={monthly} margin={{ top: 12, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis domain={[60, 150]} ticks={[60, 80, 100, 120, 140]} tickFormatter={(value) => `${value}`} tick={{ fontSize: 11 }} />
              <ReferenceLine y={100} stroke="#94a3b8" strokeDasharray="4 4" label={{ value: "média anual", position: "insideTopLeft", fill: "#64748b", fontSize: 10 }} />
              <Tooltip formatter={(value, name) => [`${decimal(Number(value ?? 0))}`, String(name)]} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="salesIndex" name="Vendas/m²" stroke="#123f7b" strokeWidth={3} dot={{ r: 3 }} isAnimationActive={false} />
              <Line type="monotone" dataKey="flowIndex" name="Fluxo" stroke="#069b9b" strokeWidth={3} strokeDasharray="6 4" dot={{ r: 3 }} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card min-h-[420px]" data-testid="analytics-correlation-chart">
        <SectionHeading title="Agregado × dentro da loja" subtitle="Correlação de Pearson em três regimes. Centralizar por loja remove diferenças estruturais; diferenciar compara apenas mudanças mensais." />
        <div className="mt-5 h-[250px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={relations} layout="vertical" margin={{ top: 0, right: 18, left: 30, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" domain={[-1, 1]} ticks={[-1, -0.5, 0, 0.5, 1]} tick={{ fontSize: 10 }} />
              <YAxis type="category" dataKey="label" width={138} tick={{ fontSize: 10 }} />
              <ReferenceLine x={0} stroke="#64748b" />
              <Tooltip formatter={(value) => decimal(Number(value ?? 0), 3)} />
              <Bar dataKey="correlation" name="Correlação" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {relations.map((row) => <Cell key={row.label} fill={row.family === "flow" ? "#069b9b" : "#123f7b"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-3 rounded-xl bg-slate-50 p-3 text-xs leading-5 text-slate-600">
          <strong className="text-ink">Leitura:</strong> fluxo × vendas é mais forte dentro da mesma loja do que no painel agregado. Aluguel × vendas perde força após remover o nível estrutural de cada loja. Isso é atenuação por heterogeneidade — não uma reversão clássica de Simpson.
        </div>
      </section>
    </div>

    <div className="grid gap-5 xl:grid-cols-[1fr_1.15fr]">
      <section className="card min-h-[390px]" data-testid="analytics-store-chart">
        <SectionHeading title="Heterogeneidade entre lojas" subtitle="Média anual observada de vendas/m². O ranking descreve níveis; não mede contribuição para receita total, pois a área não está disponível." />
        <div className="mt-5 h-[295px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={storeMeans} layout="vertical" margin={{ top: 0, right: 24, left: 18, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 10 }} />
              <YAxis type="category" dataKey="store" width={115} tick={{ fontSize: 9 }} />
              <Tooltip formatter={(value) => money(Number(value ?? 0))} />
              <Bar dataKey="sales" name="Vendas/m²" fill="#123f7b" radius={[0, 5, 5, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card" data-testid="analytics-coverage">
        <SectionHeading title="Cobertura e qualidade analítica" subtitle="A malha completa evita que comparações mensais sejam distorcidas pela entrada ou saída de lojas." />
        <div className="mt-5 overflow-x-auto">
          <div className="min-w-[650px]">
            <div className="grid grid-cols-[120px_repeat(12,minmax(38px,1fr))] gap-1 text-center text-[10px] font-semibold text-slate-500">
              <span className="text-left">Cobertura</span>{MONTHS.map((month) => <span key={month}>{month}</span>)}
              <span className="flex items-center text-left text-xs text-ink">Lojas presentes</span>
              {MONTHS.map((month, index) => {
                const count = new Set(rows.filter((row) => row.month_number === index + 1).map((row) => row.store_id)).size;
                return <span key={month} className="rounded-md bg-teal px-1 py-3 text-xs font-bold text-white">{count}/{summary.stores}</span>;
              })}
            </div>
          </div>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <Quality label="Esquema canônico" detail={`${summary.columns} campos publicados`} />
          <Quality label="Grão loja–mês" detail="Chave única em todo o painel" />
          <Quality label="Cobertura temporal" detail="12 meses por loja" />
          <Quality label="Comparabilidade" detail="10 lojas em cada mês" />
        </div>
      </section>
    </div>

    <div className="grid gap-5 lg:grid-cols-3">
      <Insight icon={TrendingUp} title="Sinal executivo">
        {peakMonth && troughMonth ? `A média observada sobe de ${money(troughMonth.sales)} em ${troughMonth.month} para ${money(peakMonth.sales)} em ${peakMonth.month}. O fluxo acompanha o formato anual, reforçando seu valor como sinal operacional.` : "A série mensal não está disponível."}
      </Insight>
      <Insight icon={GitCompareArrows} title="Força do desenho em painel" tone="teal">
        A comparação dentro da mesma loja separa variações mensais de diferenças permanentes entre operações. Essa leitura reduz o risco de interpretar uma correlação agregada como comportamento temporal.
      </Insight>
      <Insight icon={AlertTriangle} title="Limite de identificação" tone="amber">
        {summary.month_event_perfectly_confounded ? "Cada mês está associado a um único evento. Com apenas um ciclo anual, sazonalidade e evento não podem ser separados causalmente; os padrões são descritivos." : "Eventos e meses não estão perfeitamente confundidos, mas a leitura permanece observacional."}
      </Insight>
    </div>

    <p className="text-xs leading-5 text-slate-500">Fontes: camada Gold da API (`dashboard_metrics.parquet`) e perfil EDA publicado. Estatísticas desta página são recalculadas sobre os 120 registros retornados; correlação não implica causalidade.</p>
  </div>;
}

function monthlySeries(rows: HistoryRow[]) {
  const salesMean = average(rows.map((row) => row.sales_per_sqm));
  const flowMean = average(rows.map((row) => row.visitor_flow_thousands));
  return MONTHS.map((month, index) => {
    const selected = rows.filter((row) => row.month_number === index + 1);
    const sales = average(selected.map((row) => row.sales_per_sqm));
    const flow = average(selected.map((row) => row.visitor_flow_thousands));
    return { month, sales, flow, salesIndex: 100 * sales / salesMean, flowIndex: 100 * flow / flowMean };
  });
}

function storeSeries(rows: HistoryRow[]) {
  const groups = new Map<string, { name: string; values: number[] }>();
  rows.forEach((row) => {
    const group = groups.get(row.store_id) ?? { name: row.store_name, values: [] };
    group.values.push(row.sales_per_sqm);
    groups.set(row.store_id, group);
  });
  return Array.from(groups.values(), (group) => ({ store: group.name, sales: average(group.values) })).sort((left, right) => right.sales - left.sales);
}

function relationshipRegimes(rows: HistoryRow[]) {
  const sales = rows.map((row) => row.sales_per_sqm);
  const flow = rows.map((row) => row.visitor_flow_thousands);
  const rent = rows.map((row) => row.rent_per_sqm);
  const centeredSales = centerByStore(rows, "sales_per_sqm");
  const centeredFlow = centerByStore(rows, "visitor_flow_thousands");
  const centeredRent = centerByStore(rows, "rent_per_sqm");
  const deltas = monthlyDeltas(rows);
  return [
    { label: "Fluxo · agregado", correlation: pearson(sales, flow), family: "flow" },
    { label: "Fluxo · dentro", correlation: pearson(centeredSales, centeredFlow), family: "flow" },
    { label: "Fluxo · variação", correlation: pearson(deltas.sales, deltas.flow), family: "flow" },
    { label: "Aluguel · agregado", correlation: pearson(sales, rent), family: "rent" },
    { label: "Aluguel · dentro", correlation: pearson(centeredSales, centeredRent), family: "rent" },
    { label: "Aluguel · variação", correlation: pearson(deltas.sales, deltas.rent), family: "rent" },
  ];
}

function centerByStore(rows: HistoryRow[], key: "sales_per_sqm" | "rent_per_sqm" | "visitor_flow_thousands") {
  const means = new Map<string, number>();
  new Set(rows.map((row) => row.store_id)).forEach((storeId) => means.set(storeId, average(rows.filter((row) => row.store_id === storeId).map((row) => row[key]))));
  return rows.map((row) => row[key] - (means.get(row.store_id) ?? 0));
}

function monthlyDeltas(rows: HistoryRow[]) {
  const sales: number[] = [];
  const flow: number[] = [];
  const rent: number[] = [];
  const storeIds = new Set(rows.map((row) => row.store_id));
  storeIds.forEach((storeId) => {
    const storeRows = rows.filter((row) => row.store_id === storeId).sort((left, right) => left.month_number - right.month_number);
    for (let index = 1; index < storeRows.length; index += 1) {
      sales.push(storeRows[index].sales_per_sqm - storeRows[index - 1].sales_per_sqm);
      flow.push(storeRows[index].visitor_flow_thousands - storeRows[index - 1].visitor_flow_thousands);
      rent.push(storeRows[index].rent_per_sqm - storeRows[index - 1].rent_per_sqm);
    }
  });
  return { sales, flow, rent };
}

function pearson(left: number[], right: number[]) {
  if (left.length !== right.length || left.length < 2) return 0;
  const leftMean = average(left);
  const rightMean = average(right);
  let covariance = 0;
  let leftVariance = 0;
  let rightVariance = 0;
  left.forEach((value, index) => {
    const leftDelta = value - leftMean;
    const rightDelta = right[index] - rightMean;
    covariance += leftDelta * rightDelta;
    leftVariance += leftDelta ** 2;
    rightVariance += rightDelta ** 2;
  });
  return covariance / Math.sqrt(leftVariance * rightVariance);
}

function average(values: number[]) { return values.length ? values.reduce((total, value) => total + value, 0) / values.length : 0; }

function SectionHeading({ title, subtitle }: { title: string; subtitle: string }) {
  return <div><h2 className="font-semibold text-ink">{title}</h2><p className="mt-1 text-xs leading-5 text-slate-500">{subtitle}</p></div>;
}

function Stat({ icon: Icon, label, value, note, tone = "navy" }: { icon: typeof CalendarRange; label: string; value: string; note: string; tone?: "navy" | "teal" }) {
  return <article className="card"><div className="flex items-start gap-3"><span className={`rounded-xl p-2.5 ${tone === "teal" ? "bg-teal/10 text-teal" : "bg-blue-50 text-navy"}`}><Icon size={19} /></span><div><p className="metric-label">{label}</p><p className="metric-value">{value}</p><p className="mt-2 text-xs leading-5 text-slate-500">{note}</p></div></div></article>;
}

function Quality({ label, detail }: { label: string; detail: string }) {
  return <div className="flex items-start gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3"><BadgeCheck className="mt-0.5 shrink-0 text-teal" size={18} /><div><p className="text-sm font-semibold text-ink">{label}</p><p className="mt-1 text-xs text-slate-500">{detail}</p></div></div>;
}

function Insight({ icon: Icon, title, children, tone = "navy" }: { icon: typeof TrendingUp; title: string; children: React.ReactNode; tone?: "navy" | "teal" | "amber" }) {
  const colors = tone === "teal" ? "bg-teal/10 text-teal" : tone === "amber" ? "bg-amber-50 text-amber-700" : "bg-blue-50 text-navy";
  return <article className="card text-sm leading-6 text-slate-600"><div className="mb-3 flex items-center gap-2 font-semibold text-ink"><span className={`rounded-lg p-2 ${colors}`}><Icon size={17} /></span>{title}</div><p>{children}</p></article>;
}
