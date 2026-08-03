export function Loading() {
  return <div className="card animate-pulse text-sm text-slate-500">Carregando dados publicados pela API…</div>;
}

export function ErrorState({ message }: { message: string }) {
  return <div className="card border-red-200 bg-red-50 text-sm text-red-800">{message}</div>;
}

