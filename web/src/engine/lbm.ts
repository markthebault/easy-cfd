import { Triangle, Vector3 } from "three";
import { momentOrigin } from "../solver/aero";
import { LBM_VERSION, type Settings, type SolverPart, type Vec3, type Wheel } from "../solver/types";
import type { VizField } from "../solver/extract";
import type { WasmOutcome, WasmProgress } from "./wasm";
import { forceSummary } from "./forceSummary";
import { cellsPerLength, lbmGrid } from "./lbmGrid";

// D3Q19, opposite links in adjacent pairs, followed by the rest population.
const cx = [1, -1, 0, 0, 0, 0, 1, -1, 1, -1, 1, -1, 1, -1, 0, 0, 0, 0, 0];
const cy = [0, 0, 1, -1, 0, 0, 1, -1, -1, 1, 0, 0, 0, 0, 1, -1, 1, -1, 0];
const cz = [0, 0, 0, 0, 1, -1, 0, 0, 0, 0, 1, -1, -1, 1, 1, -1, -1, 1, 0];
const weights = cx.map((_, d) => (d < 6 ? 1 / 18 : d < 18 ? 1 / 36 : 1 / 3));
const speed = 0.075,
  reynolds = 75,
  tau = 0.5 + (3 * speed * cellsPerLength) / reynolds,
  steps = 600,
  windowSize = 50;

const evenRate = 1 / tau,
  oddRate = 1 / (0.5 + 3 / 16 / (tau - 0.5));

// The even relaxation time gives nu=(tau-1/2)/3. Set the odd rate
// independently for halfway bounce-back (Lambda = 3/16).
export function collide(
  incoming: Float64Array,
  next: Float32Array,
  base: number,
  rho: number,
  u: number,
  v: number,
  w: number,
) {
  const square = u * u + v * v + w * w;
  for (let d = 0; d < 18; d += 2) {
    const dot = cx[d] * u + cy[d] * v + cz[d] * w;
    const even =
      evenRate *
      (weights[d] * rho * (1 + 4.5 * dot * dot - 1.5 * square) -
        0.5 * (incoming[d] + incoming[d + 1]));
    const odd =
      oddRate *
      (weights[d] * rho * 3 * dot - 0.5 * (incoming[d] - incoming[d + 1]));
    next[base + d] = incoming[d] + even + odd;
    next[base + d + 1] = incoming[d + 1] + even - odd;
  }
  next[base + 18] =
    incoming[18] + evenRate * ((rho / 3) * (1 - 1.5 * square) - incoming[18]);
}

interface WallFace {
  i: number;
  part: number;
  axis: number;
  sign: number;
  arm: Vec3;
}

// Rigid rotation about -Y. At the bottom of the tyre, the wall travels
// with the road (+X). Evaluate at the solid node of every reflected link.
// The pull direction points from solid to fluid, hence the positive sign.
export function wheelCorrection(
  wheel: Wheel,
  x: number,
  z: number,
  ux: number,
  d: number,
) {
  const rx = x - wheel.center[0],
    rz = z - wheel.center[2];
  // An imported mesh or a radius override can put solid cells beyond
  // the specified rim. Limit their wall speed to the road speed.
  const omega = ux / Math.max(wheel.radius, Math.hypot(rx, rz));
  return 6 * weights[d] * omega * (rx * cz[d] - rz * cx[d]);
}

export function solveLbm(
  input: SolverPart[],
  s: Settings,
  progress?: (p: WasmProgress) => void,
): WasmOutcome {
  const startTime = performance.now(),
    elapsed = () => (performance.now() - startTime) / 1000;
  if (
    ![s.speed_kmh, s.density, s.reference_area].every(
      (x) => Number.isFinite(x) && x > 0,
    ) ||
    !(Math.abs(s.yaw_deg) < 80)
  )
    throw new Error("Check speed, density, reference area and yaw.");
  const grid = lbmGrid(input, s);
  const { parts, h, origin, dims, solid, owner, cells, length } = grid;
  const [nx, ny, nz] = dims;
  const inlet: Vec3 = [
    s.speed_kmh / 3.6,
    (s.speed_kmh / 3.6) * Math.tan((s.yaw_deg * Math.PI) / 180),
    0,
  ];
  const freestream = Math.hypot(...inlet),
    scale = freestream / speed,
    ux = inlet[0] / scale,
    uy = inlet[1] / scale;
  const array = () => new Float32Array(cells);
  const field: VizField = {
    origin,
    dims,
    spacing: [h, h, h],
    solid,
    inlet,
    length,
    freestream,
    u: array(),
    v: array(),
    w: array(),
    p: array(),
    k: array(),
  };
  const pressure = array(),
    ref = momentOrigin(s.axles);
  const faces: WallFace[] = [];
  let f = new Float32Array(19 * cells),
    next = new Float32Array(f.length);
  const source = new Int32Array(f.length),
    correction = new Float32Array(f.length);
  const equilibrium = weights.map((w, d) => {
    const dot = cx[d] * ux + cy[d] * uy;
    return w * (1 + 3 * dot + 4.5 * dot * dot - 1.5 * speed * speed);
  });
  const wheels = parts.map(({ role, wheel }) =>
    s.wheels && role === "wheel" && wheel &&
    Number.isFinite(wheel.radius) && wheel.radius > 0 &&
    wheel.center.every(Number.isFinite)
      ? wheel
      : null,
  );
  const rolling = new Set<number>();
  // Incoming links from the outer layer, including the downstream end,
  // carry freestream equilibrium. The road takes precedence at edges.
  for (let i = 0; i < cells; i++) {
    if (solid[i]) continue;
    const x = i % nx,
      y = Math.floor(i / nx) % ny,
      z = Math.floor(i / (nx * ny));
    const X = origin[0] + x * h,
      Y = origin[1] + y * h,
      Z = origin[2] + z * h;
    for (let d = 0; d < 19; d++) {
      const a = x - cx[d],
        b = y - cy[d],
        c = z - cz[d],
        j = a + nx * (b + ny * c),
        k = 19 * i + d;
      f[k] = equilibrium[d];
      if (c < 0) {
        source[k] = 19 * i + (d ^ 1);
        if (s.moving_ground) correction[k] = 6 * weights[d] * cx[d] * ux;
      } else if (a < 0 || a >= nx || b < 0 || b >= ny || c >= nz) {
        source[k] = -1;
        correction[k] = equilibrium[d];
      } else if (solid[j]) {
        source[k] = 19 * i + (d ^ 1);
        const part = owner[j] - 1,
          wheel = wheels[part];
        if (wheel) {
          correction[k] = wheelCorrection(
            wheel,
            origin[0] + a * h,
            origin[2] + c * h,
            ux,
            d,
          );
          rolling.add(part);
        }
        if (d < 6 && part >= 0)
          faces.push({
            i,
            part,
            axis: d >> 1,
            sign: d % 2 ? 1 : -1,
            // The face midpoint differs only along the pressure force,
            // so this arm gives exactly the same cross product.
            arm: [X - ref[0], Y - ref[1], Z - ref[2]],
          });
      } else source[k] = 19 * j + d;
    }
  }

  const rows: number[][] = [];
  const warnings = [
    "Pressure only at Re = 75. Friction is omitted. Grid spacing strongly affects wheel and underbody loads. Use for qualitative flow only.",
    "Wheel contact and corners are unresolved. Pressure is relative to the outlet mean. The short preview does not establish convergence.",
    "k shows resolved velocity fluctuations.",
  ];
  if (s.wheels && parts.some((p, i) => p.role === "wheel" && !rolling.has(i))) {
    warnings.unshift(
      "At least one wheel lacks valid dimensions or exposed cells and was treated as stationary.",
    );
  }
  if (grid.narrowFloor)
    warnings.unshift(
      "Less than two fluid cells separate part of the body from the road. Underbody pressure and lift are unreliable.",
    );
  const summary = () =>
    forceSummary(
      { ...grid, freestream },
      s,
      rows,
      elapsed(),
      cells,
      `${LBM_VERSION}-${dims.join("x")}-${origin.join(",")}-${h}`,
      [...warnings],
    );
  const incoming = new Float64Array(19);
  for (let step = 1; step <= steps; step++) {
    let outletSum = 0;
    for (let i = 0; i < cells; i++) {
      if (solid[i]) continue;
      let rho = 0,
        u = 0,
        v = 0,
        w = 0;
      const base = 19 * i;
      for (let d = 0; d < 19; d++) {
        const k = base + d,
          j = source[k],
          value = (j < 0 ? 0 : f[j]) + correction[k];
        incoming[d] = value;
        rho += value;
        u += cx[d] * value;
        v += cy[d] * value;
        w += cz[d] * value;
      }
      if (!(rho > 0.7 && rho < 1.3))
        throw new Error(
          `LBM became unstable at step ${step}. Check wheel dimensions and tunnel clearance.`,
        );
      u /= rho;
      v /= rho;
      w /= rho;
      collide(incoming, next, base, rho, u, v, w);
      pressure[i] = ((rho - 1) * scale * scale) / 3;
      if (i % nx === nx - 1) outletSum += pressure[i];
      if (step > steps - windowSize) {
        field.u[i] += (u * scale) / windowSize;
        field.v[i] += (v * scale) / windowSize;
        field.w[i] += (w * scale) / windowSize;
        field.k[i] += ((u * u + v * v + w * w) * scale * scale) / windowSize;
      }
    }
    // Wheel contacts leave the exposed surface open at z=0. Use the
    // same instantaneous gauge in the surface integral and saved field.
    const reference = outletSum / (ny * nz);
    if (step > steps - windowSize)
      for (let i = 0; i < cells; i++) {
        if (!solid[i]) field.p[i] += (pressure[i] - reference) / windowSize;
      }
    [f, next] = [next, f];
    const row = new Array(1 + 12 * parts.length).fill(0);
    row[0] = step;
    for (const { i, part, axis, sign, arm } of faces) {
      const offset = 1 + part * 12,
        force = sign * (pressure[i] - reference) * s.density * h * h;
      const b = (axis + 1) % 3,
        c = (axis + 2) % 3;
      row[offset + axis] += force;
      row[offset + 6 + b] += arm[c] * force;
      row[offset + 6 + c] -= arm[b] * force;
    }
    rows.push(row);
    if (progress && step % 20 === 0)
      progress({
        stage: "solving",
        label: "Lattice Boltzmann · D3Q19",
        iteration: step,
        iterations: steps,
        cells,
        elapsed: elapsed(),
        history: summary().result.history,
      });
  }
  for (let i = 0; i < cells; i++)
    field.k[i] = Math.max(
      0,
      (field.k[i] - field.u[i] ** 2 - field.v[i] ** 2 - field.w[i] ** 2) / 2,
    );
  const { result, origin: moment, start, end } = summary();
  const surface = parts.map(({ positions }) => {
    const cp = new Float32Array(positions.length / 3).fill(NaN),
      shear = new Float32Array(positions.length);
    const triangle = new Triangle(),
      normal = new Vector3(),
      velocity = new Vector3();
    for (let t = 0; t < positions.length; t += 3) {
      if (t % 9 === 0) {
        triangle.a.fromArray(positions, t);
        triangle.b.fromArray(positions, t + 3);
        triangle.c.fromArray(positions, t + 6);
        triangle.getNormal(normal);
      }
      const x = Math.round((positions[t] - origin[0]) / h),
        y = Math.round((positions[t + 1] - origin[1]) / h),
        z = Math.round((positions[t + 2] - origin[2]) / h);
      let nearest = -1,
        best = Infinity;
      for (let c = Math.max(0, z - 2); c <= Math.min(nz - 1, z + 2); c++)
        for (let b = Math.max(0, y - 2); b <= Math.min(ny - 1, y + 2); b++)
          for (let a = Math.max(0, x - 2); a <= Math.min(nx - 1, x + 2); a++) {
            const i = a + nx * (b + ny * c);
            if (solid[i]) continue;
            const distance =
              (origin[0] + a * h - positions[t]) ** 2 +
              (origin[1] + b * h - positions[t + 1]) ** 2 +
              (origin[2] + c * h - positions[t + 2]) ** 2;
            if (distance < best) {
              best = distance;
              nearest = i;
            }
          }
      if (nearest >= 0) {
        cp[t / 3] = (2 * field.p[nearest]) / freestream ** 2;
        velocity
          .set(field.u[nearest], field.v[nearest], field.w[nearest])
          .projectOnPlane(normal)
          .toArray(shear, t);
      }
    }
    return { cp, shear };
  });
  return {
    field,
    surface,
    log: "",
    result: {
      ...result,
      // The fixed preview stops before even one tunnel transit.
      settled: false,
      reconciliation: undefined,
      engine: "lbm",
      simulatedTime: (steps * h) / scale,
      wallSeconds: elapsed(),
      provenance: {
        version: LBM_VERSION,
        averaging: { start, end, unit: "iteration" },
        origin: moment,
        qualification: "exploratory",
        pipeline: "D3Q19 TRT / Re 75 / voxel pressure",
      },
    },
  };
}
