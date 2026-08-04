import { expect, test } from "@playwright/test";

test("analytics connects quality, seasonality, heterogeneity and aggregation regimes", async ({ page }) => {
  await page.goto("/analytics");

  await expect(page.getByRole("heading", { name: "Analytics", exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("120 registros", { exact: true })).toBeVisible();
  await expect(page.getByText("0 duplicatas", { exact: true })).toBeVisible();
  await expect(page.getByTestId("analytics-seasonality-chart")).toBeVisible();
  await expect(page.getByTestId("analytics-correlation-chart")).toBeVisible();
  await expect(page.getByTestId("analytics-store-chart")).toBeVisible();
  await expect(page.getByTestId("analytics-coverage")).toBeVisible();
  await expect(page.getByText(/não uma reversão clássica de Simpson/i)).toBeVisible();
  await expect(page.getByText(/sazonalidade e evento não podem ser separados causalmente/i)).toBeVisible();
  await expect(page.getByText(/área não está disponível/i)).toBeVisible();
});

test("analytics keeps its content inside the viewport width", async ({ page }) => {
  await page.goto("/analytics");
  await expect(page.getByTestId("analytics-overview")).toBeVisible({ timeout: 30_000 });

  const dimensions = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, viewport: window.innerWidth }));
  expect(dimensions.width).toBeLessThanOrEqual(dimensions.viewport);
});
