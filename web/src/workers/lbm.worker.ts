import { solveLbm } from "../engine/lbm";

self.onmessage = ({ data }) => {
  try {
    const value = solveLbm(data.parts, data.settings, (p) =>
      self.postMessage({ type: "progress", value: p }),
    );
    self.postMessage({ type: "done", value });
  } catch (error) {
    self.postMessage({
      type: "error",
      message: error instanceof Error ? error.message : String(error),
    });
  }
};
