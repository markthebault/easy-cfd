import { expect, test } from "@playwright/test";

test.use({ hasTouch: true, isMobile: true, reducedMotion: "reduce" });

for (const [width, height] of [[320, 568], [390, 844], [844, 390]]) {
  test(`touch setup at ${width} × ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Import model" })).toBeVisible();
    await expect(page.locator("canvas")).toHaveCount(0);
    await page.getByTestId("try-sample").tap();
    const panel = page.getByTestId("panel");
    const next = panel.locator(".step-actions button");
    await expect(page.getByText("536 triangles")).toBeVisible();
    await expect(next).toBeInViewport({ ratio: 1 });
    await page.getByRole("button", { name: "Side", exact: true }).tap();
    await page.getByRole("button", { name: "Preview settings" }).tap();
    await page.getByRole("button", { name: "Smoke", exact: true }).tap();
    await page.getByRole("button", { name: "Preview settings" }).tap();
    await page.getByRole("button", { name: "Expand view" }).tap();
    await expect(panel).toBeHidden();
    await page.getByRole("button", { name: "Show setup" }).tap();
    if (width < height) {
      const initialHeight = await panel.evaluate(el => el.clientHeight);
      await page.getByRole("button", { name: "Expand panel" }).tap();
      await expect.poll(() => panel.evaluate(el => el.clientHeight)).toBeGreaterThan(initialHeight);
    }
    await page.getByText("I checked size, orientation, wheels and clearance.").tap();
    await next.tap();
    await page.getByRole("button", { name: "130", exact: true }).tap();
    await expect(page.getByRole("slider", { name: "Wind speed" })).toHaveAttribute("aria-valuenow", "130");
    await next.tap();
    await expect(page.getByTestId("run")).toBeInViewport({ ratio: 1 });
    await expect(page.locator(".run-recap")).toContainText("130 km/h");
    for (const step of ["run", "conditions", "car"]) {
      await page.getByTestId(`step-${step}`).tap();
      const body = page.locator(".step-body");
      expect(await body.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
      expect(await body.evaluate(el => el.clientHeight)).toBeGreaterThan(60);
    }
    await page.getByRole("button", { name: "Choose workspace" }).tap();
    await page.getByRole("menuitem", { name: /New simulation/ }).tap();
    await expect(page.getByTestId("try-sample")).toBeVisible();
    await expect(page.locator(".recent")).toContainText("Sample car");
  });
}

test("GT4 RS can retry a partial download on mobile without saving a broken design", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.route("**/gt4rs/body.stl", route => route.fulfill({body: "incomplete"}), {times: 1});
  await page.goto("/");
  const open = page.getByTestId("try-gt4rs");
  await expect(open).toBeInViewport({ratio: 1});
  await open.tap();
  await expect(page.getByText(/Could not load GT4 RS body/)).toBeVisible();
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().design)).toBeNull();
  await open.tap();
  await expect(page.getByText("118,216 triangles")).toBeVisible();
  const panel = page.locator(".step-body");
  expect(await panel.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  await page.locator(".source-sample .toggle").tap();
  await expect(page.getByText("109,216 triangles")).toBeVisible();
});

test("the launch controls set the wind for an editable GT4 RS", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("slider", { name: "Wind speed" }).press("ArrowRight");
  await page.getByRole("slider", { name: "Yaw" }).press("End");
  const speed = 101 / 3.6 / Math.cos(20 * Math.PI / 180);
  await expect(page.locator(".wind-metrics")).toContainText(speed.toFixed(1));
  await expect(page.locator(".wind-metrics")).toContainText(String(Math.round(.5 * 1.225 * speed ** 2)));
  await page.getByTestId("try-gt4rs").tap();
  await expect(page.getByText("101 km/h · +20° crosswind")).toBeVisible();
});

test("official example model picker switches to 911 Turbo S on mobile without overlap", async ({ page }) => {
  for (const [width, height] of [[320, 568], [390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.locator("canvas")).toHaveCount(0);
    await page.getByTestId("select-model-porsche911").tap();
    await expect(page.locator(".model-title h1")).toContainText("911 Turbo S");
    const picker = await page.locator(".model-picker").boundingBox();
    const metrics = await page.locator(".wind-metrics").boundingBox();
    expect(picker && metrics && picker.y + picker.height <= metrics.y).toBe(true);
  }
  await page.route("**/porsche911/body.stl", route => route.fulfill({ body: "incomplete" }), { times: 1 });
  const open = page.getByTestId("try-porsche911");
  await expect(open).toBeInViewport({ ratio: 1 });
  await open.tap();
  await expect(page.getByText(/Could not load 911 Turbo S body/)).toBeVisible();
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().design)).toBeNull();
  await open.tap();
  await expect(page.getByText("121,264 triangles")).toBeVisible();
  const panel = page.locator(".step-body");
  expect(await panel.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
});

test("official example model picker switches to MX-5 NC on mobile without overlap", async ({ page }) => {
  for (const [width, height] of [[320, 568], [390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.locator("canvas")).toHaveCount(0);
    await page.getByTestId("select-model-mx5nc").tap();
    await expect(page.locator(".model-title h1")).toContainText("MX-5 NC");
    await expect(page.locator(".model-credit")).toContainText("Res1n");
    const picker = await page.locator(".model-picker").boundingBox();
    const metrics = await page.locator(".wind-metrics").boundingBox();
    expect(picker && metrics && picker.y + picker.height <= metrics.y).toBe(true);
  }
  await page.route("**/mx5nc/body.stl", route => route.fulfill({ body: "incomplete" }), { times: 1 });
  const open = page.getByTestId("try-mx5nc");
  await expect(open).toBeInViewport({ ratio: 1 });
  await open.tap();
  await expect(page.getByText(/Could not load MX-5 NC body/)).toBeVisible();
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().design)).toBeNull();
  await open.tap();
  await expect(page.getByText("94,862 triangles")).toBeVisible();
  const panel = page.locator(".step-body");
  expect(await panel.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
});
