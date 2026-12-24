import { test, expect } from "@playwright/test";

test("GT4 RS has closed geometry and runs in browser OpenFOAM", async ({page}) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto("/");
  await expect(page.getByRole("button", {name: "Pause GT preview"})).toBeVisible();
  await page.getByTestId("try-gt4rs").click();
  await expect(page.getByRole("button", { name: "Place wheels on ground" })).toBeEnabled();
  await page.getByRole("button", { name: "Pause animation" }).click();
  const geometry = await page.evaluate(() => {
    const {parts, report} = (window as any).__easycfd.app.get();
    return {report, wheels: parts.filter((p:any) => p.role === "wheel").map((p:any) => p.wheel.radius)};
  });
  expect(geometry.report.errors).toEqual([]);
  expect(geometry.report.openParts).toEqual([]);
  expect(geometry.wheels.map((r: number) => r.toFixed(3))).toEqual(["0.342", "0.342", "0.346", "0.346"]);
  expect(geometry.report.triangles).toBe(118216);
  expect(geometry.report.dimensions[0]).toBeCloseTo(4.455, 2);
  const triangles = () => page.evaluate(() => (window as any).__easycfd.app.get().report.triangles);
  const wing = page.locator(".source-sample .toggle");
  await wing.click();
  await expect.poll(triangles).toBe(109216);
  await wing.click();
  await expect.poll(triangles).toBe(118216);
  const trimVisible = () => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[0].children[0]?.visible);
  const wingTrimVisible = () => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[5]?.children[0]?.visible);
  await expect.poll(trimVisible).toBe(true);
  await expect.poll(wingTrimVisible).toBe(true);
  await page.getByText("I checked size, orientation, wheels and clearance.").click();
  await page.getByRole("button", { name: "Continue to conditions" }).click();
  await page.getByRole("button", {name:"Mesh",exact:true}).click();
  await expect.poll(() => page.evaluate(() => (window as any).__easycfd.stages.main.carGroup.children[0].material.wireframe)).toBe(true);
  await expect.poll(trimVisible).toBe(false);
  await expect.poll(wingTrimVisible).toBe(false);
  await page.getByRole("button", {name:"Azure paint"}).click();
  await expect(page.getByRole("button", {name:"Mesh",exact:true})).toHaveAttribute("aria-pressed","false");
  await page.getByRole("button", {name:"Orbit",exact:true}).click();
  await page.getByRole("button", {name:"3D",exact:true}).click();
  await expect(page.getByRole("button", {name:"Orbit",exact:true})).toHaveAttribute("aria-pressed","false");
  expect(errors).toEqual([]);
  await page.getByRole("button", { name: "Continue to run" }).click();
  await page.getByTestId("wasm-quality-medium").click();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("card-cd")).toBeVisible({timeout:240000});
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(/^\d+\.\d{4}$/);
  await expect(page.locator(".surface-readout")).toContainText("Pa");
  await page.getByRole("button", {name:"Scan wake"}).click();
  const distance = page.getByRole("slider", {name:"Behind the car"});
  const before = await distance.getAttribute("aria-valuetext");
  await distance.press("End");
  await expect(distance).not.toHaveAttribute("aria-valuetext", before!);
  await expect(page.locator(".wake-scan output strong")).toContainText("m/s");
  await page.getByRole("button", {name:"Return to aero overview"}).click();
  await page.getByRole("button", {name:"Explore airflow"}).click();
  await page.getByTestId("analysis-overview").click();
  await page.getByRole("button", {name:"Close options"}).click();
  await page.getByRole("button", {name:"3D",exact:true}).click();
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
  console.log("GT4 RS Fast run", result);
  expect(result.meshOk).toBe(true);
  expect(result.samples).toBeGreaterThan(1);
  expect(result.iterations).toBe(300);
  expect(Number.isFinite(result.cd) && Number.isFinite(result.cl)).toBe(true);
  await page.reload();
  await page.getByTestId("open-library").click();
  await page.getByTestId("run-item").first().click();
  await expect(page.getByTestId("card-cd").locator(".card-value")).toHaveText(cd);
  expect(await page.evaluate(() => (window as any).__easycfd.app.get().run.parts.length)).toBe(6);
  expect(errors).toEqual([]);
});
