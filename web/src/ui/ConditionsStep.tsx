// Step 2: driving conditions and the simulation box.

import { useMemo } from "react";
import { ArrowRight, Box, Wand2 } from "lucide-react";
import { axleError, detectedAxles, resolvedAxles, suggestAxles } from "../solver/aero";
import { toSolverParts } from "../store/geometry";
import { domainFor, validateDomain } from "../solver/domain";
import type { SimulationBox, Vec3 } from "../solver/types";
import { useStore } from "../store/store";
import { app, goStep, setSettings } from "../store/app";
import { gridBounds } from "../store/geometry";
import { Badge, Checkbox, Field, NumberField, Segmented, Slider } from "./controls";
import { fmt } from "./format";
import { VehicleWeightFields } from "./VehicleWeightFields";
import { weightInputError } from "../solver/tyreLoads";

function YawPreview({ yaw }: { yaw: number }) {
  const a = (yaw * Math.PI) / 180;
  // Air moves toward +X with a lateral component U·tan(yaw); screen y points down, world +Y up.
  const dx = Math.cos(a), dy = -Math.sin(a);
  const arrows = [-18, 0, 18];
  return (
    <svg className="yaw-preview" viewBox="0 0 120 64" aria-hidden>
      {arrows.map((o) => {
        const cx = 26, cy = 32 + o;
        return (
          <g key={o} className="yaw-arrow">
            <line x1={cx - dx * 12} y1={cy - dy * 12} x2={cx + dx * 12} y2={cy + dy * 12} />
            <path d={`M${cx + dx * 12},${cy + dy * 12} l${-dx * 6 - dy * 4},${-dy * 6 + dx * 4} M${cx + dx * 12},${cy + dy * 12} l${-dx * 6 + dy * 4},${-dy * 6 - dx * 4}`} />
          </g>
        );
      })}
      <rect className="yaw-car" x={52} y={22} width={56} height={20} rx={8} />
      <rect className="yaw-glass" x={66} y={25} width={20} height={14} rx={4} />
      <text className="yaw-front" x={52} y={58}>front</text>
    </svg>
  );
}

export function ConditionsStep() {
  const design = useStore(app, (s) => s.design)!;
  const report = useStore(app, (s) => s.report);
  const showBox = useStore(app, (s) => s.showBox);
  const s = design.settings;
  // The tunnel is sized from every part that shapes the grid (also groups switched off).
  const parts = useStore(app, (s) => s.parts);
  const bounds = useMemo(() => gridBounds(parts), [parts]);
  const low = (bounds?.low ?? report?.low ?? [0, 0, 0]) as Vec3;
  const high = (bounds?.high ?? report?.high ?? [1, 1, 1]) as Vec3;
  const domain = domainFor(s, low, high);
  const boxError = validateDomain(domain, low, high);
  const blockage = s.reference_area / ((domain[3] - domain[2]) * domain[5]);
  const estimate = report?.frontalArea ?? 0;
  const setBox = (patch: Partial<SimulationBox>) => {
    const cur = s.simulation_box ?? { x_min: domain[0], x_max: domain[1], y_min: domain[2], y_max: domain[3], z_max: domain[5] };
    setSettings({ simulation_box: { ...cur, ...patch } });
  };
  const box = s.simulation_box;
  const axles = resolvedAxles(s.axles, toSolverParts(parts));
  const suggested = suggestAxles(toSolverParts(parts));
  const setAxle = (patch: Partial<NonNullable<typeof axles>>) => setSettings({axles:{frontX:axles?.frontX ?? 0,rearX:axles?.rearX ?? 0,centrelineY:axles?.centrelineY ?? 0,confirmed:false,source:"manual",...patch}});
  const axleProblem = axleError(axles,low,high);

  return (
    <>
    <div className="step-body">
      <div className="speed-block">
        <div className="speed-line">
          <Slider label="Wind speed" min={5} max={300} value={s.speed_kmh} display={`${(s.speed_kmh / 3.6).toFixed(1)} m/s`} onChange={speed_kmh => setSettings({ speed_kmh })} />
          <NumberField label="Speed in km/h" unit="km/h" min={5} max={300} width={110} value={s.speed_kmh} onChange={speed_kmh => setSettings({ speed_kmh })} />
        </div>
        <div className="presets" role="group" aria-label="Speed presets">
          {[50, 100, 130, 200, 250].map((v) => (
            <button key={v} aria-pressed={Math.round(s.speed_kmh) === v} className={`chip ${Math.round(s.speed_kmh) === v ? "on" : ""}`} onClick={() => setSettings({ speed_kmh: v })}>
              {v}
            </button>
          ))}
        </div>
      </div>

      <div className="group">
        <div className="yaw-row">
          <Slider label="Yaw (crosswind)" min={-20} max={20} step={1} value={s.yaw_deg} display={`${s.yaw_deg > 0 ? "+" : ""}${s.yaw_deg}°`} onChange={(v) => setSettings({ yaw_deg: v })} />
          <YawPreview yaw={s.yaw_deg} />
        </div>
      </div>

      <div className="group">
        <div className="group-title">
          <span>Road &amp; wheel motion</span>
          <Badge kind="neutral">{s.moving_ground && s.wheels ? "Rolling road" : !s.moving_ground && !s.wheels ? "Static wind tunnel" : "Custom motion"}</Badge>
        </div>
        <div className="boundary-options" role="group" aria-label="Road and wheel motion">
          <Checkbox checked={s.moving_ground} onChange={(v) => setSettings({ moving_ground: v })} label="Moving road" hint="Match road speed to wind speed." />
          <Checkbox checked={s.wheels} onChange={(v) => setSettings({ wheels: v })} label="Rotating wheels" hint="Spin the parts marked as wheels." />
        </div>
        <small className="field-hint" role="status">{!s.moving_ground && !s.wheels ? "Road and wheels stay fixed. Air still flows at the selected wind speed." : "Applies to the preview and simulation."}</small>
      </div>

      <div className="group">
        <Field label="Reference area" hint="Used for Cd and Cl. Keep it the same when you compare designs.">
          <div className="row gap-s">
            <NumberField value={s.reference_area} min={0.01} max={20} step={0.05} digits={2} unit="m²" label="Reference area" onChange={(v) => setSettings({ reference_area: v })} width={116} />
            {estimate > 0 && (
              <button className="btn ghost sm" onClick={() => setSettings({ reference_area: +estimate.toFixed(3) })} title="Projected frontal area of the enabled parts">
                <Wand2 size={14} /> Use estimate {fmt(estimate, 2)} m²
              </button>
            )}
          </div>
        </Field>
        <Field label="Air density">
          <NumberField value={s.density} min={0.5} max={1.5} step={0.005} digits={3} unit="kg/m³" label="Air density" onChange={(v) => setSettings({ density: v })} width={136} />
        </Field>
      </div>

      <details className="group" open={!!box}>
        <summary>
          Simulation box
          <Badge kind={blockage > 0.05 ? "warn" : "ok"} title="Reference area divided by the tunnel cross-section">
            Blockage {(blockage * 100).toFixed(1)} %
          </Badge>
        </summary>
        <Segmented<"auto" | "custom">
          label="Simulation box"
          value={box ? "custom" : "auto"}
          options={[{ value: "auto", label: "Automatic" }, { value: "custom", label: "Custom" }]}
          onChange={(v) => (v === "auto" ? setSettings({ simulation_box: null }) : setBox({}))}
        />
        {!box && <small className="field-hint">{s.engine === "lbm" ? "1 car length ahead, 2 behind, 0.75 to each side and above." : "3 car lengths ahead, 6 behind, 2 to each side and above."}</small>}
        {box && (
          <div className="box-grid">
            {([
              ["x_min", "Inlet X"], ["x_max", "Outlet X"], ["y_min", "Side −Y"], ["y_max", "Side +Y"], ["z_max", "Top Z"],
            ] as [keyof SimulationBox, string][]).map(([k, label]) => (
              <Field key={k} label={label}>
                <NumberField value={box[k]} step={0.1} digits={2} unit="m" label={label} invalid={!!boxError} onChange={(v) => setBox({ [k]: v })} />
              </Field>
            ))}
          </div>
        )}
        {boxError && <p className="inline-error">{boxError}</p>}
        <button className={`btn ghost sm ${showBox ? "active" : ""}`} onClick={() => app.set({ showBox: !showBox })}>
          <Box size={15} /> {showBox ? "Hide box" : "Show box in 3D"}
        </button>
        <small className="field-hint">
          Box {fmt(domain[1] - domain[0], 1)} × {fmt(domain[3] - domain[2], 1)} × {fmt(domain[5], 1)} m. The road is always at Z = 0.
        </small>
      </details>

      <div className="group" data-testid="axle-setup">
        <div className="group-title"><span>Aerodynamic balance</span><Badge kind={axleProblem ? "neutral" : "ok"}>{axleProblem ? "Axles needed" : `${fmt(axles!.rearX-axles!.frontX,3)} m wheelbase`}</Badge></div>
        <p className="field-hint">{axles?.source === "wheels" ? "Axles detected automatically from the marked wheel centres. You can adjust them below." : "Set the axle positions in the car frame. Front is toward −X. Runs can continue without balance."}</p>
        <div className="box-grid">
          <Field label="Front axle X"><NumberField label="Front axle X" value={axles?.frontX ?? 0} unit="m" step={.01} digits={3} onChange={frontX=>setAxle({frontX})} /></Field>
          <Field label="Rear axle X"><NumberField label="Rear axle X" value={axles?.rearX ?? 0} unit="m" step={.01} digits={3} onChange={rearX=>setAxle({rearX})} /></Field>
          <Field label="Centreline Y"><NumberField label="Centreline Y" value={axles?.centrelineY ?? 0} unit="m" step={.01} digits={3} onChange={centrelineY=>setAxle({centrelineY})} /></Field>
        </div>
        <button className="btn ghost sm" disabled={!suggested} onClick={()=>setSettings({axles:detectedAxles(toSolverParts(parts))})}><Wand2 size={14} /> Suggest from marked wheels</button>
        {!suggested && <small className="field-hint">No unambiguous pair of wheel axles found. Enter the positions manually.</small>}
        <Checkbox hint="Use these saved positions for this run’s balance." label="Confirm axle positions" checked={axles?.confirmed ?? false} onChange={confirmed=>setAxle({confirmed: confirmed && !axleError(axles ? {...axles,confirmed:true}:undefined,low,high)})} />
        {axleProblem && <p className="field-hint" role="status">{axleProblem}</p>}
        <details className="analysis-availability"><summary>What these loads mean</summary><p>Equivalent aerodynamic loads use the whole-car force and pitching moment about the road below the front axle. Drag acting above the road contributes to pitch. These are forces, not tyre loads or a model of vehicle mass and suspension.</p></details>
      </div>
      <div className="group" data-testid="vehicle-weight-setup">
        <div className="group-title"><span>Tyre load estimate</span><Badge kind="neutral">Optional</Badge></div>
        <p className="field-hint">Add the car’s static weight to the aerodynamic axle loads. Each result is the combined load on the front or rear tyre pair, on a level road at constant speed.</p>
        <VehicleWeightFields value={s} onChange={setSettings} />
        <small className="field-hint">You can also enter these values on a saved result without rerunning CFD.</small>
      </div>

    </div>
    <div className="step-actions">
      <button className="btn primary block" disabled={!!boxError || !!weightInputError(s)} onClick={() => goStep("run")}>
        Continue to run <ArrowRight size={17} />
      </button>
    </div>
    </>
  );
}
