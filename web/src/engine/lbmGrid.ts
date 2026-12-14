import { Box3, Vector3 } from "three";
import { domainFor } from "../solver/domain";
import type { Settings, SolverPart, Vec3 } from "../solver/types";

export const cellsPerLength = 26;

export function lbmGrid(input: SolverPart[], settings: Settings) {
  const parts = input.filter((p) => p.active !== false);
  if (!parts.length || parts.length > 64)
    throw new Error("Enable between 1 and 64 parts for LBM.");
  const bounds = new Box3(),
    point = new Vector3();
  let triangles = 0;
  for (const { positions, name } of parts) {
    triangles += positions.length / 9;
    if (
      !positions.length ||
      positions.length % 9 ||
      !positions.every(Number.isFinite) ||
      triangles > 1e6
    )
      throw new Error(
        `Check ${name}. LBM requires finite triangles and supports up to one million in total.`,
      );
    for (let i = 0; i < positions.length; i += 3)
      bounds.expandByPoint(point.fromArray(positions, i));
  }
  const low = bounds.min.toArray(),
    high = bounds.max.toArray();
  const length = high[0] - low[0],
    h = length / cellsPerLength;
  const domain = domainFor(settings, low, high);
  const [x0, x1, y0, y1, , z1] = domain;
  const dims: Vec3 = [
    Math.ceil((x1 - x0) / h),
    Math.ceil((y1 - y0) / h),
    Math.ceil(z1 / h),
  ];
  const [nx, ny, nz] = dims,
    cells = nx * ny * nz;
  if (
    !(
      length > 0.01 &&
      low[2] >= -1e-4 &&
      domain.every(Number.isFinite) &&
      Math.min(
        low[0] - x0,
        x1 - high[0],
        low[1] - y0,
        y1 - high[1],
        z1 - high[2],
      ) >=
        2 * h &&
      cells <= 250000
    )
  )
    throw new Error(
      "Check model scale and clearance. Use the automatic LBM tunnel or allow two free cells around the car within 250,000 cells.",
    );
  // Split rounding slack equally between sides. Anchoring to y_min
  // would shift a symmetric car by up to half a lattice spacing.
  const origin: Vec3 = [x0 + h / 2, (y0 + y1 - (ny - 1) * h) / 2, h / 2];
  const actualDomain: typeof domain = [
    x0,
    x0 + nx * h,
    origin[1] - h / 2,
    origin[1] + (ny - 0.5) * h,
    0,
    nz * h,
  ];
  const owner = new Uint8Array(cells);
  // Locate cell centres inside each part by ray parity along all three axes.
  // A majority vote tolerates a missed crossing on one projection. Use the
  // same small transverse ray offset to avoid shared edges and vertices.
  const strides = [1, nx, nx * ny];
  const votes = new Uint8Array(cells);
  const hits = new Uint8Array(cells);
  parts.forEach(({ positions, name }, part) => {
    votes.fill(0);
    for (let d = 0; d < 3; d++) {
      const u = (d + 1) % 3,
        v = (d + 2) % 3;
      hits.fill(0);
      for (let t = 0; t < positions.length; t += 9) {
        const au = (positions[t + u] - origin[u]) / h - 1.23e-7;
        const av = (positions[t + v] - origin[v]) / h - 3.45e-7;
        const bu = (positions[t + 3 + u] - positions[t + u]) / h,
          bv = (positions[t + 3 + v] - positions[t + v]) / h;
        const cu = (positions[t + 6 + u] - positions[t + u]) / h,
          cv = (positions[t + 6 + v] - positions[t + v]) / h;
        const det = bu * cv - bv * cu;
        if (Math.abs(det) < 1e-14) continue;
        const u0 = Math.max(0, Math.ceil(au + Math.min(0, bu, cu))),
          u1 = Math.min(dims[u] - 1, Math.floor(au + Math.max(0, bu, cu)));
        const v0 = Math.max(0, Math.ceil(av + Math.min(0, bv, cv))),
          v1 = Math.min(dims[v] - 1, Math.floor(av + Math.max(0, bv, cv)));
        for (let i = u0; i <= u1; i++)
          for (let j = v0; j <= v1; j++) {
            const b = ((i - au) * cv - (j - av) * cu) / det;
            const c = ((j - av) * bu - (i - au) * bv) / det;
            if (b < 0 || c < 0 || b + c > 1) continue;
            const x =
              positions[t + d] +
              b * (positions[t + 3 + d] - positions[t + d]) +
              c * (positions[t + 6 + d] - positions[t + d]);
            const k = Math.max(0, Math.ceil((x - origin[d]) / h));
            if (k < dims[d])
              hits[i * strides[u] + j * strides[v] + k * strides[d]] ^= 1;
          }
      }
      for (let i = 0; i < dims[u]; i++)
        for (let j = 0; j < dims[v]; j++) {
          let inside = 0;
          for (
            let k = 0, index = i * strides[u] + j * strides[v];
            k < dims[d];
            k++, index += strides[d]
          ) {
            inside ^= hits[index];
            votes[index] += inside;
          }
          // An odd crossing count does not enclose a volume. Discard this
          // ray instead of extending an open surface to the tunnel wall.
          if (inside) {
            inside = 0;
            for (
              let k = 0, index = i * strides[u] + j * strides[v];
              k < dims[d];
              k++, index += strides[d]
            ) {
              inside ^= hits[index];
              votes[index] -= inside;
            }
          }
        }
    }
    let count = 0;
    for (let i = 0; i < cells; i++)
      if (votes[i] >= 2) {
        // A wheel takes precedence in an overlap, then stable part ID.
        const prev = parts[owner[i] - 1],
          current = parts[part];
        if (
          !prev ||
          (current.role !== prev.role
            ? current.role === "wheel"
            : current.id < prev.id)
        ) {
          owner[i] = part + 1;
        }
        count++;
      }
    if (!count)
      throw new Error(`${name} is too thin or open for the LBM grid.`);
  });
  const solid = owner.map((id) => (id ? 1 : 0));
  const narrowFloor = owner
    .subarray(0, 2 * nx * ny)
    .some((id) => id > 0 && parts[id - 1].role === "body");
  return {
    parts,
    domain: actualDomain,
    narrowFloor,
    length,
    h,
    dims,
    cells,
    origin,
    owner,
    solid,
  };
}
