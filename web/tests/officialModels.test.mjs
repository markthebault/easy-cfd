import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
let server, models, format, geometry;

before(async () => {
  server = await createServer({
    optimizeDeps: { noDiscovery: true, include: [] },
    root,
    server: { middlewareMode: true, hmr: false, ws: false },
    logLevel: "error",
    appType: "custom",
  });
  models = await server.ssrLoadModule("/src/geometry/officialModels.ts");
  format = await server.ssrLoadModule("/src/ui/format.ts");
  geometry = await server.ssrLoadModule("/src/geometry/model.ts");
});

after(async () => server?.close());

test("official example models expose only committed ready-to-use models with valid labels", () => {
  const ids = models.OFFICIAL_MODELS.map(m => m.id);
  assert.deepEqual(ids, ["gt4rs", "porsche911", "mx5nc"]);
  assert.equal(models.DEFAULT_OFFICIAL_MODEL, "gt4rs");
  assert.equal(models.isOfficialModelId("gt4rs"), true);
  assert.equal(models.isOfficialModelId("porsche911"), true);
  assert.equal(models.isOfficialModelId("mx5nc"), true);
  assert.equal(models.isOfficialModelId("gt"), false);
  assert.equal(models.isOfficialModelId(undefined), false);

  assert.equal(format.sampleLabel({ kind: "sample", model: "gt4rs", wing: true }), "718 GT4 RS");
  assert.equal(format.sampleLabel({ kind: "sample", model: "porsche911", wing: false }), "911 Turbo S");
  assert.equal(format.sampleLabel({ kind: "sample", model: "mx5nc", wing: false }), "MX-5 NC");
  assert.equal(format.sampleLabel({ kind: "sample", model: "gt", wing: false }), "Aero GT");
  assert.equal(format.sampleLabel({ kind: "sample", wing: false }), "Built-in sample car");
});

test("official model static assets exist and pass EasyCFD closed-geometry checks", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const filePath = resolve(root, "public", String(url).replace(/^\/+/, ""));
    const buf = fs.readFileSync(filePath);
    return {
      ok: true,
      arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength),
    };
  };
  try {
    for (const item of models.OFFICIAL_MODELS) {
      assert.ok(fs.existsSync(resolve(root, "public", item.poster)), `Missing poster ${item.poster}`);
      const raw = await item.load(item.hasWing);
      assert.ok(raw.length >= 5, `${item.id} should have body + 4 wheels`);
      for (const r of raw) {
        if (r.previewTrim) {
          assert.ok(fs.existsSync(resolve(root, "public", r.previewTrim)), `Missing trim ${r.previewTrim}`);
        }
      }
      const parts = geometry.buildParts(raw, { ...geometry.DEFAULT_IMPORT, split: false });
      const report = geometry.checkGeometry(parts, true);
      assert.deepEqual(report.errors, [], `${item.id} geometry errors`);
      assert.deepEqual(report.warnings, [], `${item.id} geometry warnings`);
      assert.deepEqual(report.openParts, [], `${item.id} open parts`);
      assert.equal(parts.filter(p => p.role === "wheel").length, 4, `${item.id} wheel count`);
    }
  } finally {
    globalThis.fetch = originalFetch;
  }
});
