import * as THREE from "three";

export type WindMode = "ribbons" | "particles" | "clean";

const STATIONS = 128, NX = 80, N = 32;

/** Five illustrative paths from coarse body envelopes. No flow solver or force estimates. */
export function previewSmokePaths(parts: Float32Array[], yaw = 0): Float32Array[] {
  return envelopeFor(parts)(yaw);
}

// Cache the triangle footprints while the user scrubs through yaw.
function envelopeFor(parts: Float32Array[]) {
  const box = new THREE.Box3();
  const vertex = new THREE.Vector3();
  for (const p of parts) for (let i = 0; i < p.length; i += 3) box.expandByPoint(vertex.set(p[i], p[i + 1], p[i + 2]));
  if (box.isEmpty()) return () => [];
  const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3());
  const L = Math.max(size.x, 0.1), W = Math.max(size.y, 0.1), H = Math.max(size.z, 0.1);
  const top = new Float32Array(NX * N).fill(-Infinity);
  const left = new Float32Array(NX * N).fill(-Infinity), right = new Float32Array(NX * N).fill(Infinity);
  const bin = (v: number, low: number, span: number, n: number) => Math.max(0, Math.min(n - 1, Math.floor((v - low) / span * n)));
  // Conservative triangle footprints capture even large flat panels without expensive ray casts.
  for (const p of parts) for (let i = 0; i + 8 < p.length; i += 9) {
    const xs = [p[i], p[i + 3], p[i + 6]], ys = [p[i + 1], p[i + 4], p[i + 7]], zs = [p[i + 2], p[i + 5], p[i + 8]];
    const x0 = bin(Math.min(...xs), box.min.x, L, NX), x1 = bin(Math.max(...xs), box.min.x, L, NX);
    const y0 = bin(Math.min(...ys), box.min.y, W, N), y1 = bin(Math.max(...ys), box.min.y, W, N);
    const z0 = bin(Math.min(...zs), box.min.z, H, N), z1 = bin(Math.max(...zs), box.min.z, H, N);
    const z = Math.max(...zs), yl = Math.max(...ys), yr = Math.min(...ys);
    for (let x = x0; x <= x1; x++) {
      for (let y = y0; y <= y1; y++) top[x * N + y] = Math.max(top[x * N + y], z);
      for (let zz = z0; zz <= z1; zz++) { left[x * N + zz] = Math.max(left[x * N + zz], yl); right[x * N + zz] = Math.min(right[x * N + zz], yr); }
    }
  }
  const start = box.min.x - L * 0.7, end = box.max.x + L * 0.9, gap = L * 0.025;
  return (yaw: number) => Array.from({ length: 5 }, (_, lane) => {
    const path = new Float32Array(STATIONS * 3);
    const side = lane >= 3, sign = lane === 3 ? -1 : 1;
    for (let i = 0; i < STATIONS; i++) {
      const x = start + (end - start) * i / (STATIONS - 1), crosswind = (x - c.x) * Math.tan(yaw);
      let y = c.y + (side ? sign * W * 0.28 : (lane - 1) * W * 0.22) + crosswind;
      let z = box.min.z + H * (side ? 0.43 : 0.42);
      if (x >= box.min.x && x <= box.max.x) {
        const xb = bin(x, box.min.x, L, NX);
        if (!side && y >= box.min.y && y <= box.max.y) {
          const yb = bin(y, box.min.y, W, N);
          for (let yy = Math.max(0, yb - 1); yy <= Math.min(N - 1, yb + 1); yy++) z = Math.max(z, top[xb * N + yy] + gap);
        } else if (side) {
          const zb = bin(z, box.min.z, H, N);
          for (let zz = Math.max(0, zb - 1); zz <= Math.min(N - 1, zb + 1); zz++) {
            y = sign > 0 ? Math.max(y, left[xb * N + zz] + gap) : Math.min(y, right[xb * N + zz] - gap);
          }
        }
      }
      path.set([x, y, z], i * 3);
    }
    // Begin bending upstream of the nose and relax into a short wake, avoiding abrupt steps.
    const coordinate = side ? 1 : 2, direction = side ? sign : 1;
    const raw = path.slice();
    for (let i = 0; i < STATIONS; i++) {
      let envelope = direction * raw[i * 3 + coordinate];
      for (let j = 0; j < STATIONS; j++) envelope = Math.max(envelope, direction * raw[j * 3 + coordinate] - Math.abs(raw[i * 3] - raw[j * 3]) * 0.68);
      path[i * 3 + coordinate] = direction * envelope;
    }
    // A smooth outer envelope avoids kinks in the illuminated filaments.
    const soft = path.slice();
    for (let i = 4; i < STATIONS - 4; i++) {
      let sum = 0;
      for (let k = -4; k <= 4; k++) sum += path[(i+k)*3 + coordinate] * (5-Math.abs(k));
      soft[i*3+coordinate] = sum / 25;
    }
    return soft;
  });
}

/** Overlapping soft sprites make continuous smoke ribbons; moving wisps reveal their direction. */
export class ShapeSmokePreview {
  readonly group = new THREE.Group();
  readonly material = new THREE.ShaderMaterial({
    uniforms: {
      uParticles: { value: 0 }, uDistance: { value: 0 }, uYaw: { value: 0 }, uLength: { value: 1 }, uSize: { value: 0.1 }, uViewportHeight: { value: 800 },
      uPaths: { value: null as THREE.DataTexture | null }, uColor: { value: new THREE.Color(0xd4e7ef) }, uOpacity: { value: 0.22 },
    },
    vertexShader: /* glsl */ `
      attribute float aPhase, aLane, aSeed;
      uniform sampler2D uPaths;
      uniform float uDistance, uLength, uSize, uViewportHeight, uParticles;
      varying float vAlpha, vSeed;
      void main() {
        float t = fract(aPhase + uDistance / uLength);
        vec3 p = texture2D(uPaths, vec2(t, (aLane + 0.5) / 5.0)).xyz;
        float wake = smoothstep(.62, .94, t);
        float angle = aSeed * 6.283 + wake * 7. + t * 9. - uDistance * 1.7;
        float spread = .45 + uParticles * 1.1 + 1.75 * wake;
        vec2 drift = vec2(cos(angle), sin(angle)) * spread * fract(aSeed*13.47);
        if (aLane < 3.) drift.y += .68 + uParticles * 1.32;
        else drift.x += (aLane == 3. ? -1. : 1.) * spread;
        p.yz += uSize * drift;
        vec4 view = modelViewMatrix * vec4(p,1.);
        gl_Position = projectionMatrix * view;
        float pixels = uSize * projectionMatrix[1][1] * uViewportHeight / max(.1,-view.z);
        gl_PointSize = clamp(pixels * (.032 + aSeed * aSeed * .12), 1.4, 10.);
        vAlpha = smoothstep(.01,.14,t) * (1.-smoothstep(.76,.99,t)) * (.35+.65*aSeed);
        vSeed = aSeed;
      }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uColor;
      uniform float uOpacity;
      varying float vAlpha, vSeed;
      void main() {
        vec2 p = gl_PointCoord * 2. - 1.;
        float r = dot(p,p);
        float alpha = exp(-r*5.) + .16 * (1.-smoothstep(.1,1.,r));
        vec3 col = mix(uColor,vec3(1.),step(.45,uColor.g)*vSeed);
        gl_FragColor = vec4(col,alpha*vAlpha*uOpacity);
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false,
  });
  // One batched mesh for all filaments. Screen-space widths keep them readable
  // on a phone without increasing the number of segments when zooming.
  private ribbons = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.ShaderMaterial({
    uniforms: this.material.uniforms,
    vertexShader: /* glsl */ `
      attribute vec3 tangentPoint;
      attribute vec4 strand;
      varying vec4 vLine;
      uniform float uViewportHeight, uParticles;
      void main() {
        vec4 a = modelViewMatrix * vec4(position,1.);
        vec4 b = modelViewMatrix * vec4(tangentPoint,1.);
        vec2 d = normalize(b.xy*a.z - a.xy*b.z + vec2(.0000001));
        a.xy += vec2(-d.y,d.x) * strand.x * (-a.z) * mix(13.,6.,uParticles) / (projectionMatrix[1][1]*uViewportHeight);
        gl_Position = projectionMatrix * a;
        vLine = strand;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uDistance, uLength, uParticles;
      uniform vec3 uColor;
      varying vec4 vLine;
      void main(){
        float t = vLine.y, seed = vLine.z, index = vLine.w;
        float a = abs(vLine.x);
        float phase = fract((t-uDistance/uLength) * mix(3.,16.,uParticles) + seed*3.);
        float pulse = exp(-phase*mix(14.,8.,uParticles)) * smoothstep(0.,.025,phase);
        float fade = smoothstep(.01,.13,t) * (1.-smoothstep(.75,.99,t));
        float core = exp(-a*a*mix(86.,20.,uParticles));
        float glow = exp(-a*a*5.) * .16;
        float night = step(.45,uColor.g);
        float intensity = mix(.12,.67,pow(1.-index,2.));
        vec3 base = mix(uColor,vec3(.11,.29,.94),night*smoothstep(.15,.95,index));
        base = mix(base,vec3(.88,1.,1.),night*(pulse+.32*(1.-index)));
        float steady = (1.-uParticles) * intensity;
        float opacity = (core+glow) * fade * (steady+pulse*1.35);
        gl_FragColor = vec4(base,opacity);
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true,
  }));

  private trace(paths: Float32Array[], length: number) {
    const xyz: number[] = [], tangent: number[] = [], strand: number[] = [], index: number[] = [];
    paths.forEach((path, lane) => {
      const side = lane >= 3;
      for (let j = 0; j < 10; j++) {
        const seed = ((lane*10+j)*.618034)%1, start = xyz.length / 3;
        const curve: number[] = [];
        for (let i = 0; i < STATIONS; i++) {
          const t = i/(STATIONS-1);
          const wake = THREE.MathUtils.smoothstep(t, .62, .94);
          const angle = t*25 + j*.19 + lane;
          const ripple = Math.sin(angle)*wake*.016;
          const offset = (j / 9) ** 1.5;
          const dy = side ? (lane===3?-1:1)*offset*.032 : (j-4.5)*.0019;
          const dz = side ? (j-4.5)*.0032 : offset*.049;
          curve.push(path[3*i], path[3*i+1]+length*(dy+Math.cos(angle)*wake*.015),
            path[3*i+2]+length*(dz+ripple+(side ? 0 : .0013*Math.sin(t*18+j*.28))));
        }
        for (let i = 0; i < STATIONS; i++) {
          const k = 3*i, next = i===STATIONS-1?k-3:k+3;
          for (const sign of [-1,1]) {
            xyz.push(curve[k],curve[k+1],curve[k+2]);
            tangent.push(curve[next],curve[next+1],curve[next+2]);
            strand.push(i===STATIONS-1?-sign:sign,i/(STATIONS-1),seed,j/9);
          }
          const a = start+2*i;
          if(i) index.push(a-2,a-1,a,a,a-1,a+1);
        }
      }
    });
    this.ribbons.geometry.dispose();
    const g = this.ribbons.geometry = new THREE.BufferGeometry();
    g.setAttribute("position",new THREE.Float32BufferAttribute(xyz,3));
    g.setAttribute("tangentPoint",new THREE.Float32BufferAttribute(tangent,3));
    g.setAttribute("strand",new THREE.Float32BufferAttribute(strand,4));
    g.setIndex(index);
  }
  private parts: Float32Array[] = [];
  private pathsAtYaw = envelopeFor([]);
  private texture: THREE.DataTexture | null = null;
  constructor() {
    const perStream = 780, count = 5 * perStream, geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(count * 3), 3));
    const phase = new Float32Array(count), lane = new Float32Array(count), seed = new Float32Array(count);
    for (let i = 0; i < count; i++) { phase[i] = (i % perStream) / perStream; lane[i] = Math.floor(i / perStream); seed[i] = (i * 0.61803398875) % 1; }
    geometry.setAttribute("aPhase", new THREE.BufferAttribute(phase, 1));
    geometry.setAttribute("aLane", new THREE.BufferAttribute(lane, 1));
    geometry.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
    const points = new THREE.Points(geometry, this.material);
    points.frustumCulled = false;
    points.renderOrder = 3;
    this.ribbons.renderOrder = 4;
    this.group.add(points, this.ribbons);
  }
  setGeometry(parts: Float32Array[]) {
    if (parts.length === this.parts.length && parts.every((p, i) => p === this.parts[i])) return;
    this.parts = parts;
    this.pathsAtYaw = envelopeFor(parts);
    this.rebuild();
  }
  setYaw(yaw: number) {
    if (this.material.uniforms.uYaw.value === yaw) return;
    this.material.uniforms.uYaw.value = yaw;
    this.rebuild();
  }
  private rebuild() {
    const paths = this.pathsAtYaw(this.material.uniforms.uYaw.value);
    this.texture?.dispose();
    this.texture = null;
    if (!paths.length) return;
    const data = new Float32Array(STATIONS * 5 * 4);
    paths.forEach((p, lane) => { for (let i = 0; i < STATIONS; i++) data.set([p[i * 3], p[i * 3 + 1], p[i * 3 + 2], 1], (lane * STATIONS + i) * 4); });
    this.texture = new THREE.DataTexture(data, STATIONS, 5, THREE.RGBAFormat, THREE.FloatType);
    this.texture.minFilter = this.texture.magFilter = THREE.LinearFilter;
    this.texture.needsUpdate = true;
    this.material.uniforms.uPaths.value = this.texture;
    const L = paths[0][(STATIONS - 1) * 3] - paths[0][0];
    this.trace(paths, L);
    this.material.uniforms.uLength.value = L;
    this.material.uniforms.uSize.value = L * 0.012;
  }
  dispose() {
    this.texture?.dispose();
    for (const p of this.group.children as THREE.Points[]) p.geometry.dispose();
    this.material.dispose();
    this.ribbons.material.dispose();
  }
}
