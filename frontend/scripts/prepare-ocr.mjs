import { copyFileSync, mkdirSync } from "node:fs";
mkdirSync("public/ocr", { recursive: true });
for (const [source, name] of [
  ["tesseract.js/dist/worker.min.js", "worker.min.js"],
  ["tesseract.js-core/tesseract-core-lstm.wasm.js", "core.js"],
  ["@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz", "eng.traineddata.gz"],
])
  copyFileSync("node_modules/" + source, "public/ocr/" + name);
