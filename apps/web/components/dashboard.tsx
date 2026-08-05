"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import {
  BarChart3,
  Bot,
  BrainCircuit,
  ChartNoAxesCombined,
  Database,
  Play,
  SlidersHorizontal,
  Tag,
  Users,
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  LabelList,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, decimal, HistoryRow, LeaderboardRow, money } from "@/lib/api";
import { matchesEvent, useDashboardFilters } from "./dashboard-filters";
import { ErrorState, Loading } from "./status";

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
const PIE_COLORS = ["#123e7c", "#17648a", "#0b9d9b", "#2aa7bd", "#7d8c66", "#6d86a9", "#8b6ba4", "#f06f4f", "#e89b4c", "#69bcc4"];

type PcaPayload = {
  loadings: Array<Record<string, string | number>>;
  config: { interpretation: string };
};

type SimulationResult = {
  baseline: { value: number };
  scenario: { value: number };
  absolute_difference: number;
  percentage_difference: number;
  causal_effect: false;
};

type PredictionResult = {
  value: number;
  prediction_interval: [number, number];
  model_version: string;
  out_of_distribution: boolean;
};

type MonthlyPoint = {
  month: string;
  monthNumber: number;
  eventName: string;
  vendas: number;
  aluguel: number;
  fluxo: number;
};

export function Dashboard() {
  const filters = useDashboardFilters();
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<LeaderboardRow[]>("/models/leaderboard") });
  const metadata = useQuery({ queryKey: ["metadata"], queryFn: () => api<{ model?: { final_holdout?: { mae: number } } }>("/metadata") });
  const pca = useQuery({ queryKey: ["pca"], queryFn: () => api<PcaPayload>("/analytics/pca") });
  const prediction = useQuery({
    queryKey: ["future-dashboard-prediction", filters.storeId],
    enabled: Boolean(history.data?.length),
    queryFn: async () => {
      const available = (history.data ?? []).filter((row) =>
        !filters.storeId || row.store_id === filters.storeId
      );
      if (!available.length) return null;
      const latestByStore = new Map<string, HistoryRow>();
      for (const row of available.sort((a, b) => a.month_number - b.month_number)) {
        latestByStore.set(row.store_id, row);
      }
      const baselines = Array.from(latestByStore.values());
      const points = await Promise.all([1].map(async (futureMonth, index) => {
        const results = await Promise.all(baselines.map((row) => api<PredictionResult>("/predictions", {
          method: "POST",
          body: JSON.stringify({
            store_id: row.store_id,
            month_number: futureMonth,
            rent_per_sqm: row.rent_per_sqm,
            event_name: "Sem evento especial",
            forecast_horizon: 1,
          }),
        })));
        return {
          month: `${MONTHS[futureMonth - 1]} +1`,
          monthNumber: 13 + index,
          value: mean(results.map((result) => result.value)),
          interval: [
            mean(results.map((result) => result.prediction_interval[0])),
            mean(results.map((result) => result.prediction_interval[1])),
          ] as [number, number],
          outOfDistribution: results.some((result) => result.out_of_distribution),
          modelVersion: results[0]?.model_version ?? "",
        };
      }));
      return {
        points,
        value: points[0].value,
        interval: points[0].interval,
        outOfDistribution: points.some((point) => point.outOfDistribution),
        modelVersion: points[0].modelVersion,
      };
    },
  });
  const [flowChange, setFlowChange] = useState(10);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [simulationPending, setSimulationPending] = useState(false);
  const [simulationError, setSimulationError] = useState("");

  if (history.isPending || models.isPending || pca.isPending) return <Loading />;
  if (history.error || models.error || pca.error || metadata.error) {
    return <ErrorState message={(history.error ?? models.error ?? pca.error ?? metadata.error)?.message ?? "Falha ao carregar."} />;
  }

  const rows = history.data;
  const contextualRows = rows.filter((row) =>
    (!filters.storeId || row.store_id === filters.storeId)
    && matchesEvent(row.event_name, filters.event)
    && (!filters.quarter || Math.ceil(row.month_number / 3) === filters.quarter)
  );
  const filteredRows = contextualRows.filter((row) => !filters.month || row.month_number === filters.month);
  const metricRows = filteredRows;
  const selectedContextMonths = new Set(metricRows.map((row) => row.month_number));
  const hasTemporalContext = filters.month !== null || filters.quarter !== null || filters.event !== "all";
  if (!metricRows.length) {
    return <div className="mx-auto max-w-[1600px] space-y-4 text-[#0b2450]"><header className="px-2"><h1 className="text-[32px] font-bold tracking-tight">Shopping Intelligence <span className="font-normal">|</span> Visão Executiva</h1><p className="text-[15px] text-slate-600">Desempenho histórico, estrutura multivariada e modelo publicado</p></header><section className="executive-card flex min-h-[260px] flex-col items-center justify-center p-8 text-center"><h2 className="text-xl font-bold">Nenhuma observação nessa combinação</h2><p className="mt-2 max-w-xl text-sm text-slate-600">Os filtros selecionados não coexistem nos dados disponíveis. Ajuste o mês, trimestre ou evento para voltar a um recorte observado.</p><button onClick={filters.clear} className="mt-5 rounded-md bg-navy px-5 py-2.5 text-sm font-semibold text-white">Limpar filtros</button></section></div>;
  }
  const monthly = buildMonthly(metricRows);
  const seasonalityMonthly = buildMonthly(rows.filter((row) =>
    !filters.storeId || row.store_id === filters.storeId
  ));
  const availableMonthly = monthly.filter((point) => point.vendas > 0 || point.fluxo > 0);
  const forecastReferenceRows = rows.filter((row) =>
    !filters.storeId || row.store_id === filters.storeId
  );
  const forecastCutoffNumber = Math.max(...forecastReferenceRows.map((row) => row.month_number));
  const forecastCutoffRows = forecastReferenceRows.filter((row) => row.month_number === forecastCutoffNumber);
  const forecastCutoff = {
    month: MONTHS[forecastCutoffNumber - 1],
    monthNumber: forecastCutoffNumber,
    eventName: forecastCutoffRows[0]?.event_name ?? "Sem observação",
    vendas: mean(forecastCutoffRows.map((row) => row.sales_per_sqm)),
    aluguel: mean(forecastCutoffRows.map((row) => row.rent_per_sqm)),
    fluxo: forecastCutoffRows.reduce((sum, row) => sum + row.visitor_flow_thousands, 0),
  };
  const forecastAnchorMonth = forecastCutoff.month;
  const salesTimeline = [
    ...seasonalityMonthly.map((point) => ({
      ...point,
      real: point.vendas > 0 ? point.vendas : null,
      forecast: point.monthNumber === forecastCutoffNumber ? point.vendas : null,
      forecastLabel: null,
      isForecastBaseline: point.monthNumber === forecastCutoffNumber,
    })),
    ...(prediction.data?.points ?? []).map((point) => ({
      ...point,
      eventName: "Sem evento especial",
      vendas: 0,
      aluguel: 0,
      fluxo: 0,
      real: null,
      forecast: point.value,
      forecastLabel: point.value,
      isForecastBaseline: false,
    })),
  ];
  const stores = buildStores(metricRows);
  const averageSales = mean(metricRows.map((row) => row.sales_per_sqm));
  const averageRent = mean(metricRows.map((row) => row.rent_per_sqm));
  const totalFlow = metricRows.reduce((sum, row) => sum + row.visitor_flow_thousands, 0);
  const champion = models.data[0];
  const storeTotal = stores.reduce((sum, item) => sum + item.vendas, 0) || 1;
  const participation = stores.map((store) => ({ ...store, share: 100 * store.vendas / storeTotal }));
  const salesTrend = trend(availableMonthly, "vendas");
  const rentTrend = trend(availableMonthly, "aluguel");
  const flowTrend = trend(availableMonthly, "fluxo");
  const storeCount = new Set(metricRows.map((row) => row.store_id)).size;
  const comparisons = buildStoreComparisons(metricRows).slice(0, 5);
  const pcaHighlights = topPcaLoadings(pca.data.loadings);
  const storeAxisMaximum = Math.ceil(Math.max(...stores.map((store) => store.vendas), 1) * 1.12 / 100) * 100;

  async function simulate() {
    const desiredMonth = filters.month ?? 12;
    const baselineRow = metricRows.find((row) => row.month_number === desiredMonth) ?? metricRows[0];
    if (!baselineRow) return;
    const baseline = {
      store_id: baselineRow.store_id,
      month_number: baselineRow.month_number,
      rent_per_sqm: baselineRow.rent_per_sqm,
      visitor_flow_thousands: baselineRow.visitor_flow_thousands,
      event_name: baselineRow.event_name,
    };
    const scenario = {
      ...baseline,
      visitor_flow_thousands: baseline.visitor_flow_thousands * (1 + flowChange / 100),
    };
    setSimulationPending(true);
    setSimulationError("");
    try {
      setSimulation(await api<SimulationResult>("/simulations", {
        method: "POST",
        body: JSON.stringify({ baseline, scenario }),
      }));
    } catch (error) {
      setSimulationError(error instanceof Error ? error.message : "Não foi possível simular.");
    } finally {
      setSimulationPending(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-2 text-[#0b2450] xl:h-full">
      <header className="flex h-[66px] items-start justify-between px-2">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-[32px] font-bold leading-tight tracking-tight">Shopping Intelligence <span className="font-normal">|</span> Visão Executiva</h1>
            {filters.activeCount > 0 && <button onClick={filters.clear} className="rounded-full bg-teal/10 px-3 py-1 text-[10px] font-semibold text-teal">{filters.activeCount} filtro(s) ativo(s) ×</button>}
          </div>
          <p className="text-[15px] text-slate-600">Desempenho histórico, estrutura multivariada e modelo publicado</p>
        </div>
        <div className="pt-1 text-right text-[10px] leading-5 text-slate-600">
          <p>Período disponível: janeiro–dezembro</p>
          <p>Fonte: camada Gold · dashboard_metrics.parquet</p>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-2 lg:grid-cols-3 xl:grid-cols-6">
        <Metric icon={BarChart3} label="Vendas/m² média" value={money(averageSales)} note={salesTrend} />
        <Metric icon={Tag} label="Aluguel/m² médio" value={money(averageRent)} note={rentTrend} />
        <Metric icon={Users} label="Fluxo registrado" value={`${decimal(totalFlow)} mil`} note={flowTrend} />
        <Metric testId="forecast-kpi" icon={ChartNoAxesCombined} label={`Previsão · ${prediction.data?.points[0].month ?? "próximo mês"}`} value={prediction.data ? `${money(prediction.data.value)}/m²` : "Calculando…"} note={prediction.data ? `Faixa residual 95% ${money(prediction.data.interval[0])}–${money(prediction.data.interval[1])}${prediction.data.outOfDistribution ? " · fora do domínio" : ""}` : "Aluguel informado e histórico até o mês anterior"} />
        <Metric icon={Database} label="Registros no contexto" value={String(metricRows.length)} note={`${storeCount} loja(s) distinta(s) após os filtros`} />
        <Metric icon={BrainCircuit} label="MAE holdout (out–dez)" value={metadata.data?.model?.final_holdout ? moneyOneDecimal(metadata.data.model.final_holdout.mae) : "—"} note={`Seleção: ${moneyOneDecimal(champion.mae)} · ${champion.model.replaceAll("_", " ")}`} />
      </section>

      <section className="grid gap-2 xl:h-[448px] xl:grid-cols-[1.55fr_1.05fr_.78fr] xl:grid-rows-[244px_196px]">
        <Panel title="Vendas/m² por Mês" subtitle={filters.month ? `Contexto anual · ${MONTHS[filters.month - 1]} destacado · previsão de um passo após ${forecastCutoff.month}` : hasTemporalContext ? `Contexto anual · meses do recorte destacados · previsão de um passo após ${forecastCutoff.month}` : `Histórico disponível até ${forecastCutoff.month} · previsão de um passo com informações até o mês anterior`} className="h-[244px] xl:h-full">
          <div className="mt-1 flex gap-4 text-[8px]"><span><i className="mr-1 inline-block h-0.5 w-5 bg-[#103f99]" />Histórico</span><span><i className="mr-1 inline-block w-5 border-t-2 border-dashed border-teal" />Previsão do modelo</span></div>
          <div data-testid="sales-timeline" className="h-[82%]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={salesTimeline} margin={{ top: 18, left: -12, right: 12, bottom: -5 }} accessibilityLayer={false}>
              <CartesianGrid vertical={false} stroke="#e5e7eb" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 9 }} axisLine={false} tickLine={false} domain={["auto", "auto"]} />
              <Tooltip cursor={false} formatter={(value) => money(Number(value))} contentStyle={tooltipStyle} />
              <ReferenceLine x={forecastAnchorMonth} stroke="#94a3b8" strokeDasharray="3 3" />
              <Line type="monotone" dataKey="real" name="Histórico" stroke="#103f99" strokeWidth={2.5} isAnimationActive={false} dot={(props: any) => props.payload.real == null ? null : <circle data-testid={`sales-point-${props.payload.monthNumber}`} cx={props.cx} cy={props.cy} r={selectedContextMonths.has(props.payload.monthNumber) && hasTemporalContext ? 5 : 3} fill={selectedContextMonths.has(props.payload.monthNumber) && hasTemporalContext ? "#08a4a2" : "#103f99"} className="cursor-pointer" onClick={() => filters.toggleMonth(props.payload.monthNumber)} />}>
                <LabelList dataKey="real" position="top" fontSize={8} formatter={(value: unknown) => decimal(Number(value), 0)} />
              </Line>
              <Line type="monotone" dataKey="forecast" name="Previsão do modelo" stroke="#079a9b" strokeWidth={2.5} strokeDasharray="6 4" isAnimationActive={false} dot={(props: any) => props.payload.isForecastBaseline && !props.payload.real ? <circle cx={props.cx} cy={props.cy} r={3} fill="white" stroke="#079a9b" strokeWidth={2} /> : props.payload.monthNumber <= 12 ? null : <circle cx={props.cx} cy={props.cy} r={3} fill="#079a9b" />} connectNulls={false}>
                <LabelList dataKey="forecastLabel" position="top" fill="#079a9b" fontSize={8} formatter={(value: unknown) => decimal(Number(value), 0)} />
              </Line>
            </LineChart>
          </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Desempenho por Loja" subtitle="Média observada de vendas/m²" className="h-[244px] xl:h-full">
          <ResponsiveContainer width="100%" height="84%">
            <ComposedChart data={stores} margin={{ left: -20, right: 4, top: 8, bottom: 4 }} accessibilityLayer={false}>
              <CartesianGrid vertical={false} stroke="#e5e7eb" />
              <XAxis dataKey="loja" tick={{ fontSize: 8 }} tickFormatter={shortStoreName} angle={-32} textAnchor="end" height={54} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 9 }} axisLine={false} tickLine={false} domain={[0, storeAxisMaximum]} />
              <Tooltip cursor={false} formatter={(value) => money(Number(value))} contentStyle={tooltipStyle} />
              <Bar dataKey="vendas" name="Vendas/m²" fill="#103f78" radius={[2, 2, 0, 0]} maxBarSize={52} isAnimationActive={false} onClick={(data: any) => filters.toggleStore(data.storeId)} className="cursor-pointer" />
            </ComposedChart>
          </ResponsiveContainer>
          {filters.storeId && <Link className="float-right -mt-1 text-[9px] font-semibold text-blue-700 underline" href={`/stores/${filters.storeId}?month=${filters.month ?? ""}&quarter=${filters.quarter ?? ""}&event=${filters.event}`}>Abrir detalhe da loja →</Link>}
        </Panel>

        <div className="grid gap-2 xl:row-span-2 xl:grid-rows-[150px_1fr]">
          <Panel title="Leitura do PCA" icon={ChartNoAxesCombined} className="h-[150px] xl:h-full">
            <ul className="mt-2 space-y-1.5 text-[10px] leading-4 text-slate-700">
              {pcaHighlights.map((item) => <li key={item.variable}><strong>{item.variable}:</strong> carga {decimal(item.loading, 3)} em PC1</li>)}
            </ul>
            <p className="mt-2 text-[8px] text-slate-400">Cargas publicadas em pca/loadings.csv</p>
          </Panel>
          <Panel title="Simulação pelo Modelo" icon={SlidersHorizontal} className="min-h-[290px] xl:h-full">
            <label className="mt-3 block text-[11px]">Variação do fluxo: <strong>{flowChange}%</strong>
              <input aria-label="Variação do fluxo no dashboard" className="mt-2 w-full accent-teal" type="range" min="-20" max="30" value={flowChange} onChange={(event) => { setFlowChange(Number(event.target.value)); setSimulation(null); }} />
            </label>
            <button onClick={simulate} disabled={simulationPending} className="mt-3 flex w-full items-center justify-center gap-2 rounded-md bg-navy px-3 py-2 text-[11px] font-semibold text-white disabled:opacity-50"><Play size={13} />{simulationPending ? "Calculando…" : "Calcular com a API"}</button>
            <div className="mt-3 min-h-[80px] rounded-lg border border-dashed border-teal p-3 text-center">
              {simulation ? <><p className="text-[10px] text-slate-500">Diferença prevista pelo modelo publicado</p><p className="mt-1 text-xl font-bold text-teal">{signed(simulation.percentage_difference)}%</p><p className="text-[9px] text-slate-500">{money(simulation.baseline.value)} → {money(simulation.scenario.value)}/m²</p></> : <p className="pt-4 text-[10px] leading-4 text-slate-500">Nenhum impacto é exibido antes de consultar o endpoint de simulação.</p>}
            </div>
            {simulationError && <p className="mt-2 text-[9px] text-red-600">{simulationError}</p>}
            <p className="mt-2 text-center text-[8px] text-slate-400">Cenário associativo; não representa efeito causal.</p>
          </Panel>
        </div>

        <Panel title="Fluxo x Vendas" className="h-[196px] xl:h-full">
          <div data-testid="flow-sales-chart" className="h-[91%]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={availableMonthly} margin={{ top: 18, left: -16, right: -8, bottom: -8 }} accessibilityLayer={false}>
              <CartesianGrid vertical={false} stroke="#e5e7eb" />
              <XAxis dataKey="month" tick={{ fontSize: 9 }} axisLine={false} tickLine={false} />
              <YAxis yAxisId="left" tick={{ fontSize: 8 }} axisLine={false} tickLine={false} />
              <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 8 }} axisLine={false} tickLine={false} />
              <Tooltip cursor={false} contentStyle={tooltipStyle} />
              <Bar yAxisId="left" dataKey="fluxo" name="Fluxo (mil)" fill="#13a4a1" radius={[2, 2, 0, 0]} maxBarSize={56} isAnimationActive={false} onClick={(data: any) => filters.toggleMonth(data.monthNumber)} className="cursor-pointer">
                <LabelList dataKey="fluxo" position="insideBottom" fill="#ffffff" fontSize={8} formatter={(value: unknown) => decimal(Number(value), 0)} />
              </Bar>
              <Line yAxisId="right" type="monotone" dataKey="vendas" name="Vendas/m²" stroke="#103f99" strokeWidth={2} dot={(props: any) => <circle data-testid={`flow-sales-point-${props.payload.monthNumber}`} cx={props.cx} cy={props.cy} r={3} fill="white" stroke="#103f99" strokeWidth={2} className="cursor-pointer" onClick={() => filters.toggleMonth(props.payload.monthNumber)} />} isAnimationActive={false}>
                <LabelList dataKey="vendas" position="top" fill="#103f99" fontSize={8} formatter={(value: unknown) => decimal(Number(value), 0)} />
              </Line>
            </ComposedChart>
          </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Sazonalidade Observada" subtitle="Índice 100 = média anual da loja; seleção apenas destacada" className="h-[196px] xl:h-full">
          <ObservedSeasonality monthly={seasonalityMonthly} selectedMonths={hasTemporalContext ? selectedContextMonths : new Set<number>()} onSelect={filters.toggleMonth} />
        </Panel>
      </section>

      <section className="grid gap-2 xl:h-[202px] xl:grid-cols-[.86fr_1.5fr_.98fr]">
        <Panel title="Índice relativo por loja" className="h-[202px] xl:h-full">
          <div className="flex h-[158px] items-center gap-2">
            <div className="relative h-[142px] w-[142px] shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={participation} dataKey="share" nameKey="loja" innerRadius={42} outerRadius={66} paddingAngle={0} onClick={(data: any) => filters.toggleStore(data.storeId)} className="cursor-pointer" isAnimationActive={false}>
                    {participation.map((item, index) => <Cell className="store-pie-sector" key={item.storeId} fill={PIE_COLORS[index % PIE_COLORS.length]} stroke="#ffffff" strokeWidth={1} />)}
                  </Pie>
                  <Tooltip cursor={false} formatter={(value) => `${decimal(Number(value), 1)}%`} contentStyle={tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-center text-[9px]"><span><strong className="text-base">100%</strong><br />base relativa</span></div>
            </div>
            <ol className="grid min-w-0 flex-1 grid-cols-2 gap-x-2 text-[8px] leading-[15px]">
              {participation.map((item, index) => <li key={item.loja}><button title={`Filtrar por ${item.loja}`} onClick={() => filters.toggleStore(item.storeId)} className={`w-full truncate text-left ${filters.storeId === item.storeId ? "font-bold text-teal" : ""}`}><i className="mr-1 inline-block h-2 w-2 rounded-full" style={{ backgroundColor: PIE_COLORS[index % PIE_COLORS.length] }} />{item.loja} <strong className="float-right">{decimal(item.share, 1)}%</strong></button></li>)}
            </ol>
          </div>
        </Panel>

        <Panel title="Comparativo Observado por Loja" className="h-[202px] p-0 xl:h-full">
          <table className="w-full text-left text-[9px]">
            <thead className="bg-[#103f78] text-white"><tr><th className="px-3 py-2">Loja</th><th className="px-3">Vendas/m²</th><th className="px-3">Aluguel/m²</th><th className="px-3">Fluxo médio (mil)</th><th className="px-3">Vendas vs média</th></tr></thead>
            <tbody>{comparisons.map((row, index) => <tr key={row.storeId} className={index % 2 ? "bg-slate-50" : "bg-white"}><td className="border-b border-slate-100 px-3 py-1.5 font-medium">{row.loja}</td><td className="border-b border-slate-100 px-3">{money(row.vendas)}</td><td className="border-b border-slate-100 px-3">{money(row.aluguel)}</td><td className="border-b border-slate-100 px-3">{decimal(row.fluxo)}</td><td className={`border-b border-slate-100 px-3 ${row.delta >= 0 ? "text-emerald-700" : "text-red-700"}`}>{signed(row.delta)}%</td></tr>)}</tbody>
          </table>
          <p className="px-3 pt-2 text-[8px] text-slate-400">Ordenado por vendas/m²; valores calculados apenas das observações no contexto atual.</p>
        </Panel>

        <Panel title="Modelo e Assistente" icon={Bot} className="h-[202px] xl:h-full">
          <div className="mt-2 rounded-lg bg-gradient-to-r from-[#e7f7f7] to-[#d5eef1] px-4 py-3 text-[11px] leading-5 text-slate-800">
            <p><strong>{champion.model.replaceAll("_", " ")}</strong> é o modelo publicado.</p>
            <p>MAE no holdout final (out–dez): <strong>{metadata.data?.model?.final_holdout ? moneyOneDecimal(metadata.data.model.final_holdout.mae) : "—"}</strong></p>
            <p>MAE nas janelas de seleção: {moneyOneDecimal(champion.mae)} ({moneyOneDecimal(champion.mae_ci_low)}–{moneyOneDecimal(champion.mae_ci_high)})</p>
          </div>
          <Link href="/agent" className="mt-3 flex items-center justify-center gap-2 rounded-md border border-teal px-3 py-2 text-[10px] font-semibold text-teal hover:bg-teal/5"><Bot size={13} />Abrir assistente com dados da API</Link>
        </Panel>
      </section>
    </div>
  );
}

function ObservedSeasonality({ monthly, selectedMonths, onSelect }: { monthly: MonthlyPoint[]; selectedMonths: Set<number>; onSelect: (month: number) => void }) {
  const salesAverage = mean(monthly.map((item) => item.vendas).filter(Boolean));
  const flowAverage = mean(monthly.map((item) => item.fluxo).filter(Boolean));
  return <div className="mt-2 grid grid-cols-[70px_repeat(12,1fr)] gap-[2px] text-center text-[8px]">
    <span />{monthly.map((item) => <button key={item.monthNumber} onClick={() => onSelect(item.monthNumber)} title={`${item.month}: ${item.eventName}`} className={selectedMonths.has(item.monthNumber) ? "font-bold text-teal" : "font-semibold"}>{item.month}</button>)}
    <span className="self-center text-left">Vendas</span>{monthly.map((item) => <SeasonCell testId={`season-sales-${item.monthNumber}`} key={`sales-${item.monthNumber}`} value={indexValue(item.vendas, salesAverage)} month={item.monthNumber} event={item.eventName} selected={selectedMonths.has(item.monthNumber)} onSelect={onSelect} />)}
    <span className="self-center text-left">Fluxo</span>{monthly.map((item) => <SeasonCell testId={`season-flow-${item.monthNumber}`} key={`flow-${item.monthNumber}`} value={indexValue(item.fluxo, flowAverage)} month={item.monthNumber} event={item.eventName} selected={selectedMonths.has(item.monthNumber)} onSelect={onSelect} />)}
    <span className="self-center text-left">Evento</span>{monthly.map((item) => <button key={`event-${item.monthNumber}`} onClick={() => onSelect(item.monthNumber)} title={item.eventName} className={`truncate px-0.5 py-2 text-[7px] ${selectedMonths.has(item.monthNumber) ? "bg-teal text-white" : "bg-slate-100"}`}>{eventShort(item.eventName)}</button>)}
  </div>;
}

function SeasonCell({ value, month, event, selected, onSelect, testId }: { value: number; month: number; event: string; selected: boolean; onSelect: (month: number) => void; testId?: string }) {
  const opacity = Math.min(0.9, Math.max(0.12, value / 145));
  return <button data-testid={testId} onClick={() => onSelect(month)} title={`Índice ${value} · ${event}`} className={`py-2 font-semibold ${selected ? "ring-2 ring-inset ring-navy" : ""}`} style={{ backgroundColor: `rgba(10, 164, 161, ${opacity})`, color: opacity > 0.62 ? "white" : "#0b2450" }}>{value || "–"}</button>;
}

function buildMonthly(rows: HistoryRow[]): MonthlyPoint[] {
  return Array.from({ length: 12 }, (_, index) => {
    const monthRows = rows.filter((row) => row.month_number === index + 1);
    return {
      month: MONTHS[index],
      monthNumber: index + 1,
      eventName: monthRows[0]?.event_name ?? "Sem observação",
      vendas: mean(monthRows.map((row) => row.sales_per_sqm)),
      aluguel: mean(monthRows.map((row) => row.rent_per_sqm)),
      fluxo: monthRows.reduce((sum, row) => sum + row.visitor_flow_thousands, 0),
    };
  });
}

function buildStores(rows: HistoryRow[]) {
  return Object.values(rows.reduce<Record<string, { storeId: string; loja: string; sales: number[] }>>((acc, row) => {
    const current = acc[row.store_id] ?? { storeId: row.store_id, loja: row.store_name, sales: [] };
    current.sales.push(row.sales_per_sqm);
    acc[row.store_id] = current;
    return acc;
  }, {})).map((store) => ({ storeId: store.storeId, loja: store.loja, vendas: mean(store.sales) })).sort((a, b) => b.vendas - a.vendas);
}

function buildStoreComparisons(rows: HistoryRow[]) {
  const overall = mean(rows.map((row) => row.sales_per_sqm));
  const grouped = rows.reduce<Record<string, { storeId: string; loja: string; sales: number[]; rent: number[]; flow: number[] }>>((acc, row) => {
    const current = acc[row.store_id] ?? { storeId: row.store_id, loja: row.store_name, sales: [], rent: [], flow: [] };
    current.sales.push(row.sales_per_sqm); current.rent.push(row.rent_per_sqm); current.flow.push(row.visitor_flow_thousands); acc[row.store_id] = current; return acc;
  }, {});
  return Object.values(grouped).map((item) => {
    const vendas = mean(item.sales);
    return { storeId: item.storeId, loja: item.loja, vendas, aluguel: mean(item.rent), fluxo: mean(item.flow), delta: overall ? 100 * (vendas - overall) / overall : 0 };
  }).sort((a, b) => b.vendas - a.vendas);
}

function topPcaLoadings(loadings: Array<Record<string, string | number>>) {
  return loadings.map((row) => ({ variable: pcaLabel(String(row.variable)), loading: Number(row.PC1) })).sort((a, b) => Math.abs(b.loading) - Math.abs(a.loading)).slice(0, 3);
}

function pcaLabel(variable: string) {
  const labels: Record<string, string> = { sales_per_sqm: "Vendas/m²", rent_per_sqm: "Aluguel/m²", visitor_flow_thousands: "Fluxo de visitantes", month_sin: "Sazonalidade (seno)", month_cos: "Sazonalidade (cosseno)" };
  return labels[variable] ?? variable;
}

function trend(points: MonthlyPoint[], key: "vendas" | "aluguel" | "fluxo") {
  const available = points.filter((point) => point[key] > 0);
  if (available.length < 2) return "Sem período anterior no contexto";
  const current = available.at(-1)!;
  const previous = available.at(-2)!;
  const difference = previous[key] ? 100 * (current[key] - previous[key]) / previous[key] : 0;
  return `${signed(difference)}% vs ${previous.month}`;
}

function shortStoreName(name: string) {
  const labels: Record<string, string> = {
    "Joias Elegance": "Joias Eleg.",
    "Sabor Gourmet": "Sabor Gour.",
    "Calçados Prime": "Calçados",
    "Brinquedo Mania": "Brinquedos",
    "Livraria Horizonte": "Livraria",
  };
  return labels[name] ?? name;
}

function mean(values: number[]) {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0;
}

function indexValue(value: number, average: number) {
  return value && average ? Math.round(100 * value / average) : 0;
}

function signed(value: number) {
  return `${value >= 0 ? "+" : ""}${decimal(value, 1)}`;
}

function moneyOneDecimal(value: number) {
  return `R$ ${decimal(value, 1)}`;
}

function eventShort(event: string) {
  const replacements: Record<string, string> = { "Black Friday": "Black", "Dia das Mães": "Mães", "Dia dos Pais": "Pais", "Dia das Crianças": "Crianças", "Dia dos Namorados / Festas Juninas": "Nam./Jun.", "Férias de verão": "Férias", "Desconto de inverno": "Inverno", "Setembro de compras": "Setembro", "Sem evento especial": "Nenhum" };
  return replacements[event] ?? event;
}

const tooltipStyle = { borderRadius: 8, borderColor: "#dbe3ed", fontSize: 11 };

function Panel({ title, subtitle, icon: Icon, className = "", children }: { title: string; subtitle?: string; icon?: typeof Bot; className?: string; children: React.ReactNode }) {
  return <section className={`executive-card overflow-hidden p-3 ${className}`}><div className="flex items-center gap-2">{Icon && <span className="rounded-full bg-teal p-1.5 text-white"><Icon size={15} /></span>}<div><h2 className="text-[14px] font-bold leading-4">{title}</h2>{subtitle && <p className="text-[9px] text-slate-500">{subtitle}</p>}</div></div>{children}</section>;
}

function Metric({ icon: Icon, label, value, note, testId }: { icon: typeof Bot; label: string; value: string; note: string; testId?: string }) {
  return <div data-testid={testId} className="executive-card flex h-[96px] items-center gap-3 px-4"><span className="rounded-full bg-gradient-to-br from-[#0aa8a1] to-[#17608a] p-3 text-white shadow"><Icon size={23} /></span><div className="min-w-0"><p className="truncate text-[11px] font-semibold text-slate-700">{label}</p><p className="mt-1 truncate text-[20px] font-bold text-[#0b2450]">{value}</p><p className="mt-1 text-[8px] leading-3 text-slate-500">{note}</p></div></div>;
}
