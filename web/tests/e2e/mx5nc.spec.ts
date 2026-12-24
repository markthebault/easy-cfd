import { test, expect } from "@playwright/test";

test("Mazda MX-5 NC can be selected as an example model, renders studio exterior, and runs Fast browser OpenFOAM", async ({ page }) => {
  test.setTimeout(480_000);
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

  await page.goto("/");
  await expect(page.getByRole("button", { name: "Pause GT preview" })).toBeVisible();
  await expect(page.getByTestId("select-model-gt4rs")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("select-model-mx5nc")).toHaveAttribute("aria-pressed", "false");

  await page.getByTestId("select-model-mx5nc").click();
  await expect(page.getByTestId("select-model-mx5nc")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".model-title h1")).toContainText("MX-5 NC");
  await expect(page.locator(".model-credit")).toContainText("Res1n");

  await page.getByTestId("try-mx5nc").click();
  await expect(page.getByRole("button", { name: "Place wheels on ground" })).toBeEnabled();
  await page.getByRole("button", { name: "Pause animation" }).click();

  await expect(page.locator(".source-sample .toggle")).toHaveCount(0);
  await expect(page.locator(".source-name")).toHaveText("MX-5 NC");

  const geometry = await page.evaluate(() => {
    const { parts, report } = (window as any).__easycfd.app.get();
    return { report, wheels: parts.filter((p: any) => p.role === "wheel").map((p: any) => p.wheel.radius) };
  });
  expect(geometry.report.errors).toEqual([]);
  expect(geometry.report.openParts).toEqual([]);
  expect(geometry.report.warnings).toEqual([]);
  expect(geometry.wheels.length).toBe(4);
  for (const r of geometry.wheels) {
    expect(r).toBeGreaterThan(0.305);
    expect(r).toBeLessThan(0.325);
  }
  expect(geometry.report.triangles).toBe(94862);
  expect(geometry.report.dimensions[0]).toBeCloseTo(4.00, 1);

  const trimState = () => page.evaluate(() => {
    const children = (window as any).__easycfd.stages.main.carGroup.children;
    return {
      count: children.length,
      allTrimsVisible: children.length === 5 && children.every((m: any) => m.children[0]?.visible === true),
      allTrimsHidden: children.length === 5 && children.every((m: any) => m.children[0]?.visible === false),
      stlColorWriteOff: children.length === 5 && children.every((m: any) => m.material.colorWrite === false),
    };
  });
  await expect.poll(async () => (await trimState()).allTrimsVisible).toBe(true);
  await expect.poll(async () => (await trimState()).stlColorWriteOff).toBe(true);

  await page.getByText("I checked size, orientation, wheels and clearance.").click();
  await page.getByRole("button", { name: "Continue to conditions" }).click();

  // Mesh view hides studio GLBs and shows the exact CFD wireframe.
  await page.getByRole("button", { name: "Mesh", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[0].material.wireframe)).toBe(true);
  await expect.poll(async () => (await trimState()).allTrimsHidden).toBe(true);

  // Paint swatch swaps only carpaint while keeping studio GLB active.
  await page.getByRole("button", { name: "Azure paint" }).click();
  await expect(page.getByRole("button", { name: "Mesh", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect.poll(async () => (await trimState()).allTrimsVisible).toBe(true);
  await page.getByRole("button", { name: "Sunburst paint" }).click();

  expect(errors).toEqual([]);

  // Run real browser OpenFOAM Fast preset (300 iterations).
  await page.getByRole("button", { name: "Continue to run" }).click();
  await page.getByTestId("wasm-quality-medium").click();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("card-cd")).toBeVisible({ timeout: 360000 });
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(/^\d+\.\d{4}$/);
  await expect(page.locator(".surface-readout")).toContainText("Pa");

  // Wake scan
  await page.getByRole("button", { name: "Scan wake" }).click();
  const distance = page.getByRole("slider", { name: "Behind the car" });
  const before = await distance.getAttribute("aria-valuetext");
  await distance.press("End");
  await expect(distance).not.toHaveAttribute("aria-valuetext", before!);
  await expect(page.locator(".wake-scan output strong")).toContainText("m/s");
  await page.getByRole("button", { name: "Return to aero overview" }).click();

  // Aero overview
  await page.getByRole("button", { name: "Explore airflow" }).click();
  await page.getByTestId("analysis-overview").click();
  await page.getByRole("button", { name: "Close options" }).click();
  await page.getByRole("button", { name: "3D", exact: true }).click();
  await expect(page.locator(".legend-title")).toHaveCount(2);

  const cd = await page.getByTestId("card-cd").locator(".card-value").innerText();
  const result = await page.evaluate(() => {
    const r = (window as any).__easycfd.app.get().run.doc.result;
    return {
      cd: r.cd, cl: r.cl, settled: r.settled, warnings: r.warnings, residuals: r.openfoam.residuals,
      meshOk: r.openfoam.meshOk, residualConverged: r.openfoam.residualConverged,
      iterations: r.openfoam.iterations, samples: r.history.length, cdSpan: r.cdSpan, clSpan: r.clSpan,
    };
  });
  console.log("MX-5 NC Fast run", result);
  expect(result.meshOk).toBe(true);
  expect(result.samples).toBeGreaterThan(1);
  expect(result.iterations).toBe(300);
  expect(Number.isFinite(result.cd) && Number.isFinite(result.cl)).toBe(true);

  // Saved run survives reload.
  await page.reload();
  await page.getByTestId("open-library").click();
  await page.getByTestId("run-item").first().click();
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(cd);
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().run.parts.length)).toBe(5);
  expect(errors).toEqual([]);
});
