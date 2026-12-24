"use client";

import { useEffect, useState } from "react";
import { ScanText } from "lucide-react";

export function ScanLabels({ file }: { file: File }) {
  const [result, setResult] = useState<string | null>(null);
  useEffect(() => {
    let closed = false;
    let worker: import("tesseract.js").Worker | undefined;
    async function read() {
      try {
        const { createWorker, PSM } = await import("tesseract.js");
        if (closed) return;
        worker = await createWorker("eng", 1, {
          workerPath: "/ocr/worker.min.js",
          corePath: "/ocr/core.js",
          langPath: "/ocr",
          workerBlobURL: false,
        });
        if (closed) return;
        await worker.setParameters({ tessedit_pageseg_mode: PSM.SPARSE_TEXT });
        const { data } = await worker.recognize(file);
        if (!closed) setResult(data.text.trim());
      } catch {
        if (!closed) setResult("Text recognition unavailable. Verify the scan manually.");
      } finally {
        await worker?.terminate();
        worker = undefined;
      }
    }
    void read();
    return () => {
      closed = true;
      void worker?.terminate();
      worker = undefined;
    };
  }, [file]);
  return (
    <div className="mt-3 rounded-xl bg-blue-50 p-3 text-xs text-slate-700">
      <h4 className="flex items-center gap-2 font-semibold">
        <ScanText size={16} />
        Scan labels · Local OCR
      </h4>
      <p className="mt-2">Check the name and ID against registration. Text recognition can miss or misread labels.</p>
      <p role="status" className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap wrap-anywhere font-mono">
        {result === null ? "Reading image…" : result || "No readable text found."}
      </p>
    </div>
  );
}
