"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Building2, CalendarDays, TrendingUp, Users } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Bar, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, decimal, HistoryRow, money } from "@/lib/api";
import { EventGroup, matchesEvent } from "@/components/dashboard-filters";
import { ErrorState, Loading } from "@/components/status";

const EVENT_GROUPS: EventGroup[] = ["all", "black-friday", "natal", "ferias", "maes", "outros"];

export default function StoreDrillThrough() {
  const { storeId } = useParams<{ storeId: string }>();
  const search = useSearchParams();
  const selectedMonth = Number(search.get("month")) || null;
  const quarterValue = Number(search.get("quarter"));
  const selectedQuarter = quarterValue >= 1 && quarterValue <= 4 ? quarterValue : null;
  const eventValue = search.get("event") as EventGroup | null;
  const selectedEvent = eventValue && EVENT_GROUPS.includes(eventValue) ? eventValue : "all";
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  if (history.isPending) return <Loading />;
  if (history.error) return <ErrorState message={history.error.message} />;
  const rows = history.data.filter((row) => row.store_id === storeId);
  if (!rows.length) return <ErrorState message="Loja não encontrada." />;
  const selected = rows.filter((row) =>
    (!selectedMonth || row.month_number === selectedMonth)
    && (!selectedQuarter || Math.ceil(row.month_number / 3) === selectedQuarter)
    && matchesEvent(row.event_name, selectedEvent)
  );
  if (!selected.length) return <ErrorState message="Não há observações para a combinação de filtros recebida." />;
  const average = (key: "sales_per_sqm" | "rent_per_sqm" | "visitor_flow_thousands") => selected.reduce((sum, row) => sum + row[key], 0) / selected.length;
  const name = rows[0].store_name;
  const selectedMonths = new Set(selected.map((row) => row.month_number));
  const context = [selectedMonth ? `mês ${selectedMonth}` : "", selectedQuarter ? `T${selectedQuarter}` : "", selectedEvent !== "all" ? "evento selecionado" : ""].filter(Boolean).join(" · ");
  return <div className="space-y-6">
    <header><Link href="/" className="mb-4 inline-flex items-center gap-2 text-sm font-semibold text-teal"><ArrowLeft size={16} />Voltar à visão executiva</Link><p className="page-kicker">Drill-through de loja</p><h1 className="page-title">{name}</h1><p className="mt-2 text-slate-500">Histórico mensal com o contexto recebido do dashboard{context ? ` · ${context}` : ""}.</p></header>
    <section className="grid gap-4 md:grid-cols-4"><Metric icon={Building2} label="Vendas/m²" value={money(average("sales_per_sqm"))} /><Metric icon={TrendingUp} label="Aluguel/m²" value={money(average("rent_per_sqm"))} /><Metric icon={Users} label="Fluxo" value={`${decimal(average("visitor_flow_thousands"))} mil`} /><Metric icon={CalendarDays} label="Meses no contexto" value={String(selected.length)} /></section>
    <section className="card h-[430px]"><h2 className="font-semibold">Desempenho mensal da loja</h2><p className="mb-4 text-sm text-slate-500">Barras: fluxo · Linha: vendas/m² · contexto selecionado em destaque</p><ResponsiveContainer width="100%" height="88%"><ComposedChart data={rows}><CartesianGrid vertical={false} /><XAxis dataKey="month_name" /><YAxis yAxisId="flow" /><YAxis yAxisId="sales" orientation="right" /><Tooltip formatter={(value, name) => name === "Vendas/m²" ? [money(Number(value)), name] : [`${decimal(Number(value))} mil`, name]} /><Bar yAxisId="flow" dataKey="visitor_flow_thousands" name="Fluxo" fill="#9bd7d6">{rows.map((row) => <Cell key={row.month_number} fill={selectedMonths.has(row.month_number) ? "#0aa4a1" : "#b8dcdf"} />)}</Bar><Line yAxisId="sales" dataKey="sales_per_sqm" name="Vendas/m²" stroke="#103f78" strokeWidth={3} dot={(props: any) => <circle cx={props.cx} cy={props.cy} r={selectedMonths.has(props.payload.month_number) ? 5 : 3} fill={selectedMonths.has(props.payload.month_number) ? "#0aa4a1" : "white"} stroke="#103f78" strokeWidth={2} />} /></ComposedChart></ResponsiveContainer></section>
  </div>;
}

function Metric({ icon: Icon, label, value }: { icon: typeof Building2; label: string; value: string }) {
  return <div className="card flex items-center gap-3"><span className="rounded-full bg-teal/10 p-3 text-teal"><Icon /></span><div><p className="metric-label">{label}</p><p className="metric-value">{value}</p></div></div>;
}
