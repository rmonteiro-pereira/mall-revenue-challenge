import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  title: "Shopping Intelligence",
  description: "Desempenho, modelos preditivos e cenários do shopping.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR">
      <body><Providers><AppShell>{children}</AppShell></Providers></body>
    </html>
  );
}

