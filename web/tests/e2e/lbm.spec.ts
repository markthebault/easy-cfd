import { expect, test } from "@playwright/test";

test("3D LBM runs locally, cancels and reopens with its own solver label", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (r.url().includes("/openfoam/") || r.url().includes("/api/projects"))
      errors.push(r.url());
  });
  await page.goto(process.env.LBM_TEST_URL || "/");
  await page.getByTestId("try-gt4rs").click();
  await page
    .getByText("I checked size, orientation, wheels and clearance.")
    .click();
  await page.getByRole("button", { name: "Continue to conditions" }).click();
  await page.getByRole("button", { name: "Continue to run" }).click();
  await page.getByTestId("engine-lbm").click();
  await expect(page.getByTestId("engine-wasm")).toHaveAttribute(
    "aria-checked",
    "false",
  );
  await page.getByTestId("run").click();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByTestId("engine-lbm")).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.getByTestId("run").click();
  const badge = page.getByTestId("result-engine"),
    card = page.getByTestId("card-cd").locator(".card-value");
  await expect(badge.or(page.locator(".live .issue.error"))).toHaveText("LBM · Browser", { timeout: 90000 });
  const cd = await card.innerText();
  const cl = await page.getByTestId("card-cl").locator(".card-value").innerText();
  // Standalone GT4 RS pressure reference, rear wing enabled (VALIDATION.md).
  expect(Math.abs(Number(cd) / 1.240446 - 1)).toBeLessThan(0.05);
  expect(Math.abs(Number(cl) / 0.924990 - 1)).toBeLessThan(0.05);
  await page.reload();
  await page.getByTestId("open-library").click();
  await page.getByTestId("run-item").first().click();
  await expect(badge).toHaveText("LBM · Browser");
  await expect(card).toHaveText(cd);
  await page.getByTestId("layer-slice").click();
  expect(errors).toEqual([]);
});

test.describe("mobile solver picker", () => {
  test.use({ hasTouch: true, isMobile: true, reducedMotion: "reduce", viewport: { width: 390, height: 844 } });

  test("switches between LBM and browser OpenFOAM", async ({ page }) => {
    await page.goto(process.env.LBM_TEST_URL || "/");
    await page.getByTestId("try-sample").tap();
    await page.getByText("I checked size, orientation, wheels and clearance.").tap();
    await page.getByRole("button", { name: "Continue to conditions" }).tap();
    await page.getByRole("button", { name: "Continue to run" }).tap();
    await page.getByTestId("engine-lbm").tap();
    await expect(page.locator(".run-recap")).toContainText("LBM");
    await expect(page.getByTestId("run")).toBeInViewport({ ratio: 1 });
    await expect(page.getByTestId("run")).toHaveText("Run browser LBM");
    expect(await page.locator(".step-body").evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    await page.getByTestId("engine-wasm").tap();
    await expect(page.getByTestId("wasm-quality-fast")).toHaveAttribute("aria-checked", "true");
  });
});

test("classic car chart reports the pressure preview's actual 50-step means", async ({ page }) => {
  await page.goto(process.env.LBM_TEST_URL || "/");
  await page.getByTestId("try-sample").click();
  await page.getByText("I checked size, orientation, wheels and clearance.").click();
  await page.getByRole("button", { name: "Continue to conditions" }).click();
  await page.getByRole("button", { name: "Continue to run" }).click();
  await page.getByTestId("engine-lbm").click();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("result-engine")).toHaveText("LBM · Browser", { timeout: 90000 });
  await expect(page.getByRole("note")).toContainText("Pressure only");
  for (const [i, key] of ["cd", "cl"].entries()) {
    const value = await page.getByTestId("card-" + key).locator(".card-value").innerText();
    const reference = [1.023696, 0.426167][i];
    expect(Math.abs(Number(value) / reference - 1)).toBeLessThan(0.05);
    await expect(page.getByTestId("window-stats").locator("td b").nth(i)).toHaveText(value);
    const label = await page.locator(".chart .end-label").nth(i).textContent();
    expect(Math.abs(Number(label) - Number(value))).toBeLessThan(0.0006);
  }
});
