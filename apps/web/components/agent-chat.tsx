"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { Bot, Send } from "lucide-react";
import { api } from "@/lib/api";

type AgentResponse = {
  answer: string;
  answer_type: string;
  evidence: Array<Record<string, unknown>>;
  limitations: string[];
  request_id: string;
  tool_calls: Array<{ name: string }>;
};

type Exchange = {
  id: string;
  query: string;
  response?: AgentResponse;
  error?: string;
  pending: boolean;
};

const TOOL_LABELS: Record<string, string> = {
  query_business_metrics: "consulta analítica",
  predict_sales: "modelo preditivo",
  simulate_scenario: "simulação do modelo",
  compare_scenarios: "comparação de cenários",
  explain_prediction: "explicabilidade do modelo",
  get_model_performance: "validação do modelo",
  get_pca_analysis: "análise de componentes principais",
  get_eda_summary: "análise exploratória",
  get_data_limitations: "documentação dos dados",
};

export function AgentChat() {
  const [query, setQuery] = useState("Qual é o MAE do modelo selecionado?");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const historyRef = useRef<HTMLDivElement>(null);
  const pending = exchanges.some((exchange) => exchange.pending);

  useEffect(() => {
    const history = historyRef.current;
    if (history) history.scrollTop = history.scrollHeight;
  }, [exchanges]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const sentQuery = query.trim();
    if (sentQuery.length < 2 || pending) return;

    const exchangeId = crypto.randomUUID();
    setExchanges((current) => [
      ...current,
      { id: exchangeId, query: sentQuery, pending: true },
    ]);
    setQuery("");

    try {
      const response = await api<AgentResponse>("/agent/query", {
        method: "POST",
        body: JSON.stringify({
          query: sentQuery,
          history: exchanges.flatMap((exchange) => [
            { role: "user", content: exchange.query },
            ...(exchange.response
              ? [{ role: "assistant", content: exchange.response.answer }]
              : []),
          ]).slice(-12),
        }),
      });
      setExchanges((current) =>
        current.map((exchange) =>
          exchange.id === exchangeId
            ? { ...exchange, response, pending: false }
            : exchange,
        ),
      );
    } catch (caught) {
      const error =
        caught instanceof Error
          ? caught.message
          : "Não foi possível consultar o assistente.";
      setExchanges((current) =>
        current.map((exchange) =>
          exchange.id === exchangeId
            ? { ...exchange, error, pending: false }
            : exchange,
        ),
      );
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="page-kicker">Ferramentas determinísticas</p>
        <h1 className="page-title">Assistente preditivo</h1>
        <p className="mt-2 text-slate-500">
          O modelo interpreta e redige; fatos e previsões vêm das ferramentas da API.
        </p>
      </header>

      <div className="card mx-auto max-w-4xl p-0">
        <div className="flex items-center gap-3 border-b p-5">
          <span className="rounded-xl bg-teal/10 p-2 text-teal"><Bot /></span>
          <div>
            <p className="font-semibold">Shopping Intelligence</p>
            <p className="text-xs text-slate-500">Histórico, modelos, PCA e cenários</p>
          </div>
        </div>

        <div
          ref={historyRef}
          data-testid="conversation-history"
          className="chat-scrollbar h-[min(58vh,560px)] min-h-[320px] space-y-4 overflow-y-auto p-6"
        >
          {exchanges.length === 0 ? (
            <div className="flex h-[260px] items-center justify-center text-center text-sm text-slate-500">
              Pergunte sobre vendas, fluxo, aluguel, PCA, desempenho dos modelos ou limitações da base.
            </div>
          ) : exchanges.map((exchange) => (
            <div key={exchange.id} data-testid="conversation-exchange" className="space-y-4">
              <div
                data-testid="submitted-query"
                className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-navy px-4 py-3 text-sm text-white"
              >
                {exchange.query}
              </div>

              {exchange.pending && (
                <div className="max-w-[85%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-4 text-sm text-slate-500">
                  Consultando as ferramentas…
                </div>
              )}

              {exchange.response && (
                <div data-testid="assistant-response" className="max-w-[85%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-4 text-sm leading-6">
                  <p>{exchange.response.answer}</p>
                  <div className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-500">
                    {exchange.response.tool_calls[0]
                      ? `Fonte: API · ${TOOL_LABELS[exchange.response.tool_calls[0].name] ?? "consulta analítica"}`
                      : "Resposta institucional do assistente"}
                  </div>
                </div>
              )}

              {exchange.error && (
                <div className="max-w-[85%] rounded-2xl rounded-bl-md border border-red-200 bg-red-50 px-4 py-4 text-sm text-red-800">
                  {exchange.error}
                </div>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={submit} className="flex gap-3 border-t p-4">
          <input
            aria-label="Pergunta"
            className="input"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button
            aria-label="Enviar pergunta"
            className="button-primary flex items-center gap-2"
            disabled={pending || query.trim().length < 2}
          >
            <Send size={16} />
            {pending ? "Consultando" : "Enviar"}
          </button>
        </form>
      </div>
    </div>
  );
}
