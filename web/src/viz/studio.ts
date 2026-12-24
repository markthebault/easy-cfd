import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { Part } from "../geometry/model";

const trims = new Map<string, Promise<THREE.Group>>();
export async function studioTrim({url, rotation: m, scale: s, offset: o, replaceMesh}: NonNullable<Part["previewTrim"]>) {
  let asset = trims.get(url);
  if (!asset) {
    asset = new GLTFLoader().loadAsync(url).then(model => model.scene).catch(error => {
      trims.delete(url);
      throw error;
    });
    trims.set(url, asset);
  }
  const trim = (await asset).clone();
  if (replaceMesh) {
    trim.traverse(node => {
      const mesh = node as THREE.Mesh;
      if (!mesh.isMesh) return;
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      let transparent = false;
      const cloned = mats.map(mat => {
        if ((mat as THREE.MeshStandardMaterial).transparent) transparent = true;
        if (mat.name === "carpaint") {
          const c = mat.clone() as THREE.MeshStandardMaterial;
          c.userData.origColor = c.color.clone();
          return c;
        }
        return mat;
      });
      mesh.material = Array.isArray(mesh.material) ? cloned : cloned[0];
      mesh.castShadow = !transparent;
    });
  }
  trim.matrixAutoUpdate = false;
  trim.matrix.set(
    m[0]*s, m[1]*s, m[2]*s, o[0],
    m[3]*s, m[4]*s, m[5]*s, o[1],
    m[6]*s, m[7]*s, m[8]*s, o[2],
    0, 0, 0, 1,
  );
  trim.matrixWorldNeedsUpdate = true;
  return trim;
}


// Finish details live entirely on the original surface. In pressure and shear
// views the data material replaces this shader, including glass and tyre markings.
const body = /* glsl */ `
  float x = local.x, y = abs(local.y), z = local.z;
  float belt = .765 + .065 * x + .036 * x*x;
  bool glass = z > belt && x > -.995 + .39*y*y && x < 1.475 - .44*y*y
             && (y > .573 || x < -.132 - .4*y*y || x > .613 + .25*y*y);
  if (glass) {
    diffuseColor.rgb = vec3(.001,.008,.015);
    roughnessFactor = .22;
    metalnessFactor = .82;
  }
  float arch = length(vec2(abs(x) - 1.4, z - .365));
  float inlet = z - .35 - .25*(x-.35);
  bool intake = x > .36 && x < .96 && y > .83 && abs(inlet) < (x-.36)*.32;
  bool sill = (z < .175 || (z < .205 && y > .86 && abs(x) < .99));
  bool vent = x < -2.12 && z < .34 + .07*y && z > .176 &&
              (y > .48 || y < .30 + .35*(.38-z));
  bool diffuser = x > 2.18 && (z < .32 || (z > .49 && z < .686));
  if (intake || sill || vent || diffuser || (arch < .414 && y > .617 && y < .905 && z < .637) || (z < .36 && y < .8)) {
    diffuseColor.rgb = vec3(.006,.011,.019);
    roughnessFactor = .44;
    metalnessFactor = .17;
    if (vent || diffuser) diffuseColor.rgb += .018 * step(.84,fract(64.*z));
  }
  float beam = abs(z - (.396 + .103*y + .34*max(0.,x+2.18)));
  if(x < -2.045 && y > .385 && beam < .056 && z < .62) {
    diffuseColor.rgb = vec3(.003,.009,.017);
    float led = 1. - smoothstep(.007,.013,abs(beam-.016));
    totalEmissiveRadiance += vec3(.54,1.,1.4)*(led*4. + .24*exp(-beam*53.));
  }
  if(x > 2.19 && abs(z-.663) < .016) totalEmissiveRadiance += vec3(3.,.024,.005);
  if(y > .89 && x > .336 && x < .51 && abs(z-.741)<.009) diffuseColor.rgb *= .08;
`;

const wheel = /* glsl */ `
  vec2 p = local.xz;
  float r = length(p);
  float a = atan(p.y,p.x);
  float ring = abs(r-.269);
  float rib = fract(a * 1.27324 + r*.28);
  float spoke = abs(abs(rib - .5) - .108 * smoothstep(.065,.24,r));
  float aa = clamp(fwidth(spoke)*.56, .006, .085);
  if (r < .275) {
    diffuseColor.rgb = vec3(.004,.006,.009);
    roughnessFactor = .48;
    if (r < .219) {
      diffuseColor.rgb = vec3(.055,.058,.068) * (.8+.2*sin(r*600.));
      if (r > .16 && fract(a * 9.55) < .14) diffuseColor.rgb *= .4;
    }
    float width = .04 + .007/max(.05,r);
    float alloy = 1.-smoothstep(width-aa,width+aa,spoke);
    float edge = smoothstep(.022-aa,.022+aa,spoke);
    if (ring < .012 || r < .06) { alloy = 1.; edge = 1.; }
    diffuseColor.rgb = mix(diffuseColor.rgb,vec3(.34,.38,.46)*(.21+.79*edge),alloy);
    roughnessFactor = mix(roughnessFactor,.28,alloy);
    metalnessFactor = .67*alloy;
    if (r < .034) diffuseColor.rgb = vec3(.03,.07,.095);
    if (abs(r-.026) < .003) totalEmissiveRadiance = vec3(.01,.53,.76);
  } else {
    diffuseColor.rgb *= .78 + .13 * cos(320.*r);
    if (abs(local.y) < .139 && fract(25.*local.y) < .18) diffuseColor.rgb *= .16;
    if (r < .303 && r > .293 && cos(a*2.)>.86 && fract(57.*a)>.32) diffuseColor.rgb += .24;
  }
`;

export function studioFinish(mat: THREE.MeshPhysicalMaterial, gt: boolean, center: THREE.Vector3, tyre: boolean, alloy = false) {
  const pattern = alloy ? `
    float r = length(local.xz);
    if (r < .254) {
      diffuseColor.rgb = vec3(abs(local.y) > .078 || r > .237 || r < .064 ? .54 : .05);
      metalnessFactor = .72;
      roughnessFactor = .25;
    }` : tyre ? wheel : gt ? body : "";
  mat.customProgramCacheKey = () => alloy ? "gt4rs-wheel" : tyre ? "gt-wheel" : gt ? "gt-paint" : "studio";
  mat.onBeforeCompile = shader => {
    shader.uniforms.uOrigin = {value: center};
    shader.vertexShader = "varying vec3 vLocal;\n" + shader.vertexShader.replace(
      "#include <begin_vertex>", "#include <begin_vertex>\n vLocal = position;");
    shader.fragmentShader = "uniform vec3 uOrigin; varying vec3 vLocal;\n" + shader.fragmentShader
      .replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
        vec3 local = vLocal - uOrigin;
        ${pattern}`)
      .replace("#include <opaque_fragment>", `
        vec3 reflected = inverseTransformDirection(reflect(-normalize(vViewPosition), normal), viewMatrix);
        float strip = abs(abs(reflected.y) + reflected.z*.24 - .833);
        float glint = smoothstep(.56,.95,reflected.z);
        vec3 source = vec3(.84,.9,1.) * (exp(-strip*47.)*.59 + glint*.12);
        source += vec3(.14,.20,.25) * exp(-abs(reflected.z-.18)*22.);
        outgoingLight += source * pow(1.-roughnessFactor, 3.);
        #include <opaque_fragment>`);
  };
  return mat;
}
