import { useEffect, useRef, useState } from "react";
import { Pause, Play, Rotate3D } from "lucide-react";
import { gt4rs, GT4RS_PAINT } from "../geometry/gt4rs";
import { buildParts, DEFAULT_IMPORT } from "../geometry/model";
import { DEFAULT_SETTINGS } from "../solver/types";
import { DEFAULT_VIZ } from "../store/app";
import { Stage } from "../viz/stage";

// The launch screen does not need the GPU solver visualisation buffers.
// Keep the static poster when motion or data use is restricted.
export function GTPreview() {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage | null>(null);
  const [playing, setPlaying] = useState(DEFAULT_VIZ.playing);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const target = host.current!;
    const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    if (!DEFAULT_VIZ.playing || connection?.saveData) return;
    let cancelled = false;
    const start = window.setTimeout(async () => {
      const raw = await gt4rs(true).catch(() => null);
      if (cancelled || !raw) return;
      if (!target.isConnected) return;
      let s: Stage;
      try { s = new Stage(target, true); } catch { return; }
      stage.current = s;
      s.gizmoInset.size = 0;
      s.setParts(buildParts(raw, { ...DEFAULT_IMPORT, split: false }), "gt4rs");
      s.setHelpers(false);
      s.setDriving(DEFAULT_SETTINGS);
      s.setViz({ ...DEFAULT_VIZ, finish: GT4RS_PAINT });
      s.setView("iso", false);
      setReady(true);
    }, 420);
    return () => { cancelled = true; clearTimeout(start); stage.current?.dispose(); stage.current = null; };
  }, []);
  return <div className={`gt-view ${ready ? "ready" : ""}`}>
    <div className="gt-scene" ref={host} />
    {ready && <div className="gt-legend">
      <span><Rotate3D size={17}/> Drag to orbit · Illustrative flow</span>
      <button className="icon-btn" aria-label={playing ? "Pause GT preview" : "Play GT preview"}
        onClick={() => {
          stage.current?.setViz({...DEFAULT_VIZ,finish: GT4RS_PAINT, playing:!playing});
          setPlaying(!playing);
        }}>{playing ? <Pause size={15}/> : <Play size={15}/>}</button>
    </div>}
  </div>;
}
