import { parseSTL } from "./stl";

export const PORSCHE911_FILE = "Porsche 911 Turbo S (992)";
export const PORSCHE911_PAINT = "#bfcee0";

const meshes = [
  ["body", "Body", 110000],
  ["wheel_front_left", "Front left wheel", 2816],
  ["wheel_front_right", "Front right wheel", 2816],
  ["wheel_rear_left", "Rear left wheel", 2816],
  ["wheel_rear_right", "Rear right wheel", 2816],
] as const;

// Share the original triangle soups across the launch preview, designs and saved runs.
// buildParts transforms a copy. Failed downloads can be retried.
const cache = new Map<string, Promise<Float32Array>>();
function load(file: string, triangles: number) {
  const cached = cache.get(file);
  if (cached) return cached;
  const request = fetch(`porsche911/${file}.stl`).then(async response => {
    const bytes = await response.arrayBuffer();
    if (!response.ok || bytes.byteLength !== 84 + 50 * triangles || new DataView(bytes).getUint32(80, true) !== triangles)
      throw new Error("Missing or incomplete STL");
    return parseSTL(bytes);
  }).catch(() => {
    cache.delete(file);
    throw new Error(`Could not load 911 Turbo S ${file}.stl. Check your connection and try again.`);
  });
  cache.set(file, request);
  return request;
}

export function porsche911() {
  return Promise.all(meshes.map(async ([file, name, triangles]) => ({
    file: PORSCHE911_FILE, name, base: true, positions: await load(file, triangles),
    previewTrim: file === "body" ? "porsche911/trim.glb" : undefined,
  })));
}
