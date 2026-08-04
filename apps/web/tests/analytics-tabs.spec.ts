import { expect, test } from "@playwright/test";

test("PCA exposes variance, navigable loadings and a responsible score interpretation", async ({ page }) => {
  await page.goto("/pca");

  await expect(page.getByRole("heading", { name: "PCA", exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("pca-variance-chart")).toBeVisible();
  await expect(page.getByTestId("pca-loadings-chart")).toBeVisible();
  await expect(page.getByText("O que são os scores?")).toBeVisible();
  await expect(page.getByText(/não são nota de desempenho nem ranking/)).toBeVisible();

  await page.getByRole("button", { name: "PC2", exact: true }).click();
  await expect(page.getByText("Leitura de PC2")).toBeVisible();
  await expect(page.getByText(/PCA descreve covariação, não importância preditiva nem efeito causal/)).toBeVisible();
});

test("models page connects leaderboard, temporal validation and operating strategies", async ({ page }) => {
  await page.goto("/models");

  await expect(page.getByRole("heading", { name: "Modelos", exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Modelo publicado", { exact: true })).toBeVisible();
  await expect(page.getByTestId("model-leaderboard-chart")).toBeVisible();
  await expect(page.getByTestId("validation-fit-chart")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Métricas por estratégia de uso" })).toBeVisible();
  await expect(page.getByText(/Cold start/).first()).toBeVisible();
  await expect(page.getByText("Incerteza da seleção")).toBeVisible();
  await expect(page.getByText(/simulador usa outro estimador/i)).toBeVisible();
});

test("simulator separates observed data from model baseline and reports uncertainty", async ({ page }) => {
  await page.goto("/simulator");

  await expect(page.getByRole("heading", { name: "Simulador", exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Venda observada", { exact: true })).toBeVisible();
  await expect(page.getByText(/não é o baseline calculado pelo modelo/i)).toBeVisible();
  await expect(page.getByText(/Nenhum resultado é antecipado antes da resposta da API/)).toBeVisible();

  await page.getByRole("button", { name: "Simular cenário" }).click();

  await expect(page.getByText("Baseline do modelo")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Diferença prevista pelo modelo")).toBeVisible();
  await expect(page.getByText(/Banda empírica:/).first()).toBeVisible();
  await expect(page.getByText(/A diferença é associativa/)).toBeVisible();
});
