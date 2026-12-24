import { useState } from "react";
import { Box, Sparkles, Orbit, CircleGauge, Focus, Maximize2, PanelLeftOpen, Pause, Play, SlidersHorizontal, Wind } from "lucide-react";
import { drivingVelocity, type DrivingConditions } from "../viz/driving";
import { app, setViz } from "../store/app";
import { useStore } from "../store/store";
import { stages } from "./StageView";
import { Segmented } from "./controls";
import { boundaryLine } from "./format";

export function DrivingDock({ conditions, focused, onFocus }: { conditions: DrivingConditions; focused: boolean; onFocus: () => void }) {
  const v = useStore(app, s => s.viz);
  const yaw = conditions.yaw_deg;
  const particles = v.windMode === "particles";
  const speed = Math.hypot(...drivingVelocity(conditions));
  const [options, setOptions] = useState(false);
  const setup = useStore(app, s => s.view === "setup");
  return <>
    {setup && <div className="air-readout" aria-hidden="true">
      <span><Wind size={16}/> Inlet velocity</span>
      <strong>{speed.toFixed(1)} <small>m/s</small></strong>
      <div className="wind-bearing"><i style={{transform: `rotate(${-yaw}deg)`}}/> {yaw}° yaw</div>
    </div>}
    <div className="driving-dock">
    <div className={`driving-preview glass ${options ? "show-options" : ""}`} role="region" aria-label="Driving preview">
      <div className="driving-heading">
        <button className="drive-play" aria-label={v.playing ? "Pause animation" : "Play animation"} onClick={() => setViz({ playing: !v.playing })}>{v.playing ? <Pause size={17} /> : <Play size={17} />}</button>
        <div><b>{v.playing ? "Flow preview" : "Preview paused"}</b><span>{Math.round(conditions.speed_kmh)} km/h · {yaw === 0 ? "Head-on wind" : `${yaw > 0 ? "+" : ""}${yaw}° crosswind`}</span></div>
        <button className="icon-btn preview-options" aria-label="Preview settings" aria-expanded={options} onClick={() => setOptions(!options)}><SlidersHorizontal size={18}/></button>
        <button className="icon-btn" aria-label={focused ? "Show setup" : "Expand view"} title={focused ? "Show setup" : "Expand view"} onClick={onFocus}>{focused ? <PanelLeftOpen size={17} /> : <Maximize2 size={17} />}</button>
        <button className="icon-btn" aria-label="Reset preview camera" title="Reset view" onClick={() => { setViz({orbit:false}); stages.main?.setView("iso", v.playing); }}><Focus size={17} /></button>
      </div>
      <div className="driving-controls">
        <button className={`drive-chip ${v.windDirection && !particles ? "on" : ""}`} aria-pressed={v.windDirection && !particles} onClick={() => setViz({ windDirection: !v.windDirection || particles, windMode: "ribbons" })}><Wind size={15} />Smoke</button>
        <button className="drive-chip" aria-pressed={v.windDirection && particles}
          onClick={() => setViz({windMode: "particles", windDirection: !v.windDirection || !particles})}>
          <Sparkles size={15}/> Particles
        </button>
        <button className={`drive-chip ${v.motion ? "on" : ""}`} aria-pressed={v.motion} onClick={() => setViz({ motion: !v.motion })}><CircleGauge size={15} />Road &amp; tyres</button>
        <Segmented<number> label="Preview playback speed" size="sm" value={v.flowSpeed} options={[{ value: 0.25, label: "¼×" }, { value: 0.5, label: "½×" }, { value: 1, label: "1×" }]} onChange={flowSpeed => setViz({ flowSpeed })} />
      </div>
      {setup && <div className="finish-strip">
        <div className="finishes" role="group" aria-label="Preview paint">
          {Object.entries({Sunburst:"#e2ad38", Ember:"#ff541a", Pearl:"#bfcee0", Azure:"#267bff", Lagoon:"#12bfac", Graphite:"#3b4352"}).map(([name, color]) =>
            <button key={name} title={name} aria-label={name + " paint"} aria-pressed={!v.meshView && (v.finish ?? "#ff541a") === color}
              onClick={() => setViz({finish:color, meshView:false})}><i style={{backgroundColor:color}}/></button>)}
        </div>
        <button className="drive-chip" aria-pressed={!!v.meshView} onClick={() => setViz({meshView:!v.meshView})}><Box size={15}/> Mesh</button>
        <button className="drive-chip" aria-pressed={!!v.orbit} onClick={() => setViz({orbit:!v.orbit})}><Orbit size={15}/> Orbit</button>
      </div>}
      <div className="driving-caption">
        <span>{setup ? "Illustrative flow · Tap a part to inspect" : "Illustrative flow"}</span>
        <span>{boundaryLine(conditions)}</span>
      </div>
    </div>
  </div></>;
}
