import { useMemo } from "react";
import { ScanLine, X } from "lucide-react";
import { app, partsBounds, setViz } from "../store/app";
import { useStore } from "../store/store";
import type { LoadedRun } from "../store/types";
import { animatedOverview } from "../viz/analysis";
import { stages } from "./StageView";
import { Slider } from "./controls";

// Scan real field planes, with the same rectangular sampling window at every station.
export function WakeScan({ run }: { run: LoadedRun }) {
  const viz = useStore(app, s => s.viz);
  const bounds = useMemo(() => partsBounds(run.parts), [run.parts]);
  const f = run.field;
  if (!f || !run.parts.length || !run.surface?.some(Boolean)) return null;
  const [nx, ny, nz] = f.dims;
  const [dx, dy, dz] = f.spacing;
  const rear = bounds.high[0];
  const first = Math.max(0, Math.ceil((rear - f.origin[0]) / dx));
  const last = Math.min(nx - 1, Math.floor((rear + f.length - f.origin[0]) / dx));
  if (last <= first) return null;
  const position = (i: number) => f.origin[0] + i*dx;
  const active = viz.scan && viz.slice && !viz.animation && viz.sliceAxis === 0 && viz.sliceField === "speed";
  const changeView = () => {
    const overview = animatedOverview(viz, f, bounds);
    if (active) {
      setViz(overview);
      stages.main?.setView("iso", viz.playing);
    } else {
      const station = first + Math.round((last - first) * .22);
      setViz({...overview, scan: true, surface: false, streamlines: false, slice: true, sliceAxis: 0,
        sliceField: "speed", slicePos: position(station), sliceTracers: true});
      stages.main?.setView("iso", viz.playing, false, "scan");
    }
  };
  if (!active) return <button className="scan-start" onClick={changeView}><ScanLine size={17}/> Scan wake</button>;

  const station = Math.max(first, Math.min(last, Math.round((viz.slicePos - f.origin[0])/dx)));
  let sum = 0, count = 0;
  for (let k = 0; k < nz; k++) {
    const z = f.origin[2] + k*dz;
    if (z < bounds.low[2] || z > bounds.high[2]) continue;
    for (let j = 0; j < ny; j++) {
      const y = f.origin[1] + j*dy;
      if (y < bounds.low[1] || y > bounds.high[1]) continue;
      const i = station + nx*(j + ny*k);
      if (f.solid[i]) continue;
      const speed = Math.hypot(f.u[i], f.v[i], f.w[i]);
      if (Number.isFinite(speed)) { sum += speed; count++; }
    }
  }
  const mean = sum / count;
  const difference = (mean / f.freestream - 1) * 100;
  return <section className="wake-scan" aria-label="Wake scan">
    <div><ScanLine size={18}/> Wake scan
      <button className="icon-btn" onClick={changeView} aria-label="Return to aero overview"><X size={17}/></button>
    </div>
    <Slider label="Behind the car" value={station} min={first} max={last} step={1}
      display={`${(position(station)-rear).toFixed(2)} m`} onChange={i => setViz({slicePos:position(i)})}/>
    <output>{count ? <><strong>{mean.toFixed(1)} m/s</strong> {Math.abs(difference).toFixed(1)}% {difference > 0 ? "faster" : "slower"} than the inlet</> : "No fluid samples"}</output>
    <small>Mean speed inside the outlined rectangle, sized to the car’s width and height.</small>
  </section>;
}
