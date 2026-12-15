// App shell: one full-screen wind tunnel with floating panels on top.

import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronUp, Loader2 } from "lucide-react";
import { domainFor } from "./solver/domain";
import type { Vec3 } from "./solver/types";
import { useStore } from "./store/store";
import { app, init } from "./store/app";
import { gridBounds } from "./store/geometry";
import { assessedAxles, assessedResult } from "./store/axleAnalysis";
import { DropOverlay, Toasts, TopBar, ViewBar } from "./ui/Chrome";
import { CompareView } from "./ui/CompareView";
import { EmptyState } from "./ui/EmptyState";
import { Help } from "./ui/Help";
import { LegendStack } from "./ui/Legend";
import { Library } from "./ui/Library";
import { LivePanel } from "./ui/LivePanel";
import { ResultsPanel } from "./ui/ResultsPanel";
import { SetupPanel } from "./ui/SetupPanel";
import { StageView, stages } from "./ui/StageView";
import { VizDock } from "./ui/VizDock";
import { SurfaceReadout } from "./ui/SurfaceReadout";
import { DrivingDock } from "./ui/DrivingDock";

const NONE: never[] = [];
const FlowWorkspace = lazy(() => import("./flow2d/FlowWorkspace").then(m => ({ default: m.FlowWorkspace })));

function useViewport() {
  const [size, setSize] = useState({ w: window.innerWidth, h: window.innerHeight });
  useEffect(() => {
    const on = () => setSize({ w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return size;
}

export function App() {
  const initialized3d = useRef(false);
  const [workspace, setWorkspace] = useState<"2d" | "3d">(() => new URLSearchParams(location.search).get("workspace") === "2d" ? "2d" : "3d");
  const changeWorkspace = (mode: "2d" | "3d") => {
    setWorkspace(mode);
    const url = new URL(location.href);
    if (mode === "2d") url.searchParams.set("workspace", "2d"); else url.searchParams.delete("workspace");
    history.replaceState(null, "", url);
  };
  const dark = useStore(app, (s) => s.dark);
  const view = useStore(app, (s) => s.view);
  const design = useStore(app, (s) => s.design);
  const hasDesign = !!design;
  const parts = useStore(app, (s) => s.parts);
  const partsVersion = useStore(app, (s) => s.partsVersion);
  const report = useStore(app, (s) => s.report);
  const live = useStore(app, (s) => s.live);
  const run = useStore(app, (s) => s.run);
  const viz = useStore(app, (s) => s.viz);
  const showBox = useStore(app, (s) => s.showBox);
  const step = useStore(app, (s) => s.step);
  const busy = useStore(app, (s) => s.busy);
  const [particles, setParticles] = useState(true);
  const [sceneFocus, setSceneFocus] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const vp = useViewport();
  useEffect(() => setExpanded(false), [view, design?.id, step, workspace]);
  useEffect(() => setSceneFocus(false), [view, design?.id]);

  useEffect(() => {
    if (workspace === "2d" || initialized3d.current) return;
    initialized3d.current = true;
    init();
    // Test hook (dev server only): lets the e2e scripts reach the stages and the store.
    if (import.meta.env.DEV) (window as unknown as Record<string, unknown>).__easycfd = { stages, app };
  }, [workspace]);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.style.colorScheme = dark ? "dark" : "light";
  }, [dark]);

  useEffect(() => {
    if (stages.main) setParticles(stages.main.particlesAvailable);
  }, [view, hasDesign, workspace]);

  const box = useMemo(() => {
    if (view !== "setup" || !design || !report || !(showBox || (step === "conditions" && design.settings.simulation_box))) return null;
    const b = gridBounds(parts) ?? { low: report.low as Vec3, high: report.high as Vec3 };
    return domainFor(design.settings, b.low, b.high) as number[];
  }, [view, design?.settings, report, showBox, step, parts]);

  const content =
    view === "live" && live
      ? { parts: live.parts, key: `live:${live.designName}:${live.parts.length}:${live.settings.speed_kmh}`, surface: null, field: live.field, ranges: live.ranges, helpers: false }
      : view === "results" && run
        ? { parts: run.parts, key: `run:${run.doc.id}`, surface: run.surface, field: run.field, ranges: run.ranges, helpers: false }
        : { parts: design ? parts : NONE, key: `setup:${partsVersion}`, surface: null, field: null, ranges: null, helpers: !!design };

  const driving = view === "live" ? live?.settings : view === "results" ? run?.doc.settings : design?.settings;
  const hasPanel = view === "live" || view === "results" || (view === "setup" && !!design);
  const showPanel = hasPanel && !sceneFocus;
  // Keep the car centred in the part of the screen the panels leave free.
  const compact = vp.w <= 1020 || vp.h <= 540;
  const landscape = vp.w >= 600 && vp.h <= 540;
  const narrow = vp.w <= 760 && !landscape;
  const panelWidth = landscape ? 320 : 384;
  const sheetHeight = narrow && showPanel ? Math.min(vp.h - 116, Math.max(270, Math.round(vp.h * 0.52))) : 0;
  const hasField = !!content.field;
  const insets = useMemo(() => ({
    left: !narrow && showPanel ? panelWidth : 0,
    bottom: sheetHeight + (compact && !hasField ? 42 : 0),
    top: compact ? (hasField ? 184 : 116) : 0,
  }), [showPanel, narrow, panelWidth, compact, sheetHeight, hasField]);
  const gizmo = useMemo(() => compact
    ? { right: 6, bottom: sheetHeight + 4, size: 60 }
    : { right: 16, bottom: 16, size: 92 }, [compact, sheetHeight]);

  if (workspace === "2d") return <Suspense fallback={<div className="busy glass">Opening 2D profiles…</div>}><FlowWorkspace onWorkspaceChange={changeWorkspace} /></Suspense>;

  return (
    <div className={`app view-${view} ${sceneFocus ? "scene-focus" : ""} ${hasField ? "has-field" : ""}`}
      style={{ "--sheet": `${sheetHeight}px`, "--panel-w": `${panelWidth}px` } as React.CSSProperties}>
      {hasPanel && (
        <StageView
          id="main"
          axles={view === "results" && run ? assessedAxles(run.doc) : driving?.axles}
          parts={content.parts}
          partsKey={content.key}
          surface={content.surface}
          animation={view === "results" ? run?.animation : undefined}
          animationRanges={run?.animationRanges}
          field={content.field}
          ranges={content.ranges}
          viz={viz}
          driving={driving}
          forces={view === "results" && run ? assessedResult(run.doc) : null}
          dark={dark}
          box={box}
          fitBox={!!box && showBox}
          helpers={content.helpers && !box && step === "car"}
          insets={insets}
          gizmo={gizmo}
        />
      )}
      <TopBar onWorkspaceChange={changeWorkspace} />
      {view === "compare" ? (
        <CompareView />
      ) : (
        <>
          {view === "setup" && !design && <EmptyState onProfiles={() => changeWorkspace("2d")} />}
          {hasPanel && (
            <aside className="panel" hidden={sceneFocus} data-testid="panel" key={view === "setup" ? design?.id : view}>
              {narrow && (
                <button className="sheet-size icon-btn" aria-expanded={expanded}
                  aria-label={expanded ? "Shrink panel" : "Expand panel"} onClick={() => setExpanded(!expanded)}>
                  {expanded ? <ChevronDown size={20} /> : <ChevronUp size={20} />}
                </button>
              )}
              {view === "setup" ? <SetupPanel /> : <div className="panel-body">{view === "live" ? <LivePanel /> : <ResultsPanel />}</div>}
            </aside>
          )}
          {hasPanel && <ViewBar />}
          {hasPanel && (view === "setup" || (view === "results" && viz.surface && !viz.slice && !viz.friction && !!run?.surface?.some(Boolean))) &&
            <SurfaceReadout key={content.key} pressure={view === "results"} left={insets.left} bottom={sheetHeight}
              triangles={content.parts.reduce((n,p) => n + p.positions.length / 9, 0)} />}
          {hasPanel && driving && !content.field && <DrivingDock conditions={driving} focused={sceneFocus} onFocus={() => setSceneFocus(v => !v)} />}
          {content.field && <VizDock animation={view === "results" ? run?.animation : undefined} friction={!!content.surface?.some(s=>s?.stressValid?.some(v=>v===1))} field={content.field} particles={particles} surface={!!content.surface?.some(Boolean)} forces={view === "results" && run ? assessedResult(run.doc) : null} driving={driving} focused={sceneFocus} onFocus={() => setSceneFocus(v => !v)} />}
          {content.field && (
            <LegendStack viz={viz} ranges={viz.animation && run?.animationRanges ? run.animationRanges : content.ranges} hasSurface={!!content.surface?.some(Boolean)} hasField={!!content.field} />
          )}
        </>
      )}
      {busy && (
        <div className="busy glass" role="status">
          <Loader2 size={16} className="spin" /> {busy}
        </div>
      )}
      <DropOverlay />
      <Library />
      <Help />
      <Toasts />
    </div>
  );
}
