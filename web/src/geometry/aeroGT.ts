// A closed, longitudinally lofted fastback. The renderer and OpenFOAM consume the
// same triangles. All dimensions in metres, nose at -X, tyre axes parallel to Y.
import { cylinderY, extrude, type SamplePart } from "./sample";
import type { Vec3 } from "../solver/types";

export const GT_FILE = "Aero GT";
const axles = [-1.4, 1.4];
const bell = (x: number, width: number) => Math.exp(-((x / width) ** 2));
function smooth(a: number, b: number, x: number) {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

function section(x: number): Vec3[] {
  const nose = smooth(-1.68, -2.32, x), tail = smooth(1.86, 2.32, x);
  const wheel = Math.abs(x) - 1.4;
  const fender = bell(wheel, .54);
  const w = .905 + .086 * fender + .03 * smooth(.6, 1.6, x) - .158 * nose - .086 * tail;
  const cowl = .677 + .095 * smooth(-1.6, 1.5, x) - .23 * nose + .04 * tail;
  const shoulder = cowl + .04 + .14 * fender;
  const canopy = .552 * smooth(-1.23, .06, x) * smooth(1.88, .37, x);
  const roof = cowl + canopy + .052;
  // Cut the outside of the floor up around each tyre, keeping the inboard
  // floor and wheel-well walls continuous even at the edge of the opening.
  const floor = .125 + .047 * tail;
  const well = smooth(.448, .403, Math.abs(wheel));
  const lip = floor + well * (.366 + Math.sqrt(Math.max(0, .408 ** 2 - wheel ** 2)) - floor);
  const sill = (t: number) => lip + (shoulder - lip) * t;
  const arc: [number, number][] = [
    [0, floor], [.54, floor], [.615, floor + .002], [.621, lip + .003],
    [w - .065, lip + .004], [w - .022, lip], [w - .012, sill(.06)],
    [w - .04 * (1 - well), sill(.19)], [w - .033 * (1 - well), sill(.38)],
    [w - .006, sill(.62)], [w, sill(.83)], [w - .007, sill(.935)],
    [w - .025, sill(.986)], [w - .063, shoulder], [w - .105, shoulder - .012],
    [w * .828, cowl + .026 + .082 * fender],
    [w * .793, cowl + .04 + .061 * fender + canopy * .16],
    [w * .735, cowl + .047 + .026 * fender + canopy * .53],
    [w * .666, cowl + .044 + canopy * .83],
    [w * .609, roof - .012 - canopy * .047],
    [w * .53, roof - .006 - canopy * .013], [w * .37, roof - .004],
    [w * .18, roof - .001], [0, roof],
  ];
  const ring = [...arc, ...arc.slice(1, -1).reverse().map(([y,z]) => [-y,z])];
  return ring.map(([y, z]) => [
    x + (.137 * nose - .068 * tail) * (y / w) ** 2 + nose * .04 * Math.sin((z - floor) * 8),
    y, z,
  ]);
}

function shell() {
  const triangles: number[] = [];
  const stations = Array.from({length: 145}, (_, i) => (i - 72) * 2.32 / 72);
  for (const axle of axles) for (const side of [-1, 1]) {
    for (const d of [.395, .403, .409, .425, .443, .45]) stations.push(axle + side * d);
  }
  const rings = stations.sort((a,b) => a - b).map(section);
  for (let i = 0; i < rings.length; i++) {
    const a = rings[i], b = rings[i+1];
    for (let j = 0; j < a.length; j++) {
      const k = (j + 1) % a.length;
      if (b) triangles.push(...a[j], ...a[k], ...b[j], ...a[k], ...b[k], ...b[j]);
      if (!i) triangles.push(-2.27, 0, .31, ...a[k], ...a[j]);
      if (!b) triangles.push(2.32, 0, .5, ...a[j], ...a[k]);
    }
  }
  return new Float32Array(triangles);
}

export function aeroGT(wing = false): SamplePart[] {
  const parts: SamplePart[] = [{ name: "GT body", role: "body", positions: shell() }];
  for (const x of axles) for (const side of [1, -1]) {
    const center: Vec3 = [x, side * .827, .365];
    const radius = .355;
    parts.push({name: `${x < 0 ? "Front" : "Rear"} ${side > 0 ? "left" : "right"} wheel`,
      role: "wheel", positions: cylinderY(center, radius, .287, 72), wheel: { center, radius }});
  }
  if (wing) parts.push({ name: "Rear wing", role: "body",
    positions: extrude([[1.82,1.077],[1.84,1.10],[2.13,1.15],[2.135,1.126]], -.992, .992) });
  return parts;
}
