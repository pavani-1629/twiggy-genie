import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FastForward,
  MapPin,
  Package,
  RefreshCw,
  Store,
  XCircle,
} from "lucide-react";
import { ApiError, api } from "../lib/api";
import { getCuisineImage } from "../lib/cuisines";
import {
  ORDER_STATUS_STEPS,
  formatDateTime,
  formatINR,
  getOrderStatusBadge,
} from "../lib/format";
import type { OrderRecord } from "../types/api";

export function OrdersPage() {
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyRef, setBusyRef] = useState<string | null>(null);

  const loadOrders = useCallback(async () => {
    setError(null);
    try {
      const data = await api.listOrders(30);
      setOrders(data.orders);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load orders.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  const handleCancel = async (orderRef: string) => {
    setBusyRef(orderRef);
    setError(null);
    try {
      const updated = await api.cancelOrder(orderRef);
      setOrders((prev) => prev.map((o) => (o.order_number === orderRef ? updated : o)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not cancel order.");
    } finally {
      setBusyRef(null);
    }
  };

  const handleAdvance = async (orderRef: string) => {
    setBusyRef(orderRef);
    setError(null);
    try {
      const updated = await api.advanceOrder(orderRef);
      setOrders((prev) => prev.map((o) => (o.order_number === orderRef ? updated : o)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not advance order status.");
    } finally {
      setBusyRef(null);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-[-0.025em] text-[#29243D] sm:text-3xl">
            Your Orders
          </h1>
          <p className="mt-1 text-sm text-[#6F668E]">
            Live kitchen-to-doorstep tracking for every Twiggy Genie order.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadOrders()}
          className="inline-flex items-center gap-1.5 rounded-2xl border border-[#E7E1F6] bg-white px-4 py-2.5 text-xs font-bold text-[#29243D] shadow-sm transition hover:border-[#A78BFA] hover:bg-[#EFEAFF]"
        >
          <RefreshCw className="h-3.5 w-3.5 text-[#7055C7]" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-4 py-3 text-xs font-medium text-[#B42341]">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <div className="h-48 animate-pulse rounded-[24px] border border-[#E7E1F6] bg-white" />
          <div className="h-48 animate-pulse rounded-[24px] border border-[#E7E1F6] bg-white" />
        </div>
      ) : orders.length === 0 ? (
        <div className="tg-shadow-card flex flex-col items-center justify-center rounded-[28px] border border-[#E7E1F6] bg-white px-6 py-16 text-center">
          <div className="tg-gradient-soft mb-4 flex h-14 w-14 items-center justify-center rounded-2xl text-[#7055C7]">
            <Package className="h-6 w-6" />
          </div>
          <h2 className="font-display text-xl font-bold text-[#29243D]">No orders placed yet</h2>
          <p className="mt-1 max-w-sm text-sm text-[#6F668E]">
            Explore curated kitchens nearby, build your basket, and place your first order.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-2.5">
            <Link
              to="/explore"
              className="tg-gradient-btn rounded-2xl px-5 py-2.5 text-xs font-bold text-white shadow-sm transition hover:opacity-95"
            >
              Explore restaurants
            </Link>
            <Link
              to="/"
              className="rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-5 py-2.5 text-xs font-bold text-[#29243D] transition hover:bg-[#EFEAFF]"
            >
              Open Order Desk
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((order) => {
            const activeIdx = ORDER_STATUS_STEPS.findIndex((s) => s.key === order.status);
            const isCancelled = order.status === "CANCELLED";
            const isDelivered = order.status === "DELIVERED";
            const isBusy = busyRef === order.order_number;

            return (
              <article
                key={order.id}
                className="tg-shadow-card overflow-hidden rounded-[24px] border border-[#E7E1F6] bg-white"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E7E1F6] bg-[#FAF8FF] px-5 py-3.5">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-mono text-sm font-extrabold text-[#29243D]">
                      {order.order_number}
                    </span>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getOrderStatusBadge(
                        order.status
                      )}`}
                    >
                      {order.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <div className="text-xs font-medium text-[#6F668E]">
                    Placed {formatDateTime(order.placed_at)}
                  </div>
                </div>

                <div className="space-y-4 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      {order.restaurant.cuisine && (
                        <img
                          src={getCuisineImage(order.restaurant.cuisine)}
                          alt={order.restaurant.cuisine}
                          className="h-12 w-12 shrink-0 rounded-2xl object-cover"
                        />
                      )}
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-1.5 text-sm font-bold text-[#29243D]">
                          <Store className="h-4 w-4 text-[#7055C7]" />
                          <span>{order.restaurant.name ?? order.restaurant.id}</span>
                          {order.restaurant.city && (
                            <span className="text-xs font-medium text-[#6F668E]">
                              · {order.restaurant.city}
                            </span>
                          )}
                        </div>
                        {order.delivery_address && (
                          <div className="flex items-center gap-1.5 text-xs text-[#585075]">
                            <MapPin className="h-3.5 w-3.5 text-[#FF875E]" />
                            <span>{order.delivery_address}</span>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="text-right">
                      <div className="font-display text-xl font-extrabold text-[#29243D]">
                        {formatINR(order.total_amount)}
                      </div>
                      {order.eta_minutes !== null && !isCancelled && !isDelivered && (
                        <div className="inline-flex items-center gap-1 text-xs font-bold text-[#B94D27]">
                          <Clock className="h-3.5 w-3.5 text-[#FF875E]" />
                          ETA {order.eta_minutes} min
                        </div>
                      )}
                    </div>
                  </div>

                  {!isCancelled ? (
                    <div className="grid grid-cols-5 gap-2 pt-1">
                      {ORDER_STATUS_STEPS.map((step, idx) => {
                        const completed = idx <= activeIdx;
                        return (
                          <div key={step.key} className="space-y-1.5">
                            <div
                              className={`h-2.5 rounded-full transition-all ${
                                isDelivered
                                  ? "bg-[#1A8A65]"
                                  : completed
                                  ? "tg-gradient"
                                  : "bg-[#EFEAFF]"
                              }`}
                            />
                            <div
                              className={`truncate text-[10.5px] font-bold ${
                                completed ? "text-[#29243D]" : "text-[#8E84AD]"
                              }`}
                            >
                              {step.label}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-2.5 text-xs font-semibold text-[#B42341]">
                      <XCircle className="h-4 w-4" />
                      This order has been cancelled.
                    </div>
                  )}

                  <div className="rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-2.5 text-xs text-[#29243D]">
                    {order.items.map((item) => (
                      <div key={item.dish_id} className="flex justify-between py-1">
                        <span>
                          <strong className="text-[#7055C7]">{item.quantity}×</strong> {item.name}{" "}
                          <span className="font-mono text-[10px] text-[#8E84AD]">({item.dish_id})</span>
                        </span>
                        <span className="font-bold">{formatINR(item.line_total)}</span>
                      </div>
                    ))}
                  </div>

                  <div className="space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-[0.16em] text-[#8E84AD]">
                      Status timeline
                    </div>
                    <div className="space-y-1.5">
                      {order.status_history.map((ev, i) => (
                        <div key={i} className="flex items-start justify-between gap-2 text-xs text-[#585075]">
                          <div className="flex items-center gap-2">
                            {ev.to_status === "CANCELLED" ? (
                              <XCircle className="h-3.5 w-3.5 shrink-0 text-[#B42341]" />
                            ) : (
                              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#7055C7]" />
                            )}
                            <span>
                              <strong className="text-[#29243D]">{ev.to_status.replaceAll("_", " ")}</strong>
                              {ev.note ? ` — ${ev.note}` : ""}
                            </span>
                          </div>
                          <span className="shrink-0 text-[11px] text-[#8E84AD]">
                            {formatDateTime(ev.occurred_at)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {!isCancelled && !isDelivered && (
                    <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#E7E1F6] pt-3.5">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleAdvance(order.order_number)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-[#D6CBFA] bg-[#EFEAFF] px-3.5 py-2 text-xs font-bold text-[#5B40B0] transition hover:bg-[#E4DCFF] disabled:opacity-50"
                      >
                        <FastForward className="h-3.5 w-3.5" />
                        Simulate next step
                      </button>

                      {order.cancellable && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleCancel(order.order_number)}
                          className="rounded-xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-2 text-xs font-bold text-[#B42341] transition hover:bg-[#FCE1E6] disabled:opacity-50"
                        >
                          Cancel order
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
