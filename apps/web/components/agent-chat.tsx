"use client";

import { FormEvent, useState } from "react";
import { Bot, Send } from "lucide-react";
import { api } from "@/lib/api";
import { ErrorState } from "./status";

type AgentResponse = { answer: string; answer_type: string; evidence: Array<Record<string, unknown>>; limitations: string[]; request_id: string; tool_calls: Array<{ name: string }> };

export function AgentChat() {
  const [query, setQuery] = useState("Qual é o MAE do modelo selecionado?");
  const [response, setResponse] = useState<AgentResponse | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault(); setPending(true); setError("");
    try { setResponse(await api<AgentResponse>("/agent/query", { method: "POST", body: JSON.stringify({ query }) })); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Não foi possível consultar o assistente."); }
    finally { setPending(false); }
  }
  return <div className="space-y-6"><header><p className="page-kicker">Ferramentas determinísticas</p><h1 className="page-title">Assistente preditivo</h1><p className="mt-2 text-slate-500">O modelo interpreta e redige; fatos e previsões vêm das ferramentas da API.</p></header><div className="card mx-auto max-w-4xl p-0"><div className="flex items-center gap-3 border-b p-5"><span className="rounded-xl bg-teal/10 p-2 text-teal"><Bot /></span><div><p className="font-semibold">Shopping Intelligence</p><p className="text-xs text-slate-500">Histórico, modelos, PCA e cenários</p></div></div><div className="min-h-[320px] space-y-4 p-6">{response ? <><div className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-navy px-4 py-3 text-sm text-white">{query}</div><div className="max-w-[85%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-4 text-sm leading-6"><p>{response.answer}</p><div className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-500">Ferramenta: {response.tool_calls[0]?.name ?? "recusa"} · {response.request_id}</div></div></> : <div className="flex h-[260px] items-center justify-center text-center text-sm text-slate-500">Pergunte sobre vendas, fluxo, aluguel, PCA, desempenho dos modelos ou limitações da base.</div>}</div><form onSubmit={submit} className="flex gap-3 border-t p-4"><input aria-label="Pergunta" className="input" value={query} onChange={(event) => setQuery(event.target.value)} /><button aria-label="Enviar pergunta" className="button-primary flex items-center gap-2" disabled={pending || query.trim().length < 2}><Send size={16} />{pending ? "Consultando" : "Enviar"}</button></form></div>{error && <ErrorState message={error} />}</div>;
}

