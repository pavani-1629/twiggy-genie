import { AlertTriangle, Clock, MapPin, ShieldCheck, Store } from "lucide-react";
import { formatINR } from "../lib/format";
import type { OrderPreview } from "../types/api";

interface OrderPreviewCardProps {
  preview: OrderPreview;
  disabled?: boolean;
  onConfirm: (preview: OrderPreview) => void;
  onCancel: () => void;
}

export function OrderPreviewCard({ preview, disabled, onConfirm, onCancel }: OrderPreviewCardProps) {
  const highValue = preview.requires_high_value_confirm;

  return (
    <div className="tg-fade-up tg-shadow-float overflow-hidden rounded-3xl border border-[#E7E1F6] bg-white">
      <div className="tg-hero-glow flex flex-wrap items-center justify-between gap-2 px-5 py-3.5 text-white">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[#A78BFA]" />
          <span className="font-display text-sm font-bold tracking-tight">Order Preview · Ready to Confirm</span>
        </div>
        <span className="rounded-full bg-[#FFF0E8] px-2.5 py-0.5 text-[11px] font-bold text-[#B94D27]">
          Valid ~{Math.max(1, Math.round(preview.expires_in_seconds / 60))} min
        </span>
      </div>

      <div className="space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-1.5 font-bold text-[#29243D]">
            <Store className="h-3.5 w-3.5 text-[#7055C7]" />
            <span>{preview.restaurant.name}</span>
            <span className="font-medium text-[#6F668E]">· {preview.restaurant.city}</span>
          </div>
          {preview.eta_minutes !== null && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#FFD3BE] bg-[#FFF0E8] px-2.5 py-0.5 text-[11px] font-bold text-[#B94D27]">
              <Clock className="h-3 w-3" />
              {preview.eta_minutes} min ETA
            </span>
          )}
        </div>

        <div className="divide-y divide-[#EDE8FA] rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF]">
          {preview.items.map((item) => (
            <div key={item.dish_id} className="flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs">
              <div className="min-w-0">
                <span className="font-extrabold text-[#7055C7]">{item.quantity}×</span>{" "}
                <span className="font-semibold text-[#29243D]">{item.name}</span>
                <span className="ml-1.5 font-mono text-[10px] text-[#8E84AD]">{item.dish_id}</span>
              </div>
              <span className="shrink-0 font-bold text-[#29243D]">{formatINR(item.line_total)}</span>
            </div>
          ))}
        </div>

        <div className="flex items-start gap-2 text-xs text-[#585075]">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#FF875E]" />
          <span>{preview.delivery_address}</span>
        </div>

        <div className="flex items-center justify-between border-t border-[#E7E1F6] pt-3.5">
          <div>
            <div className="text-sm font-bold text-[#29243D]">Total to pay</div>
            <div className="text-[11px] text-[#6F668E]">
              Subtotal {formatINR(preview.subtotal)} · Delivery {formatINR(preview.delivery_fee)} · Taxes{" "}
              {formatINR(preview.taxes)}
            </div>
          </div>
          <div className="font-display text-2xl font-extrabold tracking-tight text-[#29243D]">
            {formatINR(preview.total_amount)}
          </div>
        </div>

        {preview.budget_status.within_budget === false && (
          <div className="flex items-start gap-2 rounded-2xl border border-[#F4DFB0] bg-[#FFF5E2] px-3.5 py-2.5 text-xs text-[#8E5D14]">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Exceeds your default budget of <strong>{formatINR(preview.budget_status.budget_limit ?? 0)}</strong>{" "}
              by <strong>{formatINR(preview.budget_status.over_by)}</strong>.
            </span>
          </div>
        )}

        {highValue && (
          <div className="flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-2.5 text-xs text-[#B42341]">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <div className="font-bold">Extra confirmation required for orders above ₹2,000</div>
              <p className="mt-0.5 opacity-90">
                Because this total exceeds {formatINR(preview.high_value_threshold)}, you will be asked to
                confirm once more before the order is placed.
              </p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <button
            type="button"
            disabled={disabled}
            onClick={() => onConfirm(preview)}
            className="tg-gradient-btn inline-flex flex-1 items-center justify-center rounded-2xl px-4 py-3 text-xs font-bold text-white shadow-[0_10px_22px_-10px_rgba(112,85,199,0.55)] transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {highValue
              ? `Review & Confirm ${formatINR(preview.total_amount)}`
              : `Confirm & Place Order · ${formatINR(preview.total_amount)}`}
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={onCancel}
            className="rounded-2xl border border-[#E7E1F6] bg-white px-4 py-3 text-xs font-bold text-[#29243D] transition hover:bg-[#F7F4FF] disabled:cursor-not-allowed disabled:opacity-50"
          >
            Not yet
          </button>
        </div>

        <p className="text-[11px] text-[#8E84AD]">
          Protected by expiring single-use token{" "}
          <code className="font-mono font-semibold text-[#7055C7]">{preview.confirmation_id.slice(0, 12)}…</code>
        </p>
      </div>
    </div>
  );
}
