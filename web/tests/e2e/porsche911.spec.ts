import { test, expect } from "@playwright/test";

test("Porsche 911 Turbo S (992) can be selected as an example model, has closed geometry, and runs in browser OpenFOAM", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

  await page.goto("/");
  await expect(page.getByRole("button", { name: "Pause GT preview" })).toBeVisible();
  await expect(page.getByTestId("select-model-gt4rs")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("select-model-porsche911")).toHaveAttribute("aria-pressed", "false");

  await page.getByTestId("select-model-porsche911").click();
  await expect(page.getByTestId("select-model-porsche911")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".model-title h1")).toContainText("911 Turbo S");

  await page.getByTestId("try-porsche911").click();
  await expect(page.getByRole("button", { name: "Place wheels on ground" })).toBeEnabled();
  await page.getByRole("button", { name: "Pause animation" }).click();

  // Integrated ducktail has no separate toggleable rear wing
  await expect(page.locator(".source-sample .toggle")).toHaveCount(0);
  await expect(page.locator(".source-name")).toHaveText("911 Turbo S");

  const geometry = await page.evaluate(() => {
    const { parts, report } = (window as any).__easycfd.app.get();
    return { report, wheels: parts.filter((p: any) => p.role === "wheel").map((p: any) => p.wheel.radius) };
  });
  expect(geometry.report.errors).toEqual([]);
  expect(geometry.report.warnings).toEqual([]);
  expect(geometry.report.openParts).toEqual([]);
  expect(geometry.wheels.map((r: number) => r.toFixed(3))).toEqual(["0.343", "0.343", "0.358", "0.358"]);
  expect(geometry.report.triangles).toBe(121264);
  expect(geometry.report.dimensions[0]).toBeCloseTo(4.55, 2);
  expect(geometry.report.dimensions[1]).toBeCloseTo(2.03, 2);
  expect(geometry.report.dimensions[2]).toBeCloseTo(1.29, 2);
  expect(geometry.report.frontalArea).toBeCloseTo(2.08, 1);

  const trimVisible = () => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[0].children[0]?.visible);
  await expect.poll(trimVisible).toBe(true);

  await page.getByText("I checked size, orientation, wheels and clearance.").click();
  await page.getByRole("button", { name: "Continue to conditions" }).click();

  await page.getByRole("button", { name: "Mesh", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[0].material.wireframe)).toBe(true);
  await expect.poll(trimVisible).toBe(false);
  await page.getByRole("button", { name: "Ember paint" }).click();
  await expect(page.getByRole("button", { name: "Mesh", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect.poll(trimVisible).toBe(true);
  expect(errors).toEqual([]);

  await page.getByRole("button", { name: "Continue to run" }).click();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("card-cd")).toBeVisible({ timeout: 240000 });
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(/^\d+\.\d{4}$/);

  const cd = await page.getByTestId("card-cd").locator(".card-value").innerText();
  const result = await page.evaluate(() => {
    const r = (window as any).__easycfd.app.get().run.doc.result;
    return {
      cd: r.cd, cl: r.cl, meshOk: r.openfoam.meshOk,
      iterations: r.openfoam.iterations, samples: r.history.length,
    };
  });
  console.log("Porsche 911 Turbo S Quick run", result);
  expect(result.meshOk).toBe(true);
  expect(result.samples).toBeGreaterThan(1);
  expect(Number.isFinite(result.cd) && Number.isFinite(result.cl)).toBe(true);

  await page.reload();
  await page.getByTestId("open-library").click();
  await page.getByTestId("run-item").first().click();
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(cd);
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().run.parts.length)).toBe(5);
  expect(errors).toEqual([]);
});
