import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Clock, SlidersHorizontal, XCircle } from "lucide-react";
import type { ToolCallTrace } from "../types/api";

export function ToolCallCard({ trace }: { trace: ToolCallTrace }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className={`overflow-hidden rounded-2xl border text-xs transition-all ${
        trace.ok
          ? "border-[#E7E1F6] bg-[#FAF8FF] text-[#29243D]"
          : "border-[#F8C6D0] bg-[#FEF0F2] text-[#B42341]"
      }`}
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between gap-2 px-3.5 py-2.5 text-left transition hover:bg-white/70"
        aria-expanded={expanded}
      >
        <div className="flex min-w-0 items-center gap-2">
          {trace.ok ? (
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-lg bg-[#EFEAFF] text-[#7055C7]">
              <CheckCircle2 className="h-3.5 w-3.5" />
            </span>
          ) : (
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-lg bg-white text-[#B42341]">
              <XCircle className="h-3.5 w-3.5" />
            </span>
          )}
          <SlidersHorizontal className="h-3 w-3 shrink-0 text-[#8E84AD]" />
          <code className="truncate font-mono text-[11px] font-bold text-[#29243D]">{trace.tool}</code>
          <span
            className={`hidden rounded-full px-2 py-0.5 text-[10px] font-bold sm:inline ${
              trace.ok ? "bg-[#EFEAFF] text-[#7055C7]" : "bg-white/90 text-[#B42341]"
            }`}
          >
            {trace.ok ? "Done" : trace.error_code ?? "Blocked"}
          </span>
        </div>

        <div className="flex shrink-0 items-center gap-2 text-[11px] font-medium text-[#6F668E]">
          {trace.duration_ms > 0 && (
            <span className="inline-flex items-center gap-0.5">
              <Clock className="h-3 w-3 text-[#FF875E]" />
              {trace.duration_ms}ms
            </span>
          )}
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </div>
      </button>

      <div
        className={`border-t px-3.5 py-2 text-[11px] leading-relaxed ${
          trace.ok ? "border-[#E7E1F6]/80 text-[#585075]" : "border-[#F8C6D0]/80 text-[#B42341]"
        }`}
      >
        {trace.summary}
      </div>

      {expanded && (
        <div className="border-t border-[#E7E1F6]/80 bg-white px-3.5 py-3">
          <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-[#8E84AD]">
            Request parameters
          </div>
          <pre className="overflow-x-auto rounded-xl bg-[#29243D] p-3 font-mono text-[11px] text-[#F7F4FF]">
            {JSON.stringify(trace.arguments, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
