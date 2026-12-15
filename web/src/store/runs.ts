import { animatedOverview } from "../viz/analysis";
import { computeLease } from "../engine/computeLease";
import { OPENFOAM_COMING_SOON } from "../engine/features";
import { backendAvailable } from "../engine/connection";
// Running simulations, saving them, reopening them and exporting them.

import type { Part } from "../geometry/model";
import type { SurfaceSample, VizField } from "../solver/extract";
import { cancelOpenFoamRun, startOpenFoamRun } from "./openfoamRuns";
import type { FlowAnimation } from "../solver/animation";
import { runBrowserOpenFoam } from "../engine/wasm";
import type { VehicleWeight } from "../solver/types";
import { estimateTyreLoads, weightInputError } from "../solver/tyreLoads";
import { resolvedAxles } from "../solver/aero";
import { assessedResult, detectRunAxles } from "./axleAnalysis";
import { app, partsBounds, refreshLists, setSettings, toast, vizForCar, type LiveState } from "./app";
import { decodeField, decodeSurface, encodeField, encodeSurface } from "./codec";
import { cacheAnimation, restoreAnimation } from "./animationCache";
import { collectFiles, get, newId, put, remove, removeAnimationFrames, sha256 } from "./db";
import { buildDesignParts, partKey, rawFromSource, summarize, toSolverParts, type RawPart } from "./geometry";
import { animationRanges, computeRanges, mergeRanges } from "./ranges";
import type { LoadedRun, RunDoc } from "./types";

let controller: AbortController | null = null;

function patchLive(p: Partial<LiveState>) {
  app.set((s) => (s.live ? { live: { ...s.live, ...p } } : {}));
}

function resultView(parts: Part[], field: VizField | null, surface?: (SurfaceSample | null)[] | null) {
  const viz = app.get().viz;
  if (!parts.length) return viz;
  const bounds = partsBounds(parts);
  const base = vizForCar(viz, bounds.low, bounds.high);
  if (!field || !surface?.some(Boolean) || !base.surface || base.slice || base.friction || base.surfaceFlow ||
      base.forces || base.pressureCloud || base.wake || (!base.smoke && base.stream.layout !== "overview")) return base;
  return animatedOverview(base, field, bounds);
}

/** Save a finished run (either engine) in the browser and show it. */
export async function saveAndShow(doc: RunDoc, enabled: Part[], field: VizField | null, surface: SurfaceSample[] | null, animation?: FlowAnimation, shouldShow: () => boolean = () => true) {
  doc = detectRunAxles(doc, enabled);
  const keys = enabled.map(partKey);
  try {
    if (field) {
      const recording = await cacheAnimation(doc.id,animation);
      await put("fields", { id: doc.id, field: encodeField(field), surface: encodeSurface(keys, surface ?? []), ...recording });
    }
    await put("runs", doc);
  } catch (e) {
    toast(`The result could not be saved in the browser (${e instanceof Error ? e.message : String(e)}). It is shown but will be lost on reload.`, "error");
  }
  refreshLists();
  if (!shouldShow()) return;
  const ranges = computeRanges(field, surface, doc.result.freestream, doc.settings.density);
  app.set({ view: "results", live: null, viz: resultView(enabled, field, surface), run: { doc, parts: enabled, field, surface, ranges, animation, animationRanges: animation ? animationRanges(animation, doc.settings.density) : undefined } });
}

/** Add a separately versioned weight assessment without changing the original CFD snapshot. */
export async function assessTyreLoads(patch: Partial<VehicleWeight>) {
  const run = app.get().run;
  if (!run) return;
  const previous = run.doc.tyreLoadAssessment?.inputs ?? run.doc.settings;
  const inputs = {vehicle_mass_kg: previous.vehicle_mass_kg, front_weight_percent: previous.front_weight_percent, ...patch};
  const doc: RunDoc = {...run.doc, tyreLoadAssessment: {version: "steady-axle-loads-1", assessedAt: Date.now(), inputs,
    loads: estimateTyreLoads(assessedResult(run.doc).balance, inputs)}};
  app.set({run: {...run, doc}});
  try {
    await put("runs", doc);
    await refreshLists();
  } catch {
    toast("The tyre load assessment could not be saved. It will be lost on reload.", "error");
  }
}

export async function startRun() {
  const s = app.get();
  let design = s.design;
  if (!design || !s.report || s.report.errors.length || !s.confirmed) return;
  if (!design.settings.axles || design.settings.axles.source === "wheels") {
    const axles = resolvedAxles(design.settings.axles,toSolverParts(s.parts));
    if (JSON.stringify(axles) !== JSON.stringify(design.settings.axles)) {
      setSettings({axles});
      design = {...design, settings:{...design.settings,axles}};
    }
  }
  const weightError = weightInputError(design.settings);
  if (weightError) { toast(weightError, "error"); return; }
  if (design.settings.engine === "openfoam") {
    if (!backendAvailable()) { toast(OPENFOAM_COMING_SOON, "error"); return; }
    return startOpenFoamRun();
  }
  const settings = { ...design.settings, engine: "wasm" as const };
  const enabled = s.parts.filter((p) => p.enabled && s.groups.find(g=>g.id===p.group)?.enabled !== false);
  const solverParts = toSolverParts(s.parts);
  const geometry = summarize(s.parts, s.report, s.groups);
  const { low, high } = partsBounds(enabled);
  controller = new AbortController();
  const signal = controller.signal;
  app.set({
    view: "live", viz: vizForCar({...s.viz, orbit:false, meshView:false}, low, high),
    live: {
      engine: "openfoam", runtime: "wasm", stage: "preparing", serverStage: "Loading browser OpenFOAM", fraction: 0,
      elapsed: 0, cells: 0, history: [],
      field: null, ranges: null, parts: enabled, settings, designName: design.name, snapshots: 0, error: null,
    },
  });
  let releaseLease: (()=>Promise<void>) | undefined;
  try {
    releaseLease=await computeLease(signal);
    const {result,field,surface}=await runBrowserOpenFoam(solverParts,settings,{
      signal,
      onProgress:p=>patchLive({stage:p.stage,serverStage:p.label,iteration:p.iteration,iterations:p.iterations,
        fraction:p.iterations?p.iteration/p.iterations:0,
        elapsed:p.elapsed,cells:p.cells,history:p.history}),
      onSnapshot:field=>{
        const live=app.get().live;
        if(live && !signal.aborted)patchLive({field,ranges:computeRanges(field,null,field.freestream,settings.density),snapshots:live.snapshots+1});
      },
    });
    if(signal.aborted)throw new DOMException("Simulation cancelled","AbortError");
    const doc:RunDoc={id:newId("r"),designId:design.id,designName:design.name,createdAt:Date.now(),settings,
      source:design.source,importOptions:design.importOptions,overrides:design.overrides,groups:design.groups,geometry,result,
      adapter:"OpenFOAM v2512 · WebAssembly · serial SIMPLE / k–ω SST · double precision",hasField:true};
    if(result.provenance)result.provenance.geometry=await sha256(new TextEncoder().encode(JSON.stringify([doc.source,doc.importOptions,doc.overrides,doc.geometry])).buffer);
    await saveAndShow(doc,enabled,field,surface);
  } catch(e) {
    if(signal.aborted || (e instanceof DOMException && e.name === "AbortError")){
      app.set({view:"setup",live:null,step:"run"});toast("Simulation cancelled.");
    }else patchLive({error:e instanceof Error?e.message:String(e)});
  } finally {
    await releaseLease?.();controller=null;
  }
}

export function cancelRun() {
  controller?.abort();
  cancelOpenFoamRun();
}

export function dismissLive() {
  app.set({ view: "setup", live: null, step: "run" });
}

// ---------------------------------------------------------------------------------------------
// Reopening
// ---------------------------------------------------------------------------------------------

const rawCache = new Map<string, RawPart[]>();

async function partsFor(doc: RunDoc): Promise<Part[]> {
  const key = JSON.stringify(doc.source);
  let raw = rawCache.get(key);
  if (!raw) {
    raw = await rawFromSource(doc.source);
    rawCache.set(key, raw);
    if (rawCache.size > 3) rawCache.delete(rawCache.keys().next().value!);
  }
  return buildDesignParts(raw, doc.importOptions, doc.overrides, doc.groups).filter((p) => p.enabled);
}

export async function loadRun(id: string): Promise<LoadedRun> {
  let doc = await get("runs", id);
  if (!doc) throw new Error("That run no longer exists.");
  if (doc.result.engine !== "openfoam") throw new Error("This result uses a retired solver. Open its design and run it again with OpenFOAM.");
  const fdoc = await get("fields", id);
  let parts: Part[] = [];
  let notice: string | undefined;
  try {
    parts = await partsFor(doc);
  } catch (e) {
    notice = `The car geometry could not be rebuilt: ${e instanceof Error ? e.message : String(e)}`;
  }
  const assessed = detectRunAxles(doc, parts);
  if (assessed !== doc) {
    doc = assessed;
    try { await put("runs", doc); } catch { notice ??= "Detected axles could not be saved in this browser."; }
  }
  const field = fdoc ? decodeField(fdoc.field) : null;
  const animation = fdoc ? await restoreAnimation(fdoc) : undefined;
  let surface: (SurfaceSample | null)[] | null = fdoc ? decodeSurface(fdoc.surface) : null;
  if (surface) {
    // Surface values are per soup vertex; only use them when the rebuilt parts match exactly.
    surface = parts.map((p, i) => (surface![i] && surface![i]!.cp.length === p.positions.length / 3 ? surface![i] : null));
    if (surface.some((s) => !s) && parts.length) notice ??= "Some parts changed since this run; their surface pressure is not shown.";
  }
  const ranges = computeRanges(field, surface, doc.result.freestream, doc.settings.density);
  return { doc, parts, field, surface, ranges, notice, animation, animationRanges: animation ? animationRanges(animation, doc.settings.density) : undefined };
}

export async function openRun(id: string) {
  app.set({ busy: "Opening run…", library: false });
  try {
    const run = await loadRun(id);
    app.set({ run, view: "results", compare: null, busy: null, viz: resultView(run.parts, run.field, run.surface) });
    if (run.notice) toast(run.notice);
  } catch (e) {
    app.set({ busy: null });
    toast(e instanceof Error ? e.message : String(e), "error");
  }
}

export async function deleteRun(id: string) {
  await remove("runs", id);
  await remove("fields", id);
  await removeAnimationFrames(id);
  const s = app.get();
  if (s.run?.doc.id === id) app.set({ run: null, view: "setup" });
  await collectFiles();
  refreshLists();
}

export async function startCompare(a: string, b: string) {
  app.set({ busy: "Opening runs…", library: false });
  try {
    const [ra, rb] = await Promise.all([loadRun(a), loadRun(b)]);
    const shared = mergeRanges(ra.ranges, rb.ranges);
    if (ra.animationRanges && rb.animationRanges) { const ar = mergeRanges(ra.animationRanges, rb.animationRanges); ra.animationRanges = rb.animationRanges = ar; }
    ra.ranges = rb.ranges = shared;
    const { low, high } = partsBounds(ra.parts.length ? ra.parts : rb.parts);
    app.set((s) => ({ compare: { a: ra, b: rb }, view: "compare", busy: null, viz: Number.isFinite(low[0]) ? vizForCar(s.viz, low, high) : s.viz }));
  } catch (e) {
    app.set({ busy: null });
    toast(e instanceof Error ? e.message : String(e), "error");
  }
}

// ---------------------------------------------------------------------------------------------
// Export
// ---------------------------------------------------------------------------------------------

export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

const safe = (s: string) => s.replace(/[^\w.-]+/g, "_").slice(0, 60) || "run";

export function exportJSON(doc: RunDoc) {
  const analysis = assessedResult(doc);
  const inputs = doc.tyreLoadAssessment?.inputs ?? doc.settings;
  const body = {
    app: "EasyCFD Web",
    conventions: "Equivalent aerodynamic axle loads about the road below the front axle; drag at height contributes to pitch. Lift +Z, pitch +Y nose-up; kgf=N/9.80665. Tyre load estimates sum static axle weight and aerodynamic downforce per tyre pair, for level-road constant-speed driving. Negative total demand indicates loss of contact; braking, cornering and suspension dynamics are not modelled.",
    exportedAt: new Date().toISOString(),
    run: { id: doc.id, design: doc.designName, createdAt: new Date(doc.createdAt).toISOString(), adapter: doc.adapter },
    settings: doc.settings,
    geometry: doc.geometry,
    importOptions: doc.importOptions,
    result: doc.result,
    tyreLoadAssessment: doc.tyreLoadAssessment,
    axleLoadAssessment: doc.axleLoadAssessment ? {...doc.axleLoadAssessment, originalMomentOrigin:doc.result.aero?.origin,
      balance:analysis.balance, history:analysis.history, tyreLoads:estimateTyreLoads(analysis.balance, inputs)} : undefined,
  };
  download(new Blob([JSON.stringify(body, null, 2)], { type: "application/json" }), `${safe(doc.designName)}-${doc.id}.json`);
}

export function exportCSV(doc: RunDoc) {
  const analysis = assessedResult(doc);
  const loads = estimateTyreLoads(analysis.balance, doc.tyreLoadAssessment?.inputs ?? doc.settings);
  const rows = [`iteration,step,cd,cl,cs,pitch_Nm,front_lift_N,rear_lift_N,front_static_N,rear_static_N,front_tyre_total_N,rear_tyre_total_N`, ...analysis.history.map((h) => {
    const front = loads && h.frontLift !== undefined ? loads.front.staticN-h.frontLift : "";
    const rear = loads && h.rearLift !== undefined ? loads.rear.staticN-h.rearLift : "";
    return `${h.time},${h.step},${h.cd},${h.cl},${h.cs},${h.pitch ?? ""},${h.frontLift ?? ""},${h.rearLift ?? ""},${loads?.front.staticN ?? ""},${loads?.rear.staticN ?? ""},${front},${rear}`;
  })];
  download(new Blob([rows.join("\n")], { type: "text/csv" }), `${safe(doc.designName)}-${doc.id}-history.csv`);
}

export async function exportPNG(blob: Promise<Blob>, name: string) {
  try {
    download(await blob, `${safe(name)}.png`);
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), "error");
  }
}
