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

test("drill-through preserves quarter and event filters", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Filtrar por loja").selectOption("store_beleza_pura");
  await page.getByRole("button", { name: "T4", exact: true }).click();
  await page.getByRole("button", { name: "Black Friday", exact: true }).last().click();

  const detail = page.getByRole("link", { name: "Abrir detalhe da loja →" });
  await expect(detail).toHaveAttribute("href", /quarter=4&event=black-friday/);
  await detail.click();

  await expect(page.getByRole("heading", { name: "Beleza Pura" })).toBeVisible();
  await expect(page.getByText(/T4 · evento selecionado/)).toBeVisible();
  await expect(page.getByText("Meses no contexto").locator("..")).toContainText("1");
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

test("clicking either sales line cross-filters the dashboard", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("sales-point-3")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("sales-point-3").click();
  await expect(page.getByLabel("Filtrar por mês")).toHaveValue("3");

  await page.getByRole("button", { name: /Limpar filtros/ }).click();
  await expect(page.getByTestId("flow-sales-point-4")).toBeVisible();
  await page.getByTestId("flow-sales-point-4").click();
  await expect(page.getByLabel("Filtrar por mês")).toHaveValue("4");
});

test("incompatible filters show an explicit empty state instead of zero KPIs", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Black Friday", exact: true }).last().click();
  await page.getByLabel("Filtrar por mês").selectOption("1");
  await expect(page.getByRole("heading", { name: "Nenhuma observação nessa combinação" })).toBeVisible();
  await expect(page.getByText("R$ 0", { exact: true })).toHaveCount(0);
});

test("filtered history keeps the real forecast cutoff and annual seasonality reference", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Shopping Intelligence.*Visão Executiva/ })).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Filtrar por loja").selectOption("store_beleza_pura");
  await page.getByLabel("Filtrar por mês").selectOption("1");

  await expect(page.getByText("Contexto anual · Jan destacado · previsão de um passo após Dez")).toBeVisible();
  await expect(page.getByText("Índice 100 = média anual da loja; seleção apenas destacada")).toBeVisible();
  await expect(page.getByTestId("season-sales-1")).not.toHaveText("100");
  await expect(page.getByTestId("sales-timeline").getByText("Jan", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Dez", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Jan +1", { exact: true })).toBeVisible();
  await expect(page.getByTestId("sales-timeline").getByText("Fev +1", { exact: true })).toHaveCount(0);
});

test("agent preserves submitted messages and the conversation history", async ({ page }) => {
  const requests: Array<{
    query: string;
    history: Array<{ role: "user" | "assistant"; content: string }>;
  }> = [];
  await page.route("**/agent/query", async (route) => {
    requests.push(route.request().postDataJSON());
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        answer: "A pergunta está fora do domínio de desempenho do shopping.",
        answer_type: "refusal",
        evidence: [],
        limitations: [],
        request_id: "req-regression-test",
        tool_calls: [],
      }),
    });
  });

  await page.goto("/agent");
  const input = page.getByRole("textbox", { name: "Pergunta" });
  await input.fill("Pergunta original");
  await page.getByRole("button", { name: "Enviar pergunta" }).click();
  await expect(page.getByTestId("submitted-query")).toHaveText("Pergunta original");

  await input.fill("Segunda pergunta");
  await page.getByRole("button", { name: "Enviar pergunta" }).click();

  await expect(page.getByTestId("conversation-exchange")).toHaveCount(2);
  await expect(page.getByTestId("submitted-query")).toHaveText([
    "Pergunta original",
    "Segunda pergunta",
  ]);
  await expect(input).toHaveValue("");
  expect(requests[0].history).toEqual([]);
  expect(requests[1].history).toEqual([
    { role: "user", content: "Pergunta original" },
    {
      role: "assistant",
      content: "A pergunta está fora do domínio de desempenho do shopping.",
    },
  ]);
});

test("long agent conversations scroll inside the chat instead of growing the page", async ({ page }) => {
  await page.route("**/agent/query", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        answer: "Resposta analítica preservada no histórico da conversa.",
        answer_type: "explanation",
        evidence: [],
        limitations: [],
        request_id: "req-scroll-test",
        tool_calls: [],
      }),
    });
  });

  await page.goto("/agent");
  const input = page.getByRole("textbox", { name: "Pergunta" });
  for (let turn = 1; turn <= 8; turn += 1) {
    await input.fill(`Pergunta número ${turn} sobre o shopping`);
    await page.getByRole("button", { name: "Enviar pergunta" }).click();
    await expect(page.getByTestId("conversation-exchange")).toHaveCount(turn);
    await expect(page.getByTestId("assistant-response")).toHaveCount(turn);
  }

  const historyDimensions = await page.getByTestId("conversation-history").evaluate((element) => ({
    clientHeight: element.clientHeight,
    scrollHeight: element.scrollHeight,
    scrollTop: element.scrollTop,
  }));
  expect(historyDimensions.scrollHeight).toBeGreaterThan(historyDimensions.clientHeight);
  expect(
    historyDimensions.scrollHeight - historyDimensions.scrollTop - historyDimensions.clientHeight,
  ).toBeLessThan(5);
});
