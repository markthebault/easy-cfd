import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "vite";

let server, solve, parts, settings;
before(async () => {
  server = await createServer({
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false },
    appType: "custom",
  });
  solve = (await server.ssrLoadModule("/src/engine/lbm.ts")).solveLbm;
  parts = (await server.ssrLoadModule("/src/geometry/sample.ts"))
    .sampleCar()
    .map((p, i) => ({ ...p, id: String(i) }));
  settings = {
    ...(await server.ssrLoadModule("/src/solver/types.ts")).DEFAULT_SETTINGS,
    engine: "lbm",
  };
});
after(() => server?.close());

test("LBM rejects empty geometry and excessive tunnels before stepping", () => {
  assert.throws(() => solve([], settings), /Enable/);
  assert.throws(
    () =>
      solve(parts, {
        ...settings,
        simulation_box: {
          x_min: -100,
          x_max: 100,
          y_min: -100,
          y_max: 100,
          z_max: 100,
        },
      }),
    /250,000/,
  );
});

test("3D LBM resolves yawed flow, pressure and per-part forces", () => {
  const {
    result: r,
    field: f,
    surface,
  } = solve([...parts, { ...parts[0], active: false }], {
    ...settings,
    yaw_deg: 5,
  });
  assert.equal(r.engine, "lbm");
  assert.equal(r.openfoam, undefined);
  assert.equal(r.history.length, 600);
  assert.equal(r.partForces.length, parts.length);
  assert.equal(surface.length, parts.length);
  assert.ok(surface[0].cp.some((v) => Number.isFinite(v) && v > 0));
  assert.ok(f.inlet[1] > 0 && f.solid.includes(1) && f.solid.includes(0));
  for (const a of [f.u, f.v, f.w, f.p, f.k])
    assert.ok(a.every(Number.isFinite));
  assert.ok(f.w.some((v) => Math.abs(v) > 0.1));
  assert.ok(r.drag > 0 && r.cd > 0);
  assert.ok(
    Math.abs(r.drag - r.partForces.reduce((sum, p) => sum + p.pressure[0], 0)) <
      1e-6,
  );
  assert.ok(
    Math.abs(
      r.cd - r.history.slice(-50).reduce((sum, p) => sum + p.cd / 50, 0),
    ) < 1e-6,
  );
});

// Standalone FluidX3D 3.9 data, pressure on the same exposed faces, steps
// 551–600. See VALIDATION.md for the inputs and force definition.
function checkReference(result, cd, cl) {
  for (const [key, reference] of Object.entries({ cd, cl })) {
    const error = Math.abs(result[key] / reference - 1);
    assert.ok(
      error < 0.001,
      `${key} = ${result[key]}, expected within 0.1% of ${reference}`,
    );
  }
}

test("classic car regression: symmetric pressure, open underfloor and consistent loads", async () => {
  const { result: r, field: f } = solve(parts, settings);
  const [nx, ny, nz] = f.dims,
    mid = Math.floor((nx * 3) / 8) + nx * Math.floor(ny / 2);
  assert.equal(r.provenance.version, "lbm-4");
  checkReference(r, 1.023696, 0.426167);
  assert.equal(r.settled, false);
  assert.ok(!r.warnings.some((w) => w.includes("stationary")));
  let outlet = 0;
  for (let i = nx - 1; i < f.p.length; i += nx) outlet += f.p[i];
  assert.ok(Math.abs(outlet / (ny * nz)) < 1e-4);
  assert.equal(f.solid[mid], 0);
  assert.equal(f.solid[mid + nx * ny], 0);
  assert.equal(f.solid[mid + 2 * nx * ny], 1);
  assert.ok(Math.abs(r.cs) < 1e-5);
  // Independent reduction from the saved mean field, with unit normals
  // pointing from fluid into solid. No per-step force data is reused.
  const force = [0, 0, 0];
  let peak = 0;
  for (let z = 0; z < nz; z++)
    for (let y = 0; y < ny; y++)
      for (let x = 0; x < nx; x++) {
        const i = x + nx * (y + ny * z),
          mirror = x + nx * (ny - 1 - y + ny * z);
        assert.equal(f.solid[i], f.solid[mirror]);
        if (f.solid[i]) continue;
        const cp = (2 * f.p[i]) / f.freestream ** 2;
        peak = Math.max(peak, Math.abs(cp));
        assert.ok(Math.abs(f.p[i] - f.p[mirror]) < 0.01);
        if (x === 0 || x === nx - 1 || y === 0 || y === ny - 1 || z === nz - 1)
          continue;
        const area = f.spacing[0] ** 2;
        for (const [axis, delta] of [1, nx, nx * ny].entries()) {
          force[axis] +=
            (cp * area * (f.solid[i + delta] - (f.solid[i - delta] ?? 0))) /
            settings.reference_area;
        }
      }
  assert.ok(peak < 4, "regression guard for large local pressure spikes");
  for (const [axis, c] of [r.cd, r.cs, r.cl].entries())
    assert.ok(Math.abs(force[axis] - c) < 1e-5);
  const { movingAverage, trailingStats } = await server.ssrLoadModule(
    "/src/ui/windowStats.ts",
  );
  const stats = trailingStats(r.history, 50),
    end = movingAverage(r.history, 50).at(-1);
  assert.equal(stats.cd.n, 50);
  assert.equal(stats.from, 551);
  assert.ok(Math.abs(stats.cd.mean - r.cd) < 1e-9);
  assert.ok(Math.abs(end.cl - r.cl) < 1e-9);
});

test("TRT collision preserves mass and momentum and reproduces planar Couette flow", async () => {
  const { collide } = await server.ssrLoadModule("/src/engine/lbm.ts");
  const x = [1, -1, 0, 0, 0, 0, 1, -1, 1, -1, 1, -1, 1, -1, 0, 0, 0, 0, 0];
  const y = [0, 0, 1, -1, 0, 0, 1, -1, -1, 1, 0, 0, 0, 0, 1, -1, 1, -1, 0];
  const z = [0, 0, 0, 0, 1, -1, 0, 0, 0, 0, 1, -1, -1, 1, 1, -1, -1, 1, 0];
  const wt = x.map((_, d) => (d === 18 ? 1 / 3 : d < 6 ? 1 / 18 : 1 / 36));
  const moments = (f) =>
    [x.map(() => 1), x, y, z].map((axis) =>
      axis.reduce((sum, c, d) => sum + c * f[d], 0),
    );
  const a = Float64Array.from(wt, (w, d) => w * (1 + 0.05 * Math.sin(d))),
    b = new Float32Array(19);
  const [rho, mx, my, mz] = moments(a);
  collide(a, b, 0, rho, mx / rho, my / rho, mz / rho);
  moments(b).forEach((value, k) =>
    assert.ok(Math.abs(value - moments(a)[k]) < 1e-7),
  );
  // Uniform in x and y. Moving lower wall, fixed upper wall, half-way reflection.
  const n = 6,
    U = 0.04;
  let f = Float32Array.from({ length: 19 * n }, (_, i) => wt[i % 19]),
    next = new Float32Array(f.length);
  for (let t = 0; t < 2000; t++) {
    for (let i = 0; i < n; i++) {
      for (let d = 0; d < 19; d++) {
        const j = i - z[d];
        a[d] =
          j >= 0 && j < n
            ? f[19 * j + d]
            : f[19 * i + (d ^ 1)] + (j < 0 ? 6 * wt[d] * U * x[d] : 0);
      }
      const [r, u, v, w] = moments(a);
      collide(a, next, 19 * i, r, u / r, v / r, w / r);
    }
    [f, next] = [next, f];
  }
  for (let i = 0; i < n; i++) {
    const [r, u, v, w] = moments(f.subarray(19 * i, 19 * i + 19));
    assert.ok(Math.abs(r - 1) < 1e-5 && Math.hypot(v, w) < 1e-6);
    assert.ok(Math.abs(u / r - U * (1 - (i + 0.5) / n)) < 1e-6);
  }
});

test("rigid wheel reflects cardinal and diagonal links around the axle", async () => {
  const { wheelCorrection } = await server.ssrLoadModule("/src/engine/lbm.ts");
  const wheel = { center: [2, 1, 0.5], radius: 0.5 };
  const link = (x, z, d) => wheelCorrection(wheel, x, z, 0.075, d);
  // A point at the bottom moves with the road, one at the top against it.
  assert.ok(Math.abs(link(2, 0, 0) - 0.075 / 3) < 1e-10);
  assert.equal(link(2, 0, 0), -link(2, 1, 0));
  assert.equal(link(2, 0, 0), -link(2, 0, 1));
  assert.ok(Math.abs(link(2.5, 0.5, 4) - 0.075 / 3) < 1e-10);
  assert.ok(Math.abs(link(2.25, 0.25, 10) - 0.075 / 6) < 1e-10);
  assert.ok(Math.abs(link(2.25, 0.25, 12)) < 1e-10);
  assert.ok(Math.abs(link(2, 0, 2)) < 1e-10);
  assert.ok(Math.abs(link(2, 0, 6) - 0.075 / 6) < 1e-10);
});

test("undersized wheel radius caps wall speed without changing direction", async () => {
  const { wheelCorrection } = await server.ssrLoadModule("/src/engine/lbm.ts");
  const wheel = { center: [0, 0, 0.32], radius: 0.02 };
  const ux = 0.075;
  assert.ok(Math.abs(wheelCorrection(wheel, 0, 0, ux, 0) - ux / 3) < 1e-10);
  // Recover the X and Z components from the two axial links at a 3:4 offset.
  const vx = 3 * wheelCorrection(wheel, 0.12, 0.16, ux, 0);
  const vz = 3 * wheelCorrection(wheel, 0.12, 0.16, ux, 4);
  assert.ok(Math.abs(vx - 0.8 * ux) < 1e-10);
  assert.ok(Math.abs(vz - 0.6 * ux) < 1e-10);
});

test("classic car matches FluidX3D with fixed wheels on both road types", () => {
  for (const [moving_ground, cd, cl] of [
    [true, 0.950356, 0.741553],
    [false, 0.625392, 0.350970],
  ]) {
    const { result } = solve(parts, { ...settings, moving_ground, wheels: false });
    checkReference(result, cd, cl);
  }
});

test("overlap ownership is independent of part order", async () => {
  const { lbmGrid } = await server.ssrLoadModule("/src/engine/lbmGrid.ts");
  const duplicate = { ...parts[0], id: "duplicate" };
  const a = lbmGrid([...parts, duplicate], settings),
    b = lbmGrid([duplicate, ...parts], settings);
  const ids = (g) => Array.from(g.owner, (n) => g.parts[n - 1]?.id);
  assert.deepEqual(ids(a), ids(b));
});
