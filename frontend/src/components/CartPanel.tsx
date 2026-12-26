import { AlertTriangle, Clock, Minus, Plus, ShoppingBag, Store, Trash2 } from "lucide-react";
import { getCuisineImage } from "../lib/cuisines";
import { formatINR } from "../lib/format";
import type { CartResponse } from "../types/api";

interface CartPanelProps {
  cart: CartResponse | null;
  loading: boolean;
  busyDishId: string | null;
  onUpdateQty: (dishId: string, quantity: number) => void;
  onRemoveItem: (dishId: string) => void;
  onClearCart: () => void;
  onPreviewInChat: () => void;
  chatBusy?: boolean;
  ctaLabel?: string;
}

export function CartPanel({
  cart,
  loading,
  busyDishId,
  onUpdateQty,
  onRemoveItem,
  onClearCart,
  onPreviewInChat,
  chatBusy,
  ctaLabel = "Review & preview order",
}: CartPanelProps) {
  const hasItems = Boolean(cart && cart.items.length > 0);

  return (
    <aside className="tg-shadow-card flex h-full flex-col overflow-hidden rounded-[24px] border border-[#E7E1F6] bg-white">
      <div className="flex items-center justify-between border-b border-[#E7E1F6] px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#FFF0E8] text-[#FF875E]">
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-display text-sm font-bold text-[#29243D]">Your Basket</h2>
            <p className="text-[11px] font-medium text-[#6F668E]">
              {hasItems
                ? `${cart!.item_count} dish${cart!.item_count === 1 ? "" : "es"} ready`
                : "Nothing added yet"}
            </p>
          </div>
        </div>

        {hasItems && (
          <button
            type="button"
            onClick={onClearCart}
            disabled={loading || busyDishId !== null}
            className="rounded-xl px-2.5 py-1 text-[11px] font-bold text-[#B42341] transition hover:bg-[#FEF0F2] disabled:opacity-50"
          >
            Clear
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {loading && !cart ? (
          <div className="space-y-3">
            <div className="h-16 animate-pulse rounded-2xl bg-[#F7F4FF]" />
            <div className="h-20 animate-pulse rounded-2xl bg-[#F7F4FF]" />
          </div>
        ) : !hasItems ? (
          <div className="flex h-full min-h-[220px] flex-col items-center justify-center text-center">
            <div className="tg-gradient-soft mb-3.5 flex h-14 w-14 items-center justify-center rounded-2xl text-[#7055C7]">
              <ShoppingBag className="h-6 w-6" />
            </div>
            <p className="font-display text-sm font-bold text-[#29243D]">Your basket is empty</p>
            <p className="mt-1 max-w-[210px] text-xs leading-relaxed text-[#6F668E]">
              Chat for recommendations or browse Explore to add dishes tailored to your palate.
            </p>
          </div>
        ) : (
          <div className="space-y-3.5">
            {cart!.restaurant && (
              <div className="flex items-center gap-3 rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] p-2.5">
                <img
                  src={getCuisineImage(cart!.restaurant.cuisine)}
                  alt={cart!.restaurant.cuisine}
                  className="h-12 w-12 shrink-0 rounded-xl object-cover"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-1 text-xs font-bold text-[#29243D]">
                      <Store className="h-3 w-3 shrink-0 text-[#7055C7]" />
                      <span className="truncate">{cart!.restaurant.name}</span>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[9.5px] font-bold ${
                        cart!.restaurant.is_open
                          ? "bg-[#EAF7F2] text-[#1A6B52]"
                          : "bg-[#FEF0F2] text-[#B42341]"
                      }`}
                    >
                      {cart!.restaurant.is_open ? "Open" : "Closed"}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-[#6F668E]">
                    <span className="truncate">{cart!.restaurant.cuisine}</span>
                    {cart!.eta_minutes !== null && (
                      <>
                        <span>·</span>
                        <span className="inline-flex shrink-0 items-center gap-0.5 font-semibold text-[#B94D27]">
                          <Clock className="h-3 w-3 text-[#FF875E]" />
                          {cart!.eta_minutes}m
                        </span>
                      </>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {cart!.items.map((item) => {
                const isBusy = busyDishId === item.dish_id;
                const vegColor =
                  item.veg_type === "veg"
                    ? "bg-[#1A8A65]"
                    : item.veg_type === "egg"
                    ? "bg-[#E09B2D]"
                    : "bg-[#FF875E]";
                return (
                  <div
                    key={item.dish_id}
                    className="rounded-2xl border border-[#E7E1F6] bg-white p-3 transition hover:border-[#A78BFA]"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className={`h-2 w-2 shrink-0 rounded-full ${vegColor}`} title={item.veg_type} />
                          <span className="truncate text-xs font-bold text-[#29243D]">{item.name}</span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-[#6F668E]">
                          {formatINR(item.unit_price)} each · <span className="font-mono">{item.dish_id}</span>
                        </div>
                        {!item.safe_for_user && (
                          <div className="mt-1 text-[10px] font-bold text-[#B42341]">
                            Conflict: {item.conflict_reasons.join(", ")}
                          </div>
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => onRemoveItem(item.dish_id)}
                        disabled={isBusy}
                        aria-label={`Remove ${item.name}`}
                        className="rounded-xl p-1.5 text-[#8E84AD] transition hover:bg-[#FEF0F2] hover:text-[#B42341] disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="mt-2.5 flex items-center justify-between">
                      <div className="inline-flex items-center rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] p-0.5">
                        <button
                          type="button"
                          onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                          disabled={isBusy}
                          aria-label={`Decrease quantity of ${item.name}`}
                          className="rounded-lg px-2 py-1 text-[#29243D] transition hover:bg-white disabled:opacity-50"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="min-w-[26px] text-center text-xs font-extrabold text-[#29243D]">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                          disabled={isBusy}
                          aria-label={`Increase quantity of ${item.name}`}
                          className="rounded-lg px-2 py-1 text-[#29243D] transition hover:bg-white disabled:opacity-50"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>

                      <span className="font-display text-sm font-bold text-[#29243D]">
                        {formatINR(item.line_total)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {hasItems && cart && (
        <div className="space-y-3 border-t border-[#E7E1F6] bg-[#FAF8FF] p-4">
          <div className="space-y-1.5 text-xs text-[#585075]">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span className="font-semibold text-[#29243D]">{formatINR(cart.subtotal)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery</span>
              <span className="font-bold text-[#1A6B52]">
                {cart.delivery_fee === 0 ? "Free" : formatINR(cart.delivery_fee)}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Taxes</span>
              <span className="font-semibold text-[#29243D]">{formatINR(cart.taxes)}</span>
            </div>
            <div className="flex items-baseline justify-between border-t border-[#E7E1F6] pt-2.5">
              <span className="text-sm font-bold text-[#29243D]">Total</span>
              <span className="font-display text-xl font-extrabold text-[#29243D]">
                {formatINR(cart.total_amount)}
              </span>
            </div>
          </div>

          {cart.budget_status.budget_limit !== null && (
            <div
              className={`rounded-xl border px-3 py-2 text-[11px] font-bold ${
                cart.budget_status.within_budget
                  ? "border-[#BEE5D6] bg-[#EAF7F2] text-[#1A6B52]"
                  : "border-[#F4DFB0] bg-[#FFF5E2] text-[#8E5D14]"
              }`}
            >
              {cart.budget_status.within_budget
                ? `Within your ${formatINR(cart.budget_status.budget_limit)} budget`
                : `Over your ${formatINR(cart.budget_status.budget_limit)} budget by ${formatINR(cart.budget_status.over_by)}`}
            </div>
          )}

          {cart.requires_high_value_confirm && (
            <div className="flex items-start gap-1.5 rounded-xl border border-[#F8C6D0] bg-[#FEF0F2] px-3 py-2 text-[11px] font-semibold text-[#B42341]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Exceeds ₹2,000 — extra confirmation required.</span>
            </div>
          )}

          <button
            type="button"
            disabled={chatBusy}
            onClick={onPreviewInChat}
            className="tg-gradient-btn w-full rounded-2xl px-4 py-3 text-xs font-bold text-white shadow-[0_10px_22px_-10px_rgba(112,85,199,0.5)] transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {ctaLabel}
          </button>
        </div>
      )}
    </aside>
  );
}
