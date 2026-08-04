"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { AlertTriangle, ArrowRight, BadgeCheck, CircleGauge, Info } from "lucide-react";
import { api, decimal, HistoryRow, money } from "@/lib/api";
import { ErrorState, Loading } from "./status";

type Prediction = {
  value: number;
  prediction_interval: number[];
  out_of_distribution: boolean;
  model_version: string;
  assumptions: string[];
  limitations: string[];
};
type Simulation = {
  baseline: Prediction;
  scenario: Prediction;
  absolute_difference: number;
  percentage_difference: number;
  causal_effect: false;
};

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

export function Simulator() {
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  const [storeId, setStoreId] = useState("");
  const [month, setMonth] = useState(12);
  const [change, setChange] = useState(10);
  const [result, setResult] = useState<Simulation | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const rows = history.data ?? [];
  const stores = useMemo(() => Array.from(new Map(rows.map((row) => [row.store_id, row.store_name]))), [rows]);
  const selectedStore = storeId || stores[0]?.[0] || "";
  const selectedRow = rows.find((item) => item.store_id === selectedStore && item.month_number === month);
  const scenarioFlow = selectedRow ? selectedRow.visitor_flow_thousands * (1 + change / 100) : 0;

  if (history.isPending) return <Loading />;
  if (history.error) return <ErrorState message={history.error.message} />;

  function invalidate() {
    setResult(null);
    setError("");
  }

  async function simulate() {
    if (!selectedRow) return;
    const baseline = {
      store_id: selectedRow.store_id,
      month_number: selectedRow.month_number,
      rent_per_sqm: selectedRow.rent_per_sqm,
      visitor_flow_thousands: selectedRow.visitor_flow_thousands,
      event_name: selectedRow.event_name,
    };
    const scenario = { ...baseline, visitor_flow_thousands: scenarioFlow };
    try {
      setPending(true);
      setError("");
      setResult(await api<Simulation>("/simulations", { method: "POST", body: JSON.stringify({ baseline, scenario }) }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Não foi possível simular.");
    } finally {
      setPending(false);
    }
  }

  return <div className="mx-auto max-w-[1600px] space-y-6">
    <header><p className="page-kicker">Cenários controlados</p><h1 className="page-title">Simulador</h1><p className="mt-2 max-w-3xl text-slate-500">Compare o baseline condicional do modelo com uma hipótese de fluxo no mesmo mês, preservando aluguel, categoria e contexto da loja.</p></header>

    <div className="grid gap-5 xl:grid-cols-[390px_1fr]">
      <section className="card space-y-5" aria-label="Premissas do cenário">
        <div><h2 className="font-semibold text-ink">Premissas</h2><p className="mt-1 text-xs leading-5 text-slate-500">A loja e o mês selecionam uma observação real como ponto de partida.</p></div>
        <label className="block text-sm font-medium">Loja
          <select aria-label="Loja" className="input mt-2" value={selectedStore} onChange={(event) => { setStoreId(event.target.value); invalidate(); }}>{stores.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select>
        </label>
        <label className="block text-sm font-medium">Mês
          <select aria-label="Mês" className="input mt-2" value={month} onChange={(event) => { setMonth(Number(event.target.value)); invalidate(); }}>{MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}</select>
        </label>
        <label className="block text-sm font-medium">
          <span className="flex items-center justify-between"><span>Variação do fluxo</span><strong className="text-teal">{signed(change)}%</strong></span>
          <input aria-label="Variação do fluxo" className="mt-3 w-full accent-teal" type="range" min="-30" max="50" step="1" value={change} onChange={(event) => { setChange(Number(event.target.value)); invalidate(); }} />
          <span className="mt-1 flex justify-between text-[10px] text-slate-400"><span>−30%</span><span>sem alteração</span><span>+50%</span></span>
        </label>
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
          <div className="flex items-center justify-between"><span className="text-slate-500">Fluxo observado</span><strong>{selectedRow ? `${decimal(selectedRow.visitor_flow_thousands)} mil` : "—"}</strong></div>
          <div className="my-3 border-t border-slate-200" />
          <div className="flex items-center justify-between"><span className="text-slate-500">Fluxo no cenário</span><strong className="text-teal">{selectedRow ? `${decimal(scenarioFlow)} mil` : "—"}</strong></div>
        </div>
        <button className="button-primary w-full" disabled={pending || !selectedRow} onClick={simulate}>{pending ? "Consultando modelo…" : "Simular cenário"}</button>
        {error && <ErrorState message={error} />}
      </section>

      <div className="space-y-5">
        <section className="card min-h-[360px]" data-testid="simulation-result">
          {result && selectedRow ? <SimulationResultView result={result} row={selectedRow} change={change} /> : <EmptySimulation row={selectedRow} scenarioFlow={scenarioFlow} />}
        </section>
        <section className="grid gap-4 md:grid-cols-3">
          <ContextCard label="Venda observada" value={selectedRow ? `${money(selectedRow.sales_per_sqm)}/m²` : "—"} note="Dado histórico; não é o baseline calculado pelo modelo." />
          <ContextCard label="Aluguel mantido" value={selectedRow ? `${money(selectedRow.rent_per_sqm)}/m²` : "—"} note="Premissa igual no baseline e no cenário." />
          <ContextCard label="Contexto observado" value={selectedRow?.event_name ?? "—"} note={`${selectedRow ? MONTHS[selectedRow.month_number - 1] : "Mês"} · mesmo contexto nas duas estimativas.`} />
        </section>
      </div>
    </div>

    <section className="grid gap-4 lg:grid-cols-3">
      <Note icon={CircleGauge} title="O que é calculado">Duas estimativas condicionais para o mesmo mês: uma com o fluxo observado e outra com o fluxo hipotético. O navegador apenas envia as premissas; o cálculo acontece na API.</Note>
      <Note icon={Info} title="Como ler o intervalo">A faixa exibida vem dos resíduos de validação do estimador condicional. É uma banda empírica exploratória e não uma garantia de cobertura futura.</Note>
      <Note icon={AlertTriangle} title="O que não concluir" warning>A diferença é associativa. Ela não afirma que alterar o fluxo causará a mudança estimada em vendas/m², pois fatores não observados podem variar junto.</Note>
    </section>
  </div>;
}

function SimulationResultView({ result, row, change }: { result: Simulation; row: HistoryRow; change: number }) {
  const outOfDistribution = result.baseline.out_of_distribution || result.scenario.out_of_distribution;
  const maxValue = Math.max(result.baseline.prediction_interval[1], result.scenario.prediction_interval[1]);
  return <div className="space-y-6">
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div><p className="text-xs font-semibold uppercase tracking-[0.14em] text-teal">Resultado do modelo condicional</p><h2 className="mt-2 text-2xl font-bold text-ink">{row.store_name} · {MONTHS[row.month_number - 1]}</h2><p className="mt-1 text-sm text-slate-500">Cenário de fluxo {signed(change)}% em relação à observação.</p></div>
      <span className={`inline-flex items-center gap-2 rounded-full px-3 py-2 text-xs font-semibold ${outOfDistribution ? "bg-amber-50 text-amber-700" : "bg-emerald-50 text-emerald-700"}`}>{outOfDistribution ? <AlertTriangle size={15} /> : <BadgeCheck size={15} />}{outOfDistribution ? "Fora da faixa observada" : "Dentro da faixa observada"}</span>
    </div>

    <div className="grid items-stretch gap-3 md:grid-cols-[1fr_auto_1fr]">
      <PredictionCard title="Baseline do modelo" prediction={result.baseline} maxValue={maxValue} />
      <div className="flex items-center justify-center text-slate-300"><ArrowRight className="rotate-90 md:rotate-0" /></div>
      <PredictionCard title="Cenário" prediction={result.scenario} maxValue={maxValue} highlight />
    </div>

    <div className="rounded-xl bg-navy px-5 py-4 text-white">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="text-xs text-cyan-100">Diferença prevista pelo modelo</p><p className="mt-1 text-3xl font-bold">{signed(result.percentage_difference)}%</p></div><p className="text-right text-sm"><strong>{signedMoney(result.absolute_difference)}/m²</strong><br /><span className="text-xs text-cyan-100">entre as duas estimativas</span></p></div>
    </div>
    {outOfDistribution && <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-800">Ao menos uma premissa está fora da amplitude observada no treino. Trate este resultado como extrapolação e reduza a variação antes de usá-lo em decisão.</p>}
  </div>;
}

function PredictionCard({ title, prediction, maxValue, highlight = false }: { title: string; prediction: Prediction; maxValue: number; highlight?: boolean }) {
  const width = maxValue > 0 ? Math.max(5, 100 * prediction.value / maxValue) : 0;
  return <div className={`rounded-xl border p-4 ${highlight ? "border-teal/30 bg-teal/5" : "border-slate-200 bg-slate-50"}`}>
    <p className={`text-xs font-medium ${highlight ? "text-teal" : "text-slate-500"}`}>{title}</p>
    <p className="mt-2 text-2xl font-bold text-ink">{money(prediction.value)}<span className="text-sm font-medium text-slate-400">/m²</span></p>
    <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-200"><div className={`h-full rounded-full ${highlight ? "bg-teal" : "bg-navy"}`} style={{ width: `${width}%` }} /></div>
    <p className="mt-3 text-xs text-slate-500">Banda empírica: {money(prediction.prediction_interval[0])}–{money(prediction.prediction_interval[1])}</p>
  </div>;
}

function EmptySimulation({ row, scenarioFlow }: { row?: HistoryRow; scenarioFlow: number }) {
  return <div className="flex min-h-[310px] flex-col items-center justify-center text-center"><span className="rounded-2xl bg-teal/10 p-4 text-teal"><CircleGauge size={30} /></span><h2 className="mt-5 text-xl font-semibold text-ink">Cenário pronto para calcular</h2><p className="mt-2 max-w-lg text-sm leading-6 text-slate-500">{row ? `O modelo comparará o fluxo observado de ${decimal(row.visitor_flow_thousands)} mil com ${decimal(scenarioFlow)} mil, mantendo as demais premissas.` : "Selecione uma observação válida para construir o cenário."}</p><p className="mt-4 text-xs text-slate-400">Nenhum resultado é antecipado antes da resposta da API.</p></div>;
}

function ContextCard({ label, value, note }: { label: string; value: string; note: string }) {
  return <article className="card"><p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p><p className="mt-2 text-lg font-bold text-ink">{value}</p><p className="mt-2 text-xs leading-5 text-slate-500">{note}</p></article>;
}

function Note({ icon: Icon, title, children, warning = false }: { icon: typeof Info; title: string; children: React.ReactNode; warning?: boolean }) {
  return <article className="card text-sm leading-6 text-slate-600"><div className="mb-3 flex items-center gap-2 font-semibold text-ink"><span className={`rounded-lg p-2 ${warning ? "bg-amber-50 text-amber-700" : "bg-blue-50 text-navy"}`}><Icon size={17} /></span>{title}</div><p>{children}</p></article>;
}

function signed(value: number) { return `${value >= 0 ? "+" : ""}${decimal(value)}`; }
function signedMoney(value: number) { return `${value >= 0 ? "+" : "−"}${money(Math.abs(value))}`; }
