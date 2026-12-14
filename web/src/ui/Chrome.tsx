// Top bar, camera view buttons, toasts and the drag-and-drop overlay.

import { useEffect, useRef, useState } from "react";
import { Box, Check, ChevronDown, CircleHelp, FolderOpen, Monitor, Moon, Plus, Replace, Sun, Waves } from "lucide-react";
import { useStore } from "../store/store";
import { app, importFiles, newDesign, renameCurrent, setTheme, setViz, type ThemePref } from "../store/app";
import type { ViewName } from "../viz/helpers";
import { stages } from "./StageView";

export function Logo() {
  return (
    <svg className="logo" viewBox="0 0 32 32" aria-hidden>
      <path d="M1 22C12 22 12 7 22 7H32L28 12H22C15 12 14 26 4 26H0Z" fill="var(--accent-2)" />
      <path d="M9 29C19 27 17 15 24 15H31L27 20H24C20 20 20 29 9 29Z" fill="var(--accent)"/>
      <path d="M1 18C7 17 10 5 17 4H7L3 9H8Z" fill="var(--text)" />
    </svg>
  );
}

const THEMES: { value: ThemePref; icon: typeof Sun; label: string }[] = [
  { value: "system", icon: Monitor, label: "System theme" },
  { value: "dark", icon: Moon, label: "Dark theme" },
  { value: "light", icon: Sun, label: "Light theme" },
];

export function WorkspaceMenu({ mode, onChange }: { mode: "2d" | "3d"; onChange?: (mode: "2d" | "3d") => void }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const canStart = useStore(app, s => !s.busy && (!!s.design || !!s.run) && s.view !== "compare");
  const running = useStore(app, s => s.view === "live");
  useEffect(() => {
    if (!open) return;
    const close = (event: PointerEvent) => { if (!root.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("pointerdown", close); window.addEventListener("keydown", escape);
    return () => { window.removeEventListener("pointerdown", close); window.removeEventListener("keydown", escape); };
  }, [open]);
  return <div className="workspace-switch" ref={root}>
    <button className="brand workspace-trigger" aria-label="Choose workspace" aria-expanded={open} aria-haspopup="menu" disabled={running} title={running ? "Wait for the current 3D run to finish before switching workspaces." : "Choose workspace"} onClick={() => setOpen(o => !o)}>
      <Logo /><span className="brand-name">EasyCFD</span><span className="brand-tag">{mode === "2d" ? "2D profiles" : "3D wind tunnel"}</span><ChevronDown size={15} />
    </button>
    {open && <div className="workspace-options glass" role="menu" aria-label="Workspaces">
      {mode === "3d" && canStart && <button role="menuitem" onClick={() => { setOpen(false); newDesign(); }}>
        <Plus size={19}/><span><b>New simulation</b><small>Import a model or try a sample</small></span>
      </button>}
      {(["3d", "2d"] as const).map(m => <button key={m} role="menuitemradio" aria-checked={mode === m} onClick={() => { setOpen(false); onChange?.(m); }}>
        {m === "3d" ? <Box size={19} /> : <Waves size={19} />}<span><b>{m === "3d" ? "3D wind tunnel" : "2D profiles"}</b><small>{m === "3d" ? "Import and analyse a model" : "Draw a shape. Explore the flow."}</small></span>{mode === m && <Check size={15} />}
      </button>)}
    </div>}
  </div>;
}

export function TopBar({ onWorkspaceChange }: { onWorkspaceChange?: (mode: "2d" | "3d") => void }) {
  const design = useStore(app, (s) => s.design);
  const theme = useStore(app, (s) => s.theme);
  const view = useStore(app, (s) => s.view);
  const run = useStore(app, (s) => s.run);
  const [name, setName] = useState(design?.name ?? "");
  useEffect(() => setName(design?.name ?? ""), [design?.name]);
  const next = THEMES[(THEMES.findIndex((t) => t.value === theme) + 1) % THEMES.length];
  const Current = THEMES.find((t) => t.value === theme)!.icon;
  const title = view === "results" && run ? null : design;
  return (
    <header className="topbar">
      <WorkspaceMenu mode="3d" onChange={onWorkspaceChange} />
      {title && view === "setup" && (
        <input
          size={Math.max(9, name.length + 1)} className="design-name"
          value={name}
          aria-label="Design name"
          onChange={(e) => setName(e.target.value)}
          onBlur={() => { renameCurrent(name); setName(name.trim() || design?.name || ""); }}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
        />
      )}
      <div className="spacer" />
      {design && (view === "setup" || view === "results") &&
        <button className="btn ghost sm new-sim" aria-label="New simulation" title="New simulation" onClick={newDesign}>
          <Plus size={16}/> <span>New</span>
        </button>}
      <button className="btn ghost sm" aria-label="Designs & runs" onClick={() => app.set({ library: true })} data-testid="open-library">
        <FolderOpen size={16} /> <span className="hide-sm">Designs &amp; runs</span>
      </button>
      <button className="icon-btn" aria-label="Help" title="Help" onClick={() => app.set({ help: "guide" })}>
        <CircleHelp size={18} />
      </button>
      <button className="icon-btn" aria-label={`${THEMES.find((t) => t.value === theme)!.label}. Switch to ${next.label.toLowerCase()}`} title={`Theme: ${theme}`} onClick={() => setTheme(next.value)}>
        <Current size={18} />
      </button>
    </header>
  );
}

const VIEWS: { v: ViewName; label: string }[] = [
  { v: "front", label: "Front" },
  { v: "side", label: "Side" },
  { v: "top", label: "Top" },
  { v: "bottom", label: "Underbody" },
  { v: "iso", label: "3D" },
];

export function ViewBar({ ids = ["main"] }: { ids?: string[] }) {
  return (
    <div className="view-bar glass" role="toolbar" aria-label="Camera views">
      {VIEWS.map(({ v, label }) => (
        <button key={v} onClick={() => { if (app.get().viz.orbit) setViz({orbit:false}); ids.forEach((id) => stages[id]?.setView(v)); }} title={`${label} view`}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function Toasts() {
  const toasts = useStore(app, (s) => s.toasts);
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>
      ))}
    </div>
  );
}

/** Whole-page drop target. With a design open, the user chooses replace or add. */
export function DropOverlay() {
  const [active, setActive] = useState(false);
  const depth = useRef(0);
  const hasDesign = useStore(app, (s) => !!s.design && s.design.source.kind === "files");
  const busy = useStore(app, (s) => s.view === "live");
  useEffect(() => {
    const isFiles = (e: DragEvent) => !!e.dataTransfer && [...e.dataTransfer.types].includes("Files");
    const enter = (e: DragEvent) => {
      if (!isFiles(e) || busy) return;
      e.preventDefault();
      depth.current++;
      setActive(true);
    };
    const over = (e: DragEvent) => isFiles(e) && e.preventDefault();
    const leave = () => {
      depth.current = Math.max(0, depth.current - 1);
      if (!depth.current) setActive(false);
    };
    const drop = (e: DragEvent) => {
      e.preventDefault();
      depth.current = 0;
      setActive(false);
      // Drops on the explicit targets are handled there.
      if ((e.target as HTMLElement)?.closest?.("[data-drop]")) return;
      if (!busy && e.dataTransfer?.files.length) importFiles([...e.dataTransfer.files], false);
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [busy]);
  if (!active) return null;
  const target = (add: boolean) => ({
    "data-drop": add ? "add" : "replace",
    onDragOver: (e: React.DragEvent) => e.preventDefault(),
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      importFiles([...e.dataTransfer.files], add);
    },
  });
  return (
    <div className="drop-overlay">
      {hasDesign ? (
        <div className="drop-targets">
          <div className="drop-target" {...target(false)}><Replace size={28} /><b>Replace the car</b><span>Start a new design</span></div>
          <div className="drop-target" {...target(true)}><Plus size={28} /><b>Add parts</b><span>Same coordinates as the car</span></div>
        </div>
      ) : (
        <div className="drop-target single" {...target(false)}><Plus size={30} /><b>Drop to import</b><span>STL, OBJ, GLB or glTF</span></div>
      )}
    </div>
  );
}
