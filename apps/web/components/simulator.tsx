"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, decimal, HistoryRow, money } from "@/lib/api";
import { ErrorState, Loading } from "./status";

type Simulation = { baseline: { value: number; prediction_interval: number[]; out_of_distribution: boolean }; scenario: { value: number; prediction_interval: number[]; out_of_distribution: boolean }; absolute_difference: number; percentage_difference: number; causal_effect: false };

export function Simulator() {
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  const [storeId, setStoreId] = useState("");
  const [month, setMonth] = useState(12);
  const [change, setChange] = useState(10);
  const [result, setResult] = useState<Simulation | null>(null);
  const [error, setError] = useState("");
  const rows = history.data ?? [];
  const stores = useMemo(() => Array.from(new Map(rows.map((row) => [row.store_id, row.store_name]))), [rows]);
  const selectedStore = storeId || stores[0]?.[0] || "";

  if (history.isPending) return <Loading />;
  if (history.error) return <ErrorState message={history.error.message} />;

  async function simulate() {
    const row = rows.find((item) => item.store_id === selectedStore && item.month_number === month);
    if (!row) return;
    const baseline = { store_id: row.store_id, month_number: row.month_number, rent_per_sqm: row.rent_per_sqm, visitor_flow_thousands: row.visitor_flow_thousands, event_name: row.event_name };
    const scenario = { ...baseline, visitor_flow_thousands: baseline.visitor_flow_thousands * (1 + change / 100) };
    try {
      setError("");
      setResult(await api<Simulation>("/simulations", { method: "POST", body: JSON.stringify({ baseline, scenario }) }));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Não foi possível simular."); }
  }

  return <div className="space-y-6"><header><p className="page-kicker">Cenários controlados</p><h1 className="page-title">Simulador</h1><p className="mt-2 text-slate-500">Compare uma observação com uma alteração de fluxo dentro do domínio do modelo.</p></header>
    <div className="grid gap-6 xl:grid-cols-[420px_1fr]"><section className="card space-y-5"><label className="block text-sm font-medium">Loja<select aria-label="Loja" className="input mt-2" value={selectedStore} onChange={(event) => setStoreId(event.target.value)}>{stores.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label><label className="block text-sm font-medium">Mês<select aria-label="Mês" className="input mt-2" value={month} onChange={(event) => setMonth(Number(event.target.value))}>{Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}</select></label><label className="block text-sm font-medium">Variação do fluxo: {change}%<input aria-label="Variação do fluxo" className="mt-3 w-full accent-teal" type="range" min="-20" max="30" value={change} onChange={(event) => setChange(Number(event.target.value))} /></label><button className="button-primary w-full" onClick={simulate}>Simular cenário</button>{error && <ErrorState message={error} />}</section>
    <section className="card flex min-h-[340px] items-center justify-center">{result ? <div className="w-full max-w-xl text-center"><p className="text-sm font-medium text-slate-500">Diferença prevista</p><p className="mt-3 text-5xl font-bold text-teal">{result.percentage_difference >= 0 ? "+" : ""}{decimal(result.percentage_difference)}%</p><p className="mt-3 text-xl font-semibold">{money(result.absolute_difference)} por m²</p><div className="mx-auto mt-8 grid max-w-md grid-cols-2 gap-3 text-left"><div className="rounded-xl bg-slate-50 p-4"><p className="text-xs text-slate-500">Base</p><p className="mt-1 font-bold">{money(result.baseline.value)}</p></div><div className="rounded-xl bg-teal/10 p-4"><p className="text-xs text-teal">Cenário</p><p className="mt-1 font-bold">{money(result.scenario.value)}</p></div></div><p className="mt-6 text-xs leading-5 text-slate-500">A diferença é associativa e não representa impacto causal garantido.</p></div> : <p className="max-w-sm text-center text-sm leading-6 text-slate-500">Escolha os parâmetros e execute uma simulação. Nenhum cálculo preditivo acontece no navegador.</p>}</section></div>
  </div>;
}

