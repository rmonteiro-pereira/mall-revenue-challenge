"use client";

import { createContext, useContext, useMemo, useState } from "react";

export type EventGroup = "all" | "black-friday" | "natal" | "ferias" | "maes" | "outros";

type FilterState = {
  storeId: string;
  month: number | null;
  event: EventGroup;
  quarter: number | null;
  setStoreId: (value: string) => void;
  setMonth: (value: number | null) => void;
  setEvent: (value: EventGroup) => void;
  setQuarter: (value: number | null) => void;
  toggleStore: (value: string) => void;
  toggleMonth: (value: number) => void;
  clear: () => void;
  activeCount: number;
};

const DashboardFilterContext = createContext<FilterState | null>(null);

export function DashboardFilterProvider({ children }: { children: React.ReactNode }) {
  const [storeId, setStoreId] = useState("");
  const [month, setMonth] = useState<number | null>(null);
  const [event, setEvent] = useState<EventGroup>("all");
  const [quarter, setQuarter] = useState<number | null>(null);
  const value = useMemo<FilterState>(() => ({
    storeId, month, event, quarter, setStoreId, setMonth, setEvent, setQuarter,
    toggleStore: (next) => setStoreId((current) => current === next ? "" : next),
    toggleMonth: (next) => setMonth((current) => current === next ? null : next),
    clear: () => { setStoreId(""); setMonth(null); setEvent("all"); setQuarter(null); },
    activeCount: Number(Boolean(storeId)) + Number(month !== null) + Number(event !== "all") + Number(quarter !== null),
  }), [storeId, month, event, quarter]);
  return <DashboardFilterContext.Provider value={value}>{children}</DashboardFilterContext.Provider>;
}

export function useDashboardFilters() {
  const context = useContext(DashboardFilterContext);
  if (!context) throw new Error("useDashboardFilters must be used inside DashboardFilterProvider");
  return context;
}

export function matchesEvent(eventName: string, group: EventGroup) {
  if (group === "all") return true;
  if (group === "black-friday") return eventName === "Black Friday";
  if (group === "natal") return eventName === "Natal";
  if (group === "ferias") return eventName.toLocaleLowerCase("pt-BR").includes("férias");
  if (group === "maes") return eventName === "Dia das Mães";
  return !["Black Friday", "Natal", "Dia das Mães"].includes(eventName) && !eventName.toLocaleLowerCase("pt-BR").includes("férias");
}
