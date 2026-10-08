import { expect, test, type Page } from "@playwright/test";

const fixture = "http://127.0.0.1:8011";
test.beforeEach(async ({ request }) => { await request.post(`${fixture}/__reset`); });

const option = (page: Page, group: string, name: string | RegExp) =>
  page.getByRole("group", { name: group, exact: true }).getByRole("button", { name, exact: typeof name === "string" });

test("dashboard gerencial abre con las decisiones, los seis módulos y cinco cifras con su variación", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/dashboard");
  await expect(page.getByRole("region", { name: "Para decidir hoy" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Los 6 módulos, de un vistazo" }).getByRole("link")).toHaveCount(6);
  const figures = page.getByRole("region", { name: "La operación en cifras" });
  for (const name of ["Ventas netas", "Margen bruto", "Clientes activos", "Productos en stock", "Productos sin ventas"]) {
    await expect(figures.getByText(name, { exact: true })).toBeVisible();
  }
  // Full weeks of the fixture have the same number of customers; the partial last week is not compared.
  await expect(figures.getByText("Sin cambio").first()).toBeVisible();
  await expect(figures.getByText(/vs\. sem\. anterior/).first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Ventas netas", exact: true }).getByText(/^Barra clara: intervalo incompleto/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Actividad de clientes", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath("dashboard-gerencial.png"), fullPage: true, animations: "disabled", caret: "initial" });
  expect(errors).toEqual([]);
});

test("la granularidad se adapta al período, se puede fijar y cada gráfico admite una propia", async ({ page }) => {
  await page.goto("/dashboard");
  const clients = page.getByRole("region", { name: "Actividad de clientes", exact: true });
  await expect(option(page, "Agrupar por", "Semana")).toHaveAttribute("aria-pressed", "true");
  await expect(clients.getByRole("img")).toHaveAttribute("aria-label", /agrupación semanal/);
  await option(page, "Agrupar por", "Mes").click();
  await expect(clients.getByRole("img")).toHaveAttribute("aria-label", /agrupación mensual/);
  await expect(page).toHaveURL(/granularity=month/);
  await page.getByLabel("Granularidad: Actividad de clientes", { exact: true }).selectOption("day");
  await clients.getByText("Ver datos del gráfico · Diaria").click();
  await expect(clients.locator("tbody tr")).toHaveCount(92);
  await option(page, "Agrupar por", "Trimestre").click();
  await expect(clients.getByRole("img")).toHaveAttribute("aria-label", /agrupación diaria/);
  await expect(page.getByRole("region", { name: "Evolución del margen bruto", exact: true }).getByRole("img")).toHaveAttribute("aria-label", /agrupación trimestral/);
  await page.getByLabel("Granularidad: Actividad de clientes", { exact: true }).selectOption("global");
  await expect(clients.locator("tbody tr")).toHaveCount(1);
});

test("el período y la ventana sin ventas se aplican al elegirlos y persisten al recargar", async ({ page }) => {
  await page.goto("/dashboard");
  await option(page, "Período", "30 días").click();
  await expect(page).toHaveURL(/start=2026-09-01/);
  // Without an explicit choice, 30 days are grouped by day.
  const clients = page.getByRole("region", { name: "Actividad de clientes", exact: true });
  await expect(clients.getByRole("img")).toHaveAttribute("aria-label", /agrupación diaria/);
  await page.getByLabel("Ventana sin ventas").selectOption("6");
  await expect(page).toHaveURL(/inactive_months=6/);
  await expect(page).toHaveURL(/start=2026-09-01/);
  await option(page, "Agrupar por", "Semana").click();
  await expect(page).toHaveURL(/granularity=week/);
  await page.reload();
  await expect(option(page, "Período", "30 días")).toHaveAttribute("aria-pressed", "true");
  await expect(option(page, "Agrupar por", "Semana")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Ventana sin ventas")).toHaveValue("6");
  await option(page, "Período", /^(Personalizado|Rango)$/).click();
  await page.getByLabel("Desde", { exact: true }).fill("2026-08-01");
  await page.getByLabel("Hasta", { exact: true }).fill("2026-08-03");
  await page.getByRole("button", { name: "Aplicar rango" }).click();
  await expect(page).toHaveURL(/end=2026-08-03/);
  await expect(page).toHaveURL(/granularity=week/);
  await page.getByLabel("Granularidad: Actividad de clientes", { exact: true }).selectOption("day");
  await clients.getByText("Ver datos del gráfico · Diaria").click();
  await expect(clients.locator("tbody tr")).toHaveCount(3);
});

test("productos sin ventas permite buscar, paginar y mostrar solo existencias", async ({ page }) => {
  await page.goto("/dashboard");
  const products = page.getByRole("region", { name: "Productos sin una sola venta" });
  await expect(products.locator("tbody tr")).toHaveCount(8);
  await products.getByRole("button", { name: "Siguiente", exact: true }).click();
  await expect(products.locator("tbody tr")).toHaveCount(2);
  await page.getByLabel("Solo con stock").check();
  await expect(products.locator("tbody tr")).toHaveCount(6);
  await page.getByRole("searchbox", { name: "Buscar producto sin ventas" }).fill("cafe");
  await expect(products.locator("tbody tr")).toHaveCount(1);
  await expect(products.getByText("Café de origen", { exact: true })).toBeVisible();
  await page.getByRole("searchbox", { name: "Buscar producto sin ventas" }).fill("inexistente");
  await expect(products.getByText("Ningún producto coincide con estos filtros.")).toBeVisible();
});

test("ausencia de ventas y fallo de datos tienen estados diferentes", async ({ page, request }) => {
  await request.post(`${fixture}/__modo?value=dashboard-empty`);
  await page.goto("/dashboard");
  await expect(page.getByRole("region", { name: "Evolución del margen bruto", exact: true }).getByText("Sin ventas facturadas en este período.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Ventas netas", exact: true }).getByText("Sin ventas facturadas en este período.")).toBeVisible();
  await expect(page.getByText("Todos los productos registraron ventas durante esta ventana.")).toBeVisible();
  await request.post(`${fixture}/__modo?value=dashboard-error`);
  await page.reload();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Datos comerciales no disponibles");
  await expect(page.getByText("Margen bruto", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Los 6 módulos, de un vistazo" })).toBeVisible();
});
