import { expect, test } from "@playwright/test";

test("filters, cross-filter and drill-through share dashboard context", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });

  await page.getByLabel("Filtrar por loja").selectOption("store_tech_center");
  await expect(page.getByText("1 filtro(s) ativo(s) ×")).toBeVisible();
  await expect(page.getByRole("link", { name: "Abrir detalhe da loja →" })).toBeVisible();

  await page.getByRole("button", { name: /Limpar filtros/ }).click();
  await expect(page.getByText(/filtro\(s\) ativo\(s\)/)).toHaveCount(0);

  await page.locator(".store-pie-sector").first().click();
  await expect(page.getByRole("link", { name: "Abrir detalhe da loja →" })).toBeVisible();
  await page.getByRole("link", { name: "Abrir detalhe da loja →" }).click();
  await expect(page).toHaveURL(/\/stores\/store_joias_elegance/);
  await expect(page.getByRole("heading", { name: "Joias Elegance" })).toBeVisible();
});

test("executive dashboard fits the desktop viewport without page overflow", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  const dimensions = await page.evaluate(() => ({
    innerHeight: window.innerHeight,
    innerWidth: window.innerWidth,
    scrollHeight: document.documentElement.scrollHeight,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.scrollHeight).toBeLessThanOrEqual(dimensions.innerHeight);
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.innerWidth);
});

test("scenario result is returned by the prediction API", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Calcular com a API" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Calcular com a API" }).click();
  await expect(page.getByText("Diferença prevista pelo modelo publicado")).toBeVisible({ timeout: 30_000 });
});

test("event component and month slicer cross-filter the report", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Black Friday", exact: true }).last().click();
  await expect(page.getByText("1 filtro(s) ativo(s) ×")).toBeVisible();
  await page.getByLabel("Filtrar por mês").selectOption("11");
  await expect(page.getByText("2 filtro(s) ativo(s) ×")).toBeVisible();
});

test("month selection filters historical charts without changing the future forecast", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("forecast-kpi")).not.toContainText("Calculando", { timeout: 30_000 });
  const forecastBefore = await page.getByTestId("forecast-kpi").textContent();

  await page.getByLabel("Filtrar por mês").selectOption("9");

  await expect(page.getByLabel("Filtrar por mês")).toHaveValue("9");
  await expect(page.getByTestId("flow-sales-chart").locator(".recharts-bar-rectangle")).toHaveCount(1);
  await expect(page.getByTestId("forecast-kpi")).toHaveText(forecastBefore!);
});

test("clicking a flow bar cross-filters the dashboard", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/");
  await expect(page.getByTestId("flow-sales-chart").locator(".recharts-bar-rectangle")).toHaveCount(12, { timeout: 30_000 });

  await page.getByTestId("flow-sales-chart").locator(".recharts-bar-rectangle").first().click();

  await expect(page.getByLabel("Filtrar por mês")).toHaveValue("1");
  await expect(page.getByTestId("flow-sales-chart").locator(".recharts-bar-rectangle")).toHaveCount(1);
  expect(pageErrors).toEqual([]);
});

test("filtered history keeps the real forecast cutoff and annual seasonality reference", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Filtrar por loja").selectOption("store_beleza_pura");
  await page.getByLabel("Filtrar por mês").selectOption("1");

  await expect(page.getByText("Contexto anual · Jan destacado · previsão após Dez")).toBeVisible();
  await expect(page.getByText("Índice 100 = média anual da loja; seleção apenas destacada")).toBeVisible();
  await expect(page.getByTestId("season-sales-1")).not.toHaveText("100");
  await expect(page.getByTestId("sales-timeline").getByText("Jan", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Dez", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Jan +1", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Fev +1", { exact: true })).toBeVisible();
});
