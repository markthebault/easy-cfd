import { useEffect, useState } from "react";
import type { Stage } from "../viz/stage";
import { stages } from "./StageView";

type Point = NonNullable<ReturnType<Stage["inspectSurface"]>>;

export function SurfaceReadout({ pressure, left, bottom, triangles }: {
  pressure: boolean; left: number; bottom: number; triangles: number;
}) {
  const [points, setPoints] = useState<Point[]>([]);
  useEffect(() => {
    const stage = stages.main;
    if (!stage) return;
    const canvas = stage.renderer.domElement;
    let timer: number;
    let start: PointerEvent | null = null;
    // Pick two visible samples after the camera settles. Avoid a full scan on large imports.
    const suggest = () => {
      const width = canvas.clientWidth - left;
      const height = canvas.clientHeight - bottom;
      if (!pressure || width < 720 || height < 630 || triangles > 150000) return;
      const samples: Point[] = [];
      for (const u of [.19, .28, .4, .54, .67, .78]) {
        for (const v of [-.08, .02, .10]) {
          const point = stage.inspectSurface(left + u*width, height*(.5+v));
          if (point && Number.isFinite(point.pressure)) samples.push(point);
        }
      }
      samples.sort((a,b) => a.pressure-b.pressure);
      const low = samples[0];
      const high = samples.reverse().find(p => !low || Math.abs(p.x-low.x) > 160);
      setPoints([low, high].filter((p): p is Point => !!p));
    };
    const reset = () => {
      setPoints(current => current.length ? [] : current);
      clearTimeout(timer);
      timer = window.setTimeout(suggest, 320);
    };
    const down = (e: PointerEvent) => { start = e.isPrimary && e.button === 0 ? e : null; };
    const up = (e: PointerEvent) => {
      if (!start || e.pointerId !== start.pointerId || Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY) > 5) return;
      start = null;
      const hit = stage.inspectSurface(e.clientX,e.clientY);
      if (!hit) { reset(); return; }
      clearTimeout(timer);
      setPoints([hit]);
    };
    reset();
    window.addEventListener("resize", reset);
    stage.controls.addEventListener("change", reset);
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointerup", up);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("resize", reset);
      stage.controls.removeEventListener("change", reset);
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointerup", up);
    };
  }, [pressure, left, bottom, triangles]);

  return <div className="surface-readout" aria-live="polite">
    {points.map(point => {
      const {x,y,name,cp} = point;
      const pa = Math.round(point.pressure);
      const compact = innerWidth <= 1020 || innerHeight <= 540;
      const offset = Math.max(left+78-x, Math.min(0, innerWidth-78-x));
      const below = y < (compact ? 282 : 254) && y + (compact ? 95 : 168) < innerHeight-bottom;
      return <div key={x} className={`surface-pin ${below ? "below" : ""}`} style={{
        left:x, top:y, "--tone": pressure ? (cp < 0 ? "#8ec7ff" : "#ff986e") : "#98f4d0",
        "--shift": offset+"px",
      } as React.CSSProperties}>
        <div>
          <span>{name}</span>
          {pressure ? Number.isFinite(cp) ? <>
            <strong>{pa > 0 ? "+" : ""}{pa} Pa</strong>
            <small>{cp < 0 ? "Suction" : "Pressure"} · Cp {cp.toFixed(2)}</small>
          </> : <strong>No sample</strong> :
            <strong>{point.radius ? Math.round(point.radius*1000)+" mm radius" : point.triangles.toLocaleString()+" triangles"}</strong>}
        </div>
      </div>;
    })}
  </div>;
}
