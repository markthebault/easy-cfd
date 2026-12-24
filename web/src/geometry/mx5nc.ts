import { parseSTL } from "./stl";

export const MX5NC_FILE = "Mazda MX-5 NC";
export const MX5NC_PAINT = "#e2ad38";

const meshes = [
  ["body", "Body", 77582, "mx5nc/exterior.glb"],
  ["wheel_front_left", "Front left wheel", 4320, "mx5nc/wheel_front_left.glb"],
  ["wheel_front_right", "Front right wheel", 4320, "mx5nc/wheel_front_right.glb"],
  ["wheel_rear_left", "Rear left wheel", 4320, "mx5nc/wheel_rear_left.glb"],
  ["wheel_rear_right", "Rear right wheel", 4320, "mx5nc/wheel_rear_right.glb"],
] as const;

// Share the original triangle soups across the launch preview, designs and saved runs.
// buildParts transforms a copy. Failed downloads can be retried.
const cache = new Map<string, Promise<Float32Array>>();
function load(file: string, triangles: number) {
  const cached = cache.get(file);
  if (cached) return cached;
  const request = fetch(`mx5nc/${file}.stl`).then(async response => {
    const bytes = await response.arrayBuffer();
    if (!response.ok || bytes.byteLength !== 84 + 50 * triangles || new DataView(bytes).getUint32(80, true) !== triangles)
      throw new Error("Missing or incomplete STL");
    return parseSTL(bytes);
  }).catch(() => {
    cache.delete(file);
    throw new Error(`Could not load MX-5 NC ${file}.stl. Check your connection and try again.`);
  });
  cache.set(file, request);
  return request;
}

export function mx5nc() {
  return Promise.all(meshes.map(async ([file, name, triangles, previewTrim]) => ({
    file: MX5NC_FILE,
    name,
    base: true,
    positions: await load(file, triangles),
    previewTrim,
    replaceMesh: true,
  })));
}
