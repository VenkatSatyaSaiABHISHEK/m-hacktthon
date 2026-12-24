import { Activity } from "lucide-react";

export function Brand() {
  return (
    <span className="inline-flex items-center gap-2.5 whitespace-nowrap text-xl font-semibold tracking-[-.05em] text-[#0c2346]">
      <span className="grid size-9 place-items-center rounded-[11px] bg-linear-to-br from-sky-400 via-blue-600 to-blue-800 text-white shadow-sm">
        <Activity size={24} strokeWidth={2.4} />
      </span>
      <span>
        CareSync <span className="text-blue-600">MRI</span>
      </span>
    </span>
  );
}
