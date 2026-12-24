import { useRef, useState } from "react";
import { ArrowUpRight, Car, ChevronRight, Clock, Gauge, MoveRight, Play, SlidersHorizontal, Upload, Waves, Wind } from "lucide-react";
import { DEFAULT_OFFICIAL_MODEL, OFFICIAL_MODELS, officialModel, type OfficialModelId } from "../geometry/officialModels";
import { useStore } from "../store/store";
import { app, importFiles, loadGT, loadOfficialModel, loadSample, openDesign, setConfirmed } from "../store/app";
import { openRun, startRun } from "../store/runs";
import { drivingVelocity } from "../viz/driving";
import { DEFAULT_SETTINGS } from "../solver/types";
import { GTPreview } from "./GTPreview";
import { Toggle } from "./controls";
import { fmtDate, verticalLoad } from "./format";

interface DialProps {
  label: string;
  unit: string;
  min: number;
  max: number;
  value: number;
  onChange: (value: number) => void;
}

function Dial({ label, unit, min, max, value, onChange }: DialProps) {
  const pos = (value - min) / (max - min) * 100;
  const zero = min < 0 ? 50 : 0;
  return <label className="wind-dial">
    <span>{min < 0 ? <MoveRight size={17} style={{transform: `rotate(${-value}deg)`}}/> : <Wind size={17}/>}{label}</span>
    <output>{value > 0 && min < 0 && "+"}{value}<small>{unit}</small></output>
    <input type="range" min={min} max={max} value={value} aria-label={label} aria-valuetext={value + " " + unit}
      style={{"--lo": Math.min(zero,pos) + "%", "--hi": Math.max(zero,pos) + "%"} as React.CSSProperties}
      onChange={event => onChange(event.currentTarget.valueAsNumber)} />
  </label>;
}

export function EmptyState({ onProfiles }: { onProfiles: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [modelId, setModelId] = useState<OfficialModelId>(DEFAULT_OFFICIAL_MODEL);
  const [wing, setWing] = useState(false);
  const [speed, setSpeed] = useState(DEFAULT_SETTINGS.speed_kmh);
  const [yaw, setYaw] = useState(DEFAULT_SETTINGS.yaw_deg);
  const designs = useStore(app, s => s.designs);
  const runs = useStore(app, s => s.runs);
  const busy = useStore(app, s => !!s.busy);
  const model = officialModel(modelId);
  const velocity = Math.hypot(...drivingVelocity({ ...DEFAULT_SETTINGS, speed_kmh: speed, yaw_deg: yaw }));
  const pressure = 0.5 * DEFAULT_SETTINGS.density * velocity ** 2;

  async function launch(quick: boolean) {
    if (app.get().busy) return;
    const id = await loadOfficialModel(modelId, {speed_kmh: speed, yaw_deg: yaw});
    const { design, report, parts, view } = app.get();
    if (!quick || !id || design?.id !== id || view !== "setup" || !report || report.errors.length ||
        report.warnings.length || report.openParts.length || parts.filter(p => p.role === "wheel").length !== 4) return;
    setConfirmed(true);
    await startRun();
  }

  return <main className="empty">
    <section className="tunnel" aria-label="Interactive wind tunnel">
      <GTPreview model={model} speed={speed} yaw={yaw}/>
      <div className="model-title" style={{ "--model-accent": model.accent } as React.CSSProperties}>
        <div className="model-make">{model.make}</div>
        <h1>{model.titlePrefix} <em>{model.titleEmphasis}</em></h1>
        <div className="model-bar">
          <div className="model-picker" role="group" aria-label="Example models">
            {OFFICIAL_MODELS.map(item => (
              <button
                key={item.id}
                type="button"
                aria-pressed={item.id === modelId}
                data-testid={`select-model-${item.id}`}
                disabled={busy}
                onClick={() => setModelId(item.id)}
              >
                {item.shortLabel}
              </button>
            ))}
          </div>
          <button className="edit-car" data-testid={model.testId} disabled={busy} onClick={() => launch(false)}>
            <SlidersHorizontal size={15}/> Edit setup <ChevronRight size={14}/>
          </button>
        </div>
      </div>
      <div className="wind-metrics">
        <div><span>Inlet speed</span><strong>{velocity.toFixed(1)} <small>m/s</small></strong></div>
        <div title="Dynamic pressure at the inlet, ½ρV²"><span>Dynamic pressure</span><strong>{Math.round(pressure)} <small>Pa</small></strong></div>
      </div>
      <div className="wind-console">
        <Dial label="Wind speed" unit="km/h" min={5} max={300} value={speed} onChange={setSpeed}/>
        <Dial label="Yaw" unit="°" min={-20} max={20} value={yaw} onChange={setYaw}/>
        <button className="quick-launch" disabled={busy} onClick={() => launch(true)}>
          <Play fill="currentColor" size={20}/><span>Run simulation<small>Quick · Browser OpenFOAM</small></span>
        </button>
      </div>
    </section>
    <div className="launch-rail">
      <button onClick={() => input.current?.click()} title="STL, OBJ, GLB or glTF" disabled={busy}><Upload/> Import model</button>
      <input ref={input} type="file" hidden multiple accept=".stl,.obj,.glb,.gltf" onChange={e => {
        if (e.target.files?.length) importFiles([...e.target.files], false);
        e.target.value = "";
      }}/>
      <button onClick={loadGT} data-testid="try-gt" disabled={busy}><Gauge/> Aero GT</button>
      <div className="classic-launch">
        <button onClick={() => loadSample(wing)} data-testid="try-sample" disabled={busy}><Car/> Classic sample</button>
        <Toggle checked={wing} onChange={setWing} label="with rear wing"/>
      </div>
      <button onClick={onProfiles}><Waves/> 2D profiles <ArrowUpRight size={14}/></button>
    </div>
    {model.credit && <p className="model-credit">
      {model.shortLabel} geometry adapted from{" "}
      <a href={model.credit.sourceUrl} target="_blank" rel="noreferrer">{model.credit.title}</a>{" "}
      by{" "}
      <a href={model.credit.authorUrl} target="_blank" rel="noreferrer">{model.credit.author}</a>{" "}
      (<a href={model.credit.licenseUrl} target="_blank" rel="noreferrer">{model.credit.license}</a>).
    </p>}
    {(designs.length > 0 || runs.length > 0) && <section className="recent">
      <div className="recent-title"><Clock size={15}/> Recent</div>
      <ul>
        {designs.slice(0, 3).map(d => <li key={d.id}><button onClick={() => openDesign(d.id)}>
          <b>{d.name}</b><span>Design · {fmtDate(d.updatedAt)}</span>
        </button></li>)}
        {runs.slice(0, 3).map(r => {
          const v = verticalLoad(r.result);
          return <li key={r.id}><button onClick={() => openRun(r.id)}>
            <b>{r.designName}</b><span>Cd {r.result.cd.toFixed(3)} · {v.label} {v.kg.toFixed(0)} kg · {fmtDate(r.createdAt)}</span>
          </button></li>;
        })}
      </ul>
    </section>}
  </main>;
}
