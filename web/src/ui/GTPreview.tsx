import { useEffect, useRef, useState } from "react";
import { Focus, Pause, Play, Rotate3D } from "lucide-react";
import type { OfficialModel } from "../geometry/officialModels";
import { buildParts, DEFAULT_IMPORT } from "../geometry/model";
import { DEFAULT_SETTINGS } from "../solver/types";
import { DEFAULT_VIZ } from "../store/app";
import { Stage } from "../viz/stage";
import type { WindMode } from "../viz/previewSmoke";

export function GTPreview({ model, speed, yaw }: { model: OfficialModel; speed: number; yaw: number }) {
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

  const latest = useRef({ speed, yaw, playing, mode });
  latest.current = { speed, yaw, playing, mode };

  useEffect(() => {
    if (!active) {
      stage.current?.dispose();
      stage.current = null;
      setReady(false);
      return;
    }
    return () => {
      stage.current?.dispose();
      stage.current = null;
      setReady(false);
    };
  }, [active]);

  useEffect(() => {
    if (!active) return;
    const target = host.current!;
    let cancelled = false;
    const delay = stage.current ? 0 : 240;
    const start = window.setTimeout(async () => {
      try {
        const raw = await model.load(model.hasWing);
        if (cancelled || !target.isConnected) return;
        let s = stage.current;
        if (!s) {
          s = new Stage(target, true);
          stage.current = s;
          s.gizmoInset.size = 0;
          s.setHelpers(false);
        }
        s.setParts(buildParts(raw, { ...DEFAULT_IMPORT, split: false }), model.id);
        s.setView("iso", false);
        s.setDriving({ ...DEFAULT_SETTINGS, speed_kmh: latest.current.speed, yaw_deg: latest.current.yaw });
        s.setViz({ ...DEFAULT_VIZ, finish: model.paint, playing: latest.current.playing, windMode: latest.current.mode });
        setFailed(false);
        setReady(true);
      } catch {
        if (!cancelled && !stage.current) setFailed(true);
      }
    }, delay);
    return () => { cancelled = true; clearTimeout(start); };
  }, [active, model]);

  useEffect(() => {
    stage.current?.setDriving({ ...DEFAULT_SETTINGS, speed_kmh: speed, yaw_deg: yaw });
  }, [ready, speed, yaw]);

  useEffect(() => {
    stage.current?.setViz({ ...DEFAULT_VIZ, finish: model.paint, playing, windMode: mode });
  }, [ready, model.paint, playing, mode]);

  return <>
    <div
      className={`gt-scene ${ready ? "ready" : ""}`}
      style={ready ? undefined : { backgroundImage: `url("${model.poster}")` }}
      ref={host}
    />
    <div className="flow-switch">
      {ready && <>
        <button className="icon-btn" aria-label={playing ? "Pause GT preview" : "Play GT preview"}
          onClick={() => setPlaying(!playing)}>{playing ? <Pause size={15} fill="currentColor"/> : <Play size={15} fill="currentColor"/>}</button>
        {(["ribbons", "particles", "clean"] as const).map(key =>
          <button key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>{key}</button>)}
        <button className="icon-btn" aria-label="Reset camera" onClick={() => stage.current?.setView("iso", playing)}><Focus size={17}/></button>
      </>}
      {!active && <button onClick={() => setActive(true)}><Rotate3D size={17}/> Enable 3D</button>}
    </div>
    <span className="preview-note">{ready ? mode === "clean" ? "Drag to orbit" : "Illustrative airflow" : failed ? "Static preview" : "Illustrative preview"}</span>
  </>;
}
