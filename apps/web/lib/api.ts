export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type HistoryRow = {
  store_id: string;
  store_name: string;
  month_number: number;
  month_name: string;
  event_name: string;
  sales_per_sqm: number;
  rent_per_sqm: number;
  visitor_flow_thousands: number;
};

export type LeaderboardRow = {
  model: string;
  mae: number;
  mae_ci_low: number;
  mae_ci_high: number;
  rmse: number;
  rmse_ci_low: number;
  rmse_ci_high: number;
  unseen_history_rmse: number;
  cold_start_rmse: number;
};

export type ValidationPredictionRow = {
  store_id: string;
  month_number: number;
  sales_per_sqm: number;
  prediction: number;
  residual: number;
  model: string;
  strategy: string;
  model_version: string;
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.message ?? `Falha na API (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const money = (value: number) =>
  new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(value);

export const decimal = (value: number, digits = 1) =>
  new Intl.NumberFormat("pt-BR", { maximumFractionDigits: digits }).format(value);
