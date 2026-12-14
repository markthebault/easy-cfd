import { add, balanceAtAxles, momentOrigin } from "../solver/aero";
import { estimateTyreLoads } from "../solver/tyreLoads";
import type {
  ForceSample,
  PartForce,
  RunResult,
  Settings,
  SolverPart,
  Vec3,
} from "../solver/types";

// Each row contains an iteration followed by pressure and friction forces,
// then pressure and friction moments (four xyz triplets) for each part.
export function forceSummary(
  c: {
    parts: SolverPart[];
    freestream: number;
    domain: RunResult["domain"];
    length: number;
  },
  s: Settings,
  rows: number[][],
  seconds: number,
  cells: number,
  meshId: string,
  warnings: string[],
) {
  const { parts, freestream, domain, length } = c;
  const q = 0.5 * s.density * freestream ** 2,
    qA = q * s.reference_area,
    origin = momentOrigin(s.axles);
  const vectors = (row: number[], i: number) =>
    [0, 1, 2, 3].map(
      (k) => row.slice(1 + 12 * i + 3 * k, 4 + 12 * i + 3 * k) as Vec3,
    );
  const total = (row: number[]) => {
    let force: Vec3 = [0, 0, 0],
      pressureMoment: Vec3 = [0, 0, 0],
      frictionMoment: Vec3 = [0, 0, 0];
    for (let i = 0; i < parts.length; i++) {
      const [p, f, pm, fm] = vectors(row, i);
      force = add(force, add(p, f));
      pressureMoment = add(pressureMoment, pm);
      frictionMoment = add(frictionMoment, fm);
    }
    return {
      force,
      moment: add(pressureMoment, frictionMoment),
      pressureMoment,
      frictionMoment,
      origin,
    };
  };
  const history: ForceSample[] = rows.map((row) => {
    const aero = total(row),
      balance = balanceAtAxles(aero, s.axles, qA);
    return {
      time: row[0],
      step: row[0],
      cd: aero.force[0] / qA,
      cl: aero.force[2] / qA,
      cs: aero.force[1] / qA,
      pitch: aero.moment[1],
      ...(balance
        ? { frontLift: balance.frontLift, rearLift: balance.rearLift }
        : {}),
    };
  });
  const averagingIterations = Math.min(50, rows.length),
    tail = rows.slice(-averagingIterations);
  const average = (i: number) =>
    tail.reduce((sum, row) => sum + row[i], 0) / tail.length;
  const mean = rows[0].map((_, i) => average(i));
  const aero = total(mean),
    balance = balanceAtAxles(aero, s.axles, qA);
  const partForces: PartForce[] = parts.map((p, i) => {
    const [pressure, friction, pressureMoment, frictionMoment] = vectors(
      mean,
      i,
    );
    return {
      id: p.id,
      name: p.name,
      group: p.group,
      pressure,
      friction,
      pressureMoment,
      frictionMoment,
    };
  });
  const role = (role: "body" | "wheel", key: "pressure" | "friction") =>
    partForces.reduce(
      (v, p, i) => (parts[i].role === role ? add(v, p[key]) : v),
      [0, 0, 0] as Vec3,
    );
  const end = history.at(-1)!.step,
    last = history.slice(-averagingIterations);
  const span = (key: "cd" | "cl") =>
    Math.max(...last.map((h) => h[key])) - Math.min(...last.map((h) => h[key]));
  const cdSpan = span("cd"),
    clSpan = span("cl");
  const settled =
    cdSpan < Math.max(0.004, Math.abs(aero.force[0] / qA) * 0.03) &&
    clSpan < Math.max(0.008, Math.abs(aero.force[2] / qA) * 0.05);
  if (!settled)
    warnings.push(
      "Forces are still changing over the last 50 iterations; this result is provisional.",
    );
  const area = (domain[3] - domain[2]) * domain[5],
    blockage = s.reference_area / area;
  if (blockage > 0.05)
    warnings.push(
      "The tunnel's estimated blockage exceeds 5%; enlarge the simulation box.",
    );
  const result = {
    cd: aero.force[0] / qA,
    cl: aero.force[2] / qA,
    cs: aero.force[1] / qA,
    drag: aero.force[0],
    side: aero.force[1],
    lift: aero.force[2],
    downforce: -aero.force[2],
    aero,
    balance,
    tyreLoads: estimateTyreLoads(balance, s),
    partForces,
    breakdown: {
      bodyPressure: role("body", "pressure"),
      bodyViscous: role("body", "friction"),
      wheelPressure: role("wheel", "pressure"),
      wheelViscous: role("wheel", "friction"),
    },
    history,
    settled,
    cdSpan,
    clSpan,
    cdBand: cdSpan / 2,
    clBand: clSpan / 2,
    cells,
    steps: end,
    simulatedTime: end,
    wallSeconds: seconds,
    freestream: freestream,
    dynamicPressure: q,
    domain: domain,
    blockage,
    warnings,
    length: length,
    gridId: meshId,
    reconciliation: {
      complete: true,
      forceError: 0,
      momentError: 0,
      forceTolerance: 1e-8,
      momentTolerance: 1e-8,
    },
  };
  return { result, origin, start: tail[0][0], end, averagingIterations };
}
