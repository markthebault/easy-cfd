import { Car, Check, Play, Wind } from "lucide-react";
import { useStore } from "../store/store";
import { app, goStep, type Step } from "../store/app";
import { CarStep } from "./CarStep";
import { ConditionsStep } from "./ConditionsStep";
import { RunStep } from "./RunStep";
import { fmt, qualityLabel } from "./format";

export function SetupPanel() {
  const step = useStore(app, (s) => s.step);
  const design = useStore(app, (s) => s.design);
  const report = useStore(app, (s) => s.report);
  const parts = useStore(app, (s) => s.parts);
  const confirmed = useStore(app, (s) => s.confirmed);
  if (!design) return null;
  const s = design.settings;
  const carDone = confirmed && !!report && report.errors.length === 0;
  const d = report?.dimensions ?? [0, 0, 0];
  const order: Step[] = ["car", "conditions", "run"];
  const idx = order.indexOf(step);
  const steps: { id: Step; title: string; summary: string; done: boolean; locked: boolean }[] = [
    {
      id: "car",
      title: "Car",
      summary: `${fmt(d[0], 2)} × ${fmt(d[1], 2)} × ${fmt(d[2], 2)} m · ${parts.filter((p) => p.enabled).length} parts${carDone ? "" : " · not checked"}`,
      done: carDone,
      locked: false,
    },
    {
      id: "conditions",
      title: "Conditions",
      summary: `${Math.round(s.speed_kmh)} km/h · ${s.yaw_deg}° yaw · ${fmt(s.reference_area, 2)} m²${s.simulation_box ? " · custom box" : ""}`,
      done: carDone && idx > 1,
      locked: !carDone,
    },
    { id: "run", title: "Run", summary: qualityLabel(s), done: false, locked: !carDone },
  ];

  return (
    <>
      <nav className="steps" aria-label="Simulation setup">
        {steps.map((st, i) => {
          const active = st.id === step;
          const Icon = [Car, Wind, Play][i];
          return (
            <button key={st.id} className="step-head" disabled={st.locked}
              aria-current={active ? "step" : undefined} title={st.locked ? "Check the car first" : st.summary}
              onClick={() => goStep(st.id)} data-testid={`step-${st.id}`}>
              <span className="step-num">{st.done && !active ? <Check size={15} strokeWidth={3} /> : <Icon size={16}/>}</span>
              {st.title}
            </button>
          );
        })}
      </nav>
      {step === "car" ? <CarStep /> : step === "conditions" ? <ConditionsStep /> : <RunStep />}
    </>
  );
}
