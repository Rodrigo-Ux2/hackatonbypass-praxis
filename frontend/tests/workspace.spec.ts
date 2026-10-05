import { expect, test, type Page } from "@playwright/test";

const fixture = "http://127.0.0.1:8011";
async function navigate(page: Page, name: string) {
  const menu = page.getByRole("button", { name: "Abrir menú", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole("navigation", { name: "Secciones principales" }).getByRole("link", { name: name }).click();
}

test.beforeEach(async ({ request }) => { await request.post(`${fixture}/__reset`); });

test("las ocho secciones son navegables y caben en la pantalla", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page).toHaveURL(/\/dashboard$/);
  const menu = page.getByRole("button", { name: "Abrir menú", exact: true });
  if (await menu.isVisible()) await menu.click();
  await expect(page.getByRole("navigation", { name: "Secciones principales" }).getByRole("link")).toHaveCount(8);
  const sections = [
    ["Dashboard", "El pulso de tu negocio"], ["Fuga de clientes", "Fuga de clientes"],
    ["Mora y cartera", "Mora y deterioro de cartera"], ["Descuentos", "Descuentos fuera de política"],
    ["Ventas bajo costo", "Ventas bajo costo"], ["Erosión del margen", "Erosión del margen"],
    ["Quiebre de stock", "Quiebre de stock"], ["Consumo de IA", "Tu inversión en inteligencia"],
  ];
  for (const [name, title] of sections) {
    await navigate(page, name);
    await expect(page.getByRole("heading", { name: title, level: 1, exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir chat", exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    if (["Dashboard", "Fuga de clientes", "Consumo de IA"].includes(name)) {
      await page.screenshot({ path: info.outputPath(`${name}.png`), fullPage: true, animations: "disabled" });
    }
  }
  expect(errors).toEqual([]);
});

test("el chat conserva conversación y borrador al minimizar, navegar y filtrar", async ({ page }, info) => {
  await page.route("**/api/chat", (route) => route.fulfill({
    contentType: "text/event-stream",
    body: 'event: response\ndata: {"response":"Respuesta de prueba con evidencia","scope":"Consulta de prueba","queries":[]}\n\nevent: end\ndata: {}\n\n',
  }));
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  const chat = page.getByRole("dialog", { name: "Asistente Centinela" });
  const input = chat.getByRole("textbox", { name: "Pregunta al asistente" });
  await input.fill("Consulta de prueba");
  await input.press("Enter");
  await expect(chat.getByText("Respuesta de prueba con evidencia", { exact: true })).toBeVisible();
  await input.fill("Borrador que debe conservarse");
  await page.getByRole("button", { name: "Contraer chat", exact: true }).click();
  await expect(chat).toBeHidden();
  await navigate(page, "Descuentos");
  await page.getByLabel("Semana que termina el").fill("2026-09-23");
  await page.getByRole("button", { name: "Consultar semana", exact: true }).click();
  await expect(page).toHaveURL(/end_week=2026-09-23/);
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  await expect(input).toHaveValue("Borrador que debe conservarse");
  await expect(chat.getByText("Respuesta de prueba con evidencia", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("chat.png"), animations: "disabled" });
  await page.getByRole("link", { name: "Centinela, ir al dashboard" }).focus();
  await page.keyboard.press("Escape");
  await expect(chat).toBeHidden();
  await expect(page.getByRole("button", { name: "Abrir chat", exact: true })).toBeFocused();
  await navigate(page, "Quiebre de stock");
  await page.getByLabel("SKU", { exact: true }).fill("P0001");
  await page.getByRole("button", { name: "Consultar plan", exact: true }).click();
  await expect(page).toHaveURL(/sku=P0001/);
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  await expect(input).toHaveValue("Borrador que debe conservarse");
});

test("notificaciones alternan, conservan lecturas y reciben nuevos eventos SSE", async ({ page, request }, info) => {
  await page.goto("/dashboard");
  await expect(page.getByText("En vivo", { exact: true })).toBeVisible();
  const button = page.getByRole("button", { name: /^Notificaciones,/ });
  await button.click();
  const panel = page.getByRole("dialog", { name: "Notificaciones", exact: true });
  await expect(panel).toBeVisible();
  await page.screenshot({ path: info.outputPath("notificaciones.png"), animations: "disabled" });
  await panel.getByRole("button", { name: "Marcar como leídas" }).click();
  await expect(button).toHaveAccessibleName("Notificaciones, 0 sin leer");
  await button.click();
  await expect(panel).toBeHidden();
  await page.reload();
  await expect(button).toHaveAccessibleName("Notificaciones, 0 sin leer");
  await expect(page.getByText("En vivo", { exact: true })).toBeVisible();
  await request.post(`${fixture}/__evento`);
  await expect(button).toHaveAccessibleName("Notificaciones, 1 sin leer");
  await button.click();
  await expect(panel.getByText("Nueva alerta en tiempo real", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  await expect(panel).toBeHidden();
  await expect(page.getByRole("dialog", { name: "Asistente Centinela" })).toBeVisible();
});

test("consumo separa proveedores, conserva fracciones USD y distingue tarifas pendientes", async ({ page, request }) => {
  await page.goto("/consumo-ia");
  await expect(page.getByRole("heading", { name: "Claude", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "JEV", exact: true })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "jev-1.13.0" })).toContainText("$0.000105");
  await request.post(`${fixture}/__modo?value=sin-tarifa`);
  await page.getByRole("button", { name: /Actualizar/ }).click();
  await expect(page.getByText("Por calcular", { exact: false })).toHaveCount(3);
  await expect(page.getByRole("cell", { name: "Sin tarifa", exact: true })).toHaveCount(2);
  await request.post(`${fixture}/__modo?value=empty`);
  await page.getByRole("button", { name: /Actualizar/ }).click();
  await expect(page.getByRole("heading", { name: "El registro está listo" })).toBeVisible();
});

test("un error de chat conserva la pregunta para reintentar", async ({ page }) => {
  await page.route("**/api/chat", (route) => route.fulfill({ status: 503, json: { message: "Servicio temporalmente ocupado" } }));
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  await page.getByRole("textbox", { name: "Pregunta al asistente" }).fill("Pregunta que voy a reintentar");
  await page.getByRole("button", { name: "Enviar", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Asistente Centinela" }).getByRole("alert")).toContainText("Servicio temporalmente ocupado");
  await expect(page.getByRole("textbox", { name: "Pregunta al asistente" })).toHaveValue("Pregunta que voy a reintentar");
  await expect(page.getByRole("button", { name: "Enviar", exact: true })).toBeEnabled();
});

test("la API caída se presenta como error y el asistente sigue disponible", async ({ page, request }) => {
  await request.post(`${fixture}/__modo?value=error`);
  await page.goto("/dashboard");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("No se pudieron cargar las alertas");
  await navigate(page, "Consumo de IA");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("No se pudo consultar el consumo");
  await expect(page.getByText("$0.00", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Abrir chat", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Asistente Centinela" })).toBeVisible();
});

test("el enlace anterior de chat abre el asistente con el expediente", async ({ page }) => {
  await page.goto("/chat?alerta=A-0001");
  await expect(page).toHaveURL(/\/bandeja\/A-0001$/);
  const chat = page.getByRole("dialog", { name: "Asistente Centinela" });
  await expect(chat).toBeVisible();
  await expect(chat.getByText("Expediente A-0001", { exact: true })).toBeVisible();
});
