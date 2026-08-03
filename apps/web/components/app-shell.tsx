"use client";

import clsx from "clsx";
import {
  BarChart3,
  Bot,
  BrainCircuit,
  ChartNoAxesCombined,
  Gauge,
  RotateCcw,
  ShoppingBag,
  SlidersHorizontal,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { api, HistoryRow } from "@/lib/api";
import { EventGroup, useDashboardFilters } from "./dashboard-filters";

const links = [
  { href: "/", label: "Visão geral", icon: Gauge },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/pca", label: "PCA", icon: ChartNoAxesCombined },
  { href: "/models", label: "Modelos", icon: BrainCircuit },
  { href: "/simulator", label: "Simulador", icon: SlidersHorizontal },
  { href: "/agent", label: "Assistente", icon: Bot },
];

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-3 text-white">
      <div className="rounded-xl border border-white/40 p-2.5"><ShoppingBag size={27} /></div>
      <div className="text-[17px] font-semibold leading-5 tracking-wide">SHOPPING<br />INTELLIGENCE</div>
    </Link>
  );
}

function DashboardFilters() {
  const filters = useDashboardFilters();
  const history = useQuery({ queryKey: ["history"], queryFn: () => api<HistoryRow[]>("/metrics/history") });
  const stores = Array.from(new Map((history.data ?? []).map((row) => [row.store_id, row.store_name])));
  const events: Array<[string, EventGroup]> = [["Todos", "all"], ["Black Friday", "black-friday"], ["Natal", "natal"], ["Férias", "ferias"], ["Dia das Mães", "maes"], ["Outros", "outros"]];
  return (
    <div className="mt-7 flex h-[calc(100vh-112px)] flex-col text-[12px]">
      <h2 className="mb-3 text-sm font-semibold uppercase underline underline-offset-4">Filtros</h2>
      <label className="mb-3 block">Loja<select aria-label="Filtrar por loja" className="filter-select" value={filters.storeId} onChange={(event) => filters.setStoreId(event.target.value)}><option value="">Todos</option>{stores.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label className="mb-3 block">Mês<select aria-label="Filtrar por mês" className="filter-select" value={filters.month ?? ""} onChange={(event) => filters.setMonth(event.target.value ? Number(event.target.value) : null)}><option value="">Jan – Dez</option>{["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"].map((name, index) => <option key={name} value={index + 1}>{name}</option>)}</select></label>
      <fieldset className="mb-3"><legend className="mb-2">Evento/Feriado</legend><div className="grid grid-cols-2 gap-2">
        {events.map(([label, value]) => <button key={value} onClick={() => filters.setEvent(value)} className={clsx("filter-chip", filters.event === value && "filter-chip-active")}>{label}</button>)}
      </div></fieldset>
      <fieldset className="mb-3"><legend className="mb-2">Trimestre</legend><div className="grid grid-cols-3 gap-2">
        {[null, 1, 2, 3, 4].map((value) => <button key={value ?? "all"} onClick={() => filters.setQuarter(value)} className={clsx("filter-chip", filters.quarter === value && "filter-chip-active")}>{value ? `T${value}` : "Todos"}</button>)}
      </div></fieldset>
      <div className="mt-auto space-y-3 pb-2">
        <div className="grid grid-cols-2 gap-2 text-cyan-50">
          {links.slice(1).map(({ href, label, icon: Icon }) => <Link key={href} href={href} title={label} className="flex items-center gap-2 rounded-lg border border-white/15 bg-white/10 px-2 py-2.5 text-[10px] font-semibold transition hover:border-cyan-300 hover:bg-white/20"><Icon size={18} /><span>{label}</span></Link>)}
        </div>
        <button onClick={filters.clear} className="flex w-full items-center justify-center gap-3 rounded-md border border-white/45 py-3 text-sm hover:bg-white/10"><RotateCcw size={17} />Limpar filtros{filters.activeCount > 0 && ` (${filters.activeCount})`}</button>
      </div>
    </div>
  );
}

function StandardNavigation({ pathname }: { pathname: string }) {
  return <nav className="mt-10 grid grid-cols-2 gap-2 lg:grid-cols-1" aria-label="Navegação principal">
    {links.map(({ href, label, icon: Icon }) => <Link key={href} href={href} className={clsx("flex items-center gap-3 rounded-xl px-3 py-3 text-sm transition", pathname === href ? "bg-white text-navy shadow" : "text-cyan-50 hover:bg-white/10")}><Icon size={18} />{label}</Link>)}
  </nav>;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const dashboard = pathname === "/";
  return <div className={clsx("min-h-screen bg-canvas text-ink lg:grid", dashboard ? "lg:h-screen lg:min-h-0 lg:grid-cols-[226px_1fr] lg:overflow-hidden" : "lg:grid-cols-[248px_1fr]")}>
    <aside className={clsx("bg-gradient-to-b from-[#082f61] to-[#06284f] px-5 py-7 text-white", dashboard ? "lg:h-screen lg:overflow-hidden" : "lg:min-h-screen")}><Brand />{dashboard ? <DashboardFilters /> : <StandardNavigation pathname={pathname} />}</aside>
    <main className={clsx("min-w-0", dashboard ? "p-3.5 lg:h-screen lg:overflow-hidden" : "p-5 md:p-8 lg:p-10")}>{children}</main>
  </div>;
}
