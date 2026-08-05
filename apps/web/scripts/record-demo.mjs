import { chromium } from "playwright";
import { mkdir, readFile, readdir, rename, rm } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const repo = path.resolve(import.meta.dirname, "../../..");
const outputDir = path.join(repo, "reports", "demo");
const rawDir = path.join(outputDir, "raw");
const output = path.join(outputDir, "shopping-intelligence-demo.webm");
const baseUrl = process.env.DEMO_BASE_URL ?? "http://127.0.0.1:3000";
const golden = JSON.parse(
  await readFile(path.join(repo, "data", "demo", "golden_conversation.json"), "utf8"),
)[0];

await mkdir(outputDir, { recursive: true });
await rm(rawDir, { recursive: true, force: true });
await mkdir(rawDir, { recursive: true });

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 1920, height: 1080 },
  deviceScaleFactor: 1,
  recordVideo: { dir: rawDir, size: { width: 1920, height: 1080 } },
});
const page = await context.newPage();

async function pause(milliseconds) {
  await page.waitForTimeout(milliseconds);
}

async function caption(title, subtitle) {
  await page.evaluate(({ title, subtitle }) => {
    document.getElementById("demo-caption")?.remove();
    const element = document.createElement("aside");
    element.id = "demo-caption";
    element.innerHTML = `<strong>${title}</strong><span>${subtitle}</span>`;
    Object.assign(element.style, {
      position: "fixed",
      zIndex: "2147483647",
      right: "28px",
      top: "22px",
      maxWidth: "620px",
      padding: "14px 18px",
      borderRadius: "14px",
      background: "rgba(6, 40, 79, .94)",
      color: "white",
      boxShadow: "0 12px 34px rgba(15, 23, 42, .24)",
      fontFamily: "Inter, Segoe UI, sans-serif",
      pointerEvents: "none",
    });
    const strong = element.querySelector("strong");
    const span = element.querySelector("span");
    Object.assign(strong.style, { display: "block", fontSize: "20px", lineHeight: "1.25" });
    Object.assign(span.style, { display: "block", marginTop: "5px", fontSize: "13px", lineHeight: "1.4", color: "#bfeeed" });
    document.body.appendChild(element);
  }, { title, subtitle });
}

async function visit(route, title, subtitle, delay = 4200) {
  await page.goto(`${baseUrl}${route}`, { waitUntil: "networkidle", timeout: 45_000 });
  await caption(title, subtitle);
  await pause(delay);
}

async function showImage(relativePath, title, subtitle, delay = 4200) {
  const url = pathToFileURL(path.join(repo, relativePath)).href;
  await page.goto(url, { waitUntil: "load", timeout: 30_000 });
  await page.evaluate(() => {
    document.documentElement.style.background = "#f5f7fb";
    document.body.style.margin = "0";
    document.body.style.overflow = "hidden";
    const image = document.querySelector("img");
    if (image) Object.assign(image.style, { width: "100vw", height: "100vh", objectFit: "contain" });
  });
  await caption(title, subtitle);
  await pause(delay);
}

try {
  await showImage("slides/slide.png", "Shopping Intelligence", "Da qualidade dos dados à decisão responsável", 4500);

  await visit("/", "Visão executiva", "120 registros, dez lojas e um forecast de um passo", 5000);
  await page.getByTestId("sales-point-9").click();
  await caption("Cross-filter", "O clique em setembro atualiza todos os componentes do contexto");
  await pause(3500);
  await page.getByRole("button", { name: /Limpar filtros/ }).click();
  await page.getByLabel("Filtrar por loja").selectOption("store_beleza_pura");
  await page.getByRole("button", { name: "T4", exact: true }).click();
  const blackFriday = page.getByRole("button", { name: "Black Friday", exact: true });
  await blackFriday.last().click();
  await caption("Filtros combináveis", "Loja, trimestre e evento compartilham o mesmo estado analítico");
  await pause(3500);
  await page.getByRole("link", { name: "Abrir detalhe da loja →" }).click();
  await page.getByRole("heading", { name: "Beleza Pura" }).waitFor({ timeout: 30_000 });
  await caption("Drill-through", "A página de loja preserva trimestre e evento selecionados");
  await pause(4000);

  await visit("/analytics", "Analytics", "Sazonalidade, heterogeneidade e relações em diferentes níveis de agregação", 5000);
  await page.mouse.wheel(0, 720);
  await pause(3500);
  await visit("/pca", "PCA responsável", "PC1 explica 38,0%; PC1 e PC2 acumulam 65,1% da variância", 4500);
  await page.getByRole("button", { name: "PC2", exact: true }).click();
  await caption("Cargas navegáveis", "Covariação não é importância supervisionada nem causalidade");
  await pause(3500);
  await visit("/models", "Seleção temporal", "GAM publicado: MAE 391,94 no holdout final; 200,42 nos folds de seleção", 5000);
  await page.mouse.wheel(0, 650);
  await pause(3500);
  await visit("/simulator", "Cenário condicional", "O navegador envia premissas; a API calcula baseline e cenário", 4000);
  await page.getByRole("button", { name: "Simular cenário" }).click();
  await page.getByText("Diferença prevista pelo modelo").waitFor({ timeout: 30_000 });
  await caption("Sensibilidade, não causalidade", "A diferença mostra como o modelo reage a +10% de fluxo");
  await pause(5000);

  await visit("/agent", "Assistente multi-turno", "Fatos e previsões vêm de ferramentas determinísticas da API", 3000);
  const input = page.getByRole("textbox", { name: "Pergunta" });
  for (let index = 0; index < golden.turns.length; index += 1) {
    const turn = golden.turns[index];
    await input.fill(turn.query);
    await page.getByRole("button", { name: "Enviar pergunta" }).click();
    const responses = page.getByTestId("assistant-response");
    await responses.nth(index).waitFor({ timeout: 45_000 });
    await caption(`Conversa golden · ${index + 1}/12`, index < 5 ? "Histórico e memória contextual" : index < 9 ? "PCA, validação e previsão" : "Explicação, cenário e limite causal");
    await pause(2200);
  }

  await showImage("docs/images/powerbi-dashboard.png", "Power BI · Visão Executiva", "Produto analítico principal, alimentado pela mesma camada Gold", 5000);
  await showImage("docs/images/powerbi-pca.png", "Power BI · Estrutura Multivariada", "Variância, cargas e diagnóstico do PCA em uma página executiva", 4500);
  await showImage("docs/images/powerbi-models.png", "Power BI · Modelo e Cenário", "Leaderboard, validação temporal, incerteza e simulador", 5000);
  await showImage("slides/slide.png", "Entrega reproduzível", "Pipeline, analytics, modelo, agente, dashboards e benchmark auditável", 4500);
} finally {
  await context.close();
  await browser.close();
}

const recordings = (await readdir(rawDir)).filter((name) => name.endsWith(".webm"));
if (recordings.length !== 1) throw new Error(`Esperava uma gravação, encontrei ${recordings.length}.`);
await rm(output, { force: true });
await rename(path.join(rawDir, recordings[0]), output);
await rm(rawDir, { recursive: true, force: true });
console.log(output);
