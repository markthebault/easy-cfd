import { useEffect, useRef, useState } from "react";
import { Focus, Pause, Play, Rotate3D } from "lucide-react";
import { gt4rs, GT4RS_PAINT } from "../geometry/gt4rs";
import { buildParts, DEFAULT_IMPORT } from "../geometry/model";
import { DEFAULT_SETTINGS } from "../solver/types";
import { DEFAULT_VIZ } from "../store/app";
import { Stage } from "../viz/stage";
import type { WindMode } from "../viz/previewSmoke";

export function GTPreview({ speed, yaw }: {speed: number; yaw: number}) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage | null>(null);
  const [playing, setPlaying] = useState(DEFAULT_VIZ.playing);
  const [mode, setMode] = useState<WindMode>("ribbons");
  const [ready, setReady] = useState(false);
  const [active, setActive] = useState(() => {
    const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    return DEFAULT_VIZ.playing && !connection?.saveData;
  });
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!active) return;
    const target = host.current!;
    let cancelled = false;
    const start = window.setTimeout(async () => {
      try {
        const raw = await gt4rs(true);
        if (cancelled || !target.isConnected) return;
        const s = new Stage(target, true);
        stage.current = s;
        s.gizmoInset.size = 0;
        s.setParts(buildParts(raw, { ...DEFAULT_IMPORT, split: false }), "gt4rs");
        s.setHelpers(false);
        s.setView("iso", false);
        setReady(true);
      } catch {
        if (!cancelled) {
          stage.current?.dispose();
          stage.current = null;
          setFailed(true);
        }
      }
    }, 240);
    return () => { cancelled = true; clearTimeout(start); stage.current?.dispose(); stage.current = null; };
  }, [active]);
  useEffect(() => {
    stage.current?.setDriving({...DEFAULT_SETTINGS, speed_kmh: speed, yaw_deg: yaw});
  }, [ready, speed, yaw]);
  useEffect(() => {
    stage.current?.setViz({ ...DEFAULT_VIZ, finish: GT4RS_PAINT, playing, windMode: mode });
  }, [ready, playing, mode]);

  return <>
    <div className={`gt-scene ${ready ? "ready" : ""}`} ref={host}/>
    <div className="flow-switch">
      {ready && <>
        <button className="icon-btn" aria-label={playing ? "Pause GT preview" : "Play GT preview"}
          onClick={() => setPlaying(!playing)}>{playing ? <Pause size={15} fill="currentColor"/> : <Play size={15} fill="currentColor"/>}</button>
        {(["ribbons","particles","clean"] as const).map(key =>
          <button key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>{key}</button>)}
        <button className="icon-btn" aria-label="Reset camera" onClick={() => stage.current?.setView("iso", playing)}><Focus size={17}/></button>
      </>}
      {!active && <button onClick={() => setActive(true)}><Rotate3D size={17}/> Enable 3D</button>}
    </div>
    <span className="preview-note">{ready ? mode === "clean" ? "Drag to orbit" : "Illustrative airflow" : failed ? "Static preview" : "Illustrative preview"}</span>
  </>;
}
