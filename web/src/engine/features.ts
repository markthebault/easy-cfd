import type { Settings } from "../solver/types";
import { backendAvailable, NATIVE_OPENFOAM_ENABLED } from "./connection";
import { isWasmQuality, WASM_PRESETS } from "./wasmPresets";

/** Build-time opt-in for automatic discovery of a native, same-origin backend. */
export const OPENFOAM_ENABLED = NATIVE_OPENFOAM_ENABLED;
export const OPENFOAM_COMING_SOON = "Connect a remote OpenFOAM server below to enable this engine.";

/** Keep browser settings bounded; use a connected backend for advanced runs. */
export function availableSettings(settings: Settings): Settings {
  if (settings.engine === "openfoam" && backendAvailable()) return settings;
  const fallback=settings.engine === "openfoam";
  const quality=!fallback && isWasmQuality(settings.quality) ? settings.quality : "fast";
  const preset=WASM_PRESETS[quality];
  return { ...settings, engine: settings.engine === "lbm" ? "lbm" : "wasm", profile: quality === "fast" ? "basic" : "regular", quality,
    max_seconds: Math.min(settings.max_seconds ?? preset.seconds,preset.seconds),
    flow_animation: false, flow_detail: "standard" };
}

export function engineLabel(result: {engine?:string;openfoam?:{runtime?:string}}):string {
  if (result.engine === "lbm") return "LBM · Browser";
  return result.openfoam?.runtime === "wasm" ? "OpenFOAM · Browser" : "OpenFOAM";
}
