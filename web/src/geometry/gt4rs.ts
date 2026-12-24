import { parseSTL } from "./stl";

export const GT4RS_FILE = "Porsche 718 Cayman GT4 RS";
export const GT4RS_PAINT = "#ff541a";

const meshes = [
  ["body", "Body", 100000],
  ["wheel_front_left", "Front left wheel", 2304],
  ["wheel_front_right", "Front right wheel", 2304],
  ["wheel_rear_left", "Rear left wheel", 2304],
  ["wheel_rear_right", "Rear right wheel", 2304],
  ["rear_wing", "Rear wing", 9000],
] as const;

// Share the original triangle soups across the launch preview, designs and saved runs.
// buildParts transforms a copy. Failed downloads can be retried.
const cache = new Map<string, Promise<Float32Array>>();
function load(file: string, triangles: number) {
  const cached = cache.get(file);
  if (cached) return cached;
  const request = fetch(`gt4rs/${file}.stl`).then(async response => {
    const bytes = await response.arrayBuffer();
    if (!response.ok || bytes.byteLength !== 84 + 50 * triangles || new DataView(bytes).getUint32(80, true) !== triangles)
      throw new Error("Missing or incomplete STL");
    return parseSTL(bytes);
  }).catch(() => {
    cache.delete(file);
    throw new Error(`Could not load GT4 RS ${file}.stl. Check your connection and try again.`);
  });
  cache.set(file, request);
  return request;
}

export function gt4rs(wing: boolean) {
  return Promise.all(meshes.filter(([file]) => wing || file !== "rear_wing").map(async ([file, name, triangles]) => ({
    file: GT4RS_FILE, name, base: true, positions: await load(file, triangles),
    previewTrim: file === "body" ? "gt4rs/trim.glb" : file === "rear_wing" ? "gt4rs/wing_trim.glb" : undefined,
  })));
}
