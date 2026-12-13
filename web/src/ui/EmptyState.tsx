// First screen: drop zone, sample car and recent work.

import { useRef, useState } from "react";
import { ArrowRight, BookOpen, Clock, FolderOpen, ShieldCheck, Upload, Wind } from "lucide-react";
import { useStore } from "../store/store";
import { app, importFiles, loadGT, loadGT4RS, loadSample, openDesign } from "../store/app";
import { openRun } from "../store/runs";
import { GTPreview } from "./GTPreview";
import { Toggle } from "./controls";
import { fmtDate, verticalLoad } from "./format";

export function EmptyState({ onProfiles }: { onProfiles: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [wing, setWing] = useState(false);
  const designs = useStore(app, (s) => s.designs);
  const runs = useStore(app, (s) => s.runs);
  return (
    <main className="empty">
      <div className="start">
        <section className="tunnel-intro">
          <GTPreview />
          <div className="intro-copy">
            <div className="intro-label"><Wind size={19} /> Browser simulation</div>
            <h1>Virtual <em>wind tunnel</em></h1>
            <p>Measure drag, lift and downforce on the Porsche 718 Cayman GT4 RS or your own car with OpenFOAM.</p>
            <div className="intro-actions">
              <button className="btn primary" data-testid="try-gt4rs" onClick={loadGT4RS}>Open GT4 RS <ArrowRight size={18}/></button>
              <button type="button" className="btn ghost" onClick={() => input.current?.click()}>
              <Upload size={18} /> Import model
            </button>
            </div>
            <span className="file-formats"><span>Drag and drop · </span>STL, OBJ, GLB, glTF</span>
            <input ref={input} type="file" hidden multiple accept=".stl,.obj,.glb,.gltf" onChange={(e) => {
              if (e.target.files?.length) importFiles([...e.target.files], false);
              e.target.value = "";
            }} />
          </div>
        </section>

        <div className="starter-heading">
          <h2>More ways to start</h2>
          <button className="link" onClick={() => app.set({ help: "guide" })}><BookOpen size={16}/> Getting started</button>
        </div>
        <div className="starters">
          <div className="starter">
            <SampleDiagram wing={wing} />
            <div className="starter-copy">
              <button onClick={() => loadSample(wing)} data-testid="try-sample">Classic sample car <ArrowRight size={18} /></button>
              <Toggle checked={wing} onChange={setWing} label="with rear wing" />
            </div>
          </div>
          <div className="starter">
            <ProfileDiagram />
            <div className="starter-copy">
              <button onClick={onProfiles}>Explore 2D profiles <ArrowRight size={18} /></button>
              <span>Draw a shape and see live airflow.</span>
            </div>
          </div>
          <div className="starter">
            <svg className="starter-art" viewBox="0 0 128 80" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
              <path d="M7 64H120M6 38H26M3 32H41M29 26H47" opacity=".45"/>
              <path d="M10 52Q10 42 39 38Q60 20 85 32L114 42L117 53H10Z" fill="var(--solid)"/>
              <path d="M40 38L93 39M69 30L61 39M10 48L24 45M51 50L74 47L81 42"/>
              {[34, 94].map(x => <circle key={x} cx={x} cy="52" r="10" fill="var(--solid)"/>)}
            </svg>
            <div className="starter-copy">
              <button onClick={loadGT} data-testid="try-gt">Aero GT <ArrowRight size={18}/></button>
              <span>Try a streamlined coupe.</span>
            </div>
          </div>
        </div>
        {(designs.length > 0 || runs.length > 0) && (
          <div className="recent">
            <div className="recent-title"><Clock size={14} /> Recent</div>
            <ul>
              {designs.slice(0, 3).map((d) => (
                <li key={d.id}><button onClick={() => openDesign(d.id)}><b>{d.name}</b><span>design · {fmtDate(d.updatedAt)}</span></button></li>
              ))}
              {runs.slice(0, 3).map((r) => {
                const v = verticalLoad(r.result);
                return (
                  <li key={r.id}>
                    <button onClick={() => openRun(r.id)}>
                      <b>{r.designName}</b>
                      <span>run · Cd {r.result.cd.toFixed(3)} · {v.label.toLowerCase()} {v.kg.toFixed(0)} kg · {fmtDate(r.createdAt)}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        <footer className="start-footer">
          <span><ShieldCheck size={16} /> Browser simulations stay on this device.</span>
          <button className="link" onClick={() => app.set({ library: true })}><FolderOpen size={16} /> Open saved work</button>
        </footer>
      </div>
    </main>
  );
}

function SampleDiagram({ wing }: { wing: boolean }) {
  return (
    <svg className="starter-art" viewBox="0 0 128 80" fill="none" stroke="currentColor" strokeLinejoin="round" aria-hidden>
      <path d="M4 63h117M11 68h74" opacity=".3"/>
      <g transform="translate(0 2)" strokeWidth="1.4">
        <path d="M13 44 24 38 45 36 57 25H81L99 36 113 40V53H13Z" fill="var(--solid)" />
        <path d="M13 44H113M45 36H99M57 25 64 36 81 25 87 36M24 38 34 44 45 36 53 44 64 36 75 44 87 36 99 44 105 38M53 44 62 53 75 44 83 53M13 53 22 44M99 44 113 53" opacity=".55"/>
        {wing && <path d="m96 25 18-3v3l-18 3zM105 27v10" fill="var(--solid)"/>}
        {[32, 94].map(x => <g key={x}><circle cx={x} cy="52" r="9" fill="var(--solid)"/><circle cx={x} cy="52" r="4.5"/></g>)}
      </g>
    </svg>
  );
}

function ProfileDiagram() {
  return (
    <svg className="starter-art" viewBox="0 0 128 80" fill="none" stroke="currentColor" aria-hidden>
      {[0, 1, 2, 3].map(i => <path key={i} d={`M0 ${15+i*9}C37 ${15+i*9} 24 ${9+i*6} 51 ${9+i*6}S93 ${15+i*9} 128 ${15+i*9}`} opacity={.35+i*.15}/>)}
      <path d="M23 45C29 27 61 34 103 48Q76 45 42 49C31 51 21 51 23 45Z" fill="var(--solid)" strokeWidth="1.7" />
      {[0, 1, 2].map(i => <path key={i} d={`M0 ${51+i*8}C30 ${51+i*8} 18 ${58+i*6} 44 ${58+i*6}S83 ${51+i*8} 128 ${51+i*8}`} opacity={.75-i*.2}/>)}
    </svg>
  );
}
