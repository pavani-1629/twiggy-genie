import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  Compass,
  Loader2,
  Plus,
  Send,
  ShoppingBag,
  X,
} from "lucide-react";
import { BrandMarkIcon } from "../components/BrandLogo";
import { CartPanel } from "../components/CartPanel";
import { OrderPreviewCard } from "../components/OrderPreviewCard";
import { ToolCallCard } from "../components/ToolCallCard";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../lib/api";
import { formatINR, formatTime } from "../lib/format";
import type { CartResponse, OrderPreview, OrderRecord, ToolCallTrace } from "../types/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  tool_calls?: ToolCallTrace[];
  timestamp: string;
  isError?: boolean;
}

const EXAMPLE_PROMPTS = [
  "Find vegetarian restaurants in Bengaluru",
  "Show me spicy dishes under ₹500",
  "Find food without peanuts",
  "Add two masala dosas to my cart",
  "Track my order",
];

const SHOWCASE_CARDS = [
  {
    title: "South Indian",
    caption: "Crisp dosas & filter coffee",
    img: "/cuisines/south-indian.jpg",
    prompt: "Find South Indian restaurants near me",
  },
  {
    title: "North Indian",
    caption: "Rich curries & warm naan",
    img: "/cuisines/north-indian.jpg",
    prompt: "Find top-rated North Indian restaurants",
  },
  {
    title: "Biryani",
    caption: "Slow-cooked saffron bowls",
    img: "/cuisines/biryani.jpg",
    prompt: "Find biryani options near me",
  },
];

const CART_MUTATING_TOOLS = new Set(["add_to_cart", "place_order"]);

export function ChatPage() {
  const { user } = useAuth();
  const location = useLocation();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [pendingPreview, setPendingPreview] = useState<OrderPreview | null>(null);
  const [lastPlacedOrder, setLastPlacedOrder] = useState<OrderRecord | null>(null);

  const [cart, setCart] = useState<CartResponse | null>(null);
  const [cartLoading, setCartLoading] = useState(true);
  const [busyDishId, setBusyDishId] = useState<string | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);

  const scrollEndRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const consumedAutoPrompt = useRef(false);

  const fetchCart = useCallback(async () => {
    try {
      const data = await api.getCart();
      setCart(data);
    } catch {
      // Preserve last snapshot on transient error
    } finally {
      setCartLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchCart();
  }, [fetchCart]);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pendingPreview, lastPlacedOrder, sending]);

  const sendMessage = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || sending) return;

      setErrorBanner(null);
      setInput("");
      setMessages((prev) => [
        ...prev,
        {
          id: `u_${Date.now()}`,
          role: "user",
          text: trimmed,
          timestamp: new Date().toISOString(),
        },
      ]);
      setSending(true);

      try {
        const res = await api.sendChat(trimmed, conversationId);
        setConversationId(res.conversation_id);
        setPendingPreview(res.pending_preview);
        if (res.order) {
          setLastPlacedOrder(res.order);
        }

        setMessages((prev) => [
          ...prev,
          {
            id: `a_${Date.now()}`,
            role: "assistant",
            text: res.reply,
            tool_calls: res.tool_calls,
            timestamp: new Date().toISOString(),
          },
        ]);

        const shouldRefreshCart =
          res.tool_calls.some((tc) => CART_MUTATING_TOOLS.has(tc.tool)) || Boolean(res.order);
        if (shouldRefreshCart) {
          await fetchCart();
        }
      } catch (err) {
        const msg =
          err instanceof ApiError
            ? err.code === "GEMINI_NOT_CONFIGURED"
              ? "Service configuration pending: add GEMINI_API_KEY to backend/.env to enable live ordering replies."
              : err.message
            : "Something went wrong while contacting Twiggy Genie.";
        setErrorBanner(msg);
        setMessages((prev) => [
          ...prev,
          {
            id: `e_${Date.now()}`,
            role: "assistant",
            text: msg,
            timestamp: new Date().toISOString(),
            isError: true,
          },
        ]);
      } finally {
        setSending(false);
        inputRef.current?.focus();
      }
    },
    [conversationId, fetchCart, sending]
  );

  // Trigger preview prompt when navigating from Explore page CTA
  useEffect(() => {
    const autoPrompt = (location.state as { autoPrompt?: string } | null)?.autoPrompt;
    if (autoPrompt && !consumedAutoPrompt.current) {
      consumedAutoPrompt.current = true;
      void sendMessage(autoPrompt);
    }
  }, [location.state, sendMessage]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(input);
    }
  };

  const handleNewConversation = () => {
    setConversationId(null);
    setMessages([]);
    setPendingPreview(null);
    setLastPlacedOrder(null);
    setErrorBanner(null);
    inputRef.current?.focus();
  };

  const handleUpdateQty = async (dishId: string, quantity: number) => {
    setBusyDishId(dishId);
    setErrorBanner(null);
    try {
      const updated = await api.updateCartItem(dishId, quantity);
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Could not update basket item.");
    } finally {
      setBusyDishId(null);
    }
  };

  const handleRemoveItem = async (dishId: string) => {
    setBusyDishId(dishId);
    setErrorBanner(null);
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Could not remove basket item.");
    } finally {
      setBusyDishId(null);
    }
  };

  const handleClearCart = async () => {
    setCartLoading(true);
    setErrorBanner(null);
    try {
      const cleared = await api.clearCart();
      setCart(cleared);
      setPendingPreview(null);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Could not clear basket.");
    } finally {
      setCartLoading(false);
    }
  };

  const handleConfirmPreview = (preview: OrderPreview) => {
    if (preview.requires_high_value_confirm) {
      void sendMessage(`Yes, please proceed with my order preview totalling ${formatINR(preview.total_amount)}.`);
    } else {
      void sendMessage("Yes, please place the order.");
    }
  };

  const handleCancelPreview = () => {
    void sendMessage("No, do not place the order yet.");
  };

  return (
    <div className="relative grid h-[calc(100dvh-10.25rem)] min-h-[480px] gap-5 lg:h-[calc(100vh-3rem)] lg:grid-cols-[minmax(0,1fr)_336px]">
      {/* Conversational Ordering Column */}
      <section className="tg-shadow-card flex min-h-0 flex-col overflow-hidden rounded-[24px] border border-[#E7E1F6] bg-white">
        {/* Refined Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E7E1F6] px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <BrandMarkIcon size={34} variant="light" />
            <div>
              <h1 className="font-display text-sm font-bold text-[#29243D]">Order Desk</h1>
              <p className="text-[11px] font-medium text-[#6F668E]">
                Tailored for <strong className="capitalize text-[#7055C7]">{user?.diet}</strong>
                {user?.allergens?.length ? ` · No ${user.allergens.join(", ")}` : ""}
                {user?.city ? ` · ${user.city}` : ""}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/explore"
              className="hidden items-center gap-1.5 rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3 py-1.5 text-xs font-bold text-[#585075] transition hover:border-[#A78BFA] hover:text-[#29243D] sm:inline-flex"
            >
              <Compass className="h-3.5 w-3.5 text-[#7055C7]" />
              Explore menus
            </Link>

            <button
              type="button"
              onClick={() => setMobileCartOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#FFD3BE] bg-[#FFF0E8] px-3 py-1.5 text-xs font-bold text-[#B94D27] lg:hidden"
            >
              <ShoppingBag className="h-3.5 w-3.5" />
              {cart?.item_count ?? 0}
            </button>

            <button
              type="button"
              onClick={handleNewConversation}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E7E1F6] bg-white px-3 py-1.5 text-xs font-bold text-[#29243D] transition hover:border-[#A78BFA] hover:bg-[#EFEAFF]"
            >
              <Plus className="h-3.5 w-3.5 text-[#FF875E]" />
              New
            </button>
          </div>
        </div>

        {/* Message Feed */}
        <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-7">
          {messages.length === 0 ? (
            <div className="mx-auto flex min-h-full max-w-2xl flex-col items-center justify-start py-2 text-center sm:justify-center sm:py-4">
              <div className="tg-gradient-soft mb-4 rounded-3xl p-2 shadow-[0_16px_32px_-16px_rgba(112,85,199,0.35)]">
                <BrandMarkIcon size={58} variant="light" />
              </div>
              <h2 className="font-display text-2xl font-bold tracking-[-0.03em] text-[#29243D] sm:text-[34px]">
                What sounds good tonight{user?.name ? `, ${user.name}` : ""}?
              </h2>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-[#6F668E]">
                Order in plain English. We check live kitchens, keep your allergens out, and preview your exact
                bill before anything is placed.
              </p>

              {/* Editorial Cuisine Quick Cards */}
              <div className="mt-6 grid w-full gap-3 sm:grid-cols-3">
                {SHOWCASE_CARDS.map((card) => (
                  <button
                    key={card.title}
                    type="button"
                    onClick={() => void sendMessage(card.prompt)}
                    className="group overflow-hidden rounded-2xl border border-[#E7E1F6] bg-[#FAF8FF] text-left transition hover:-translate-y-0.5 hover:border-[#A78BFA] hover:shadow-md"
                  >
                    <div className="relative h-24 overflow-hidden">
                      <img
                        src={card.img}
                        alt={card.title}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2 px-3 py-2.5">
                      <div className="min-w-0">
                        <div className="truncate font-display text-xs font-bold text-[#29243D]">
                          {card.title}
                        </div>
                        <div className="truncate text-[10.5px] text-[#6F668E]">{card.caption}</div>
                      </div>
                      <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[#FF875E] transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                    </div>
                  </button>
                ))}
              </div>

              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {EXAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="rounded-full border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2 text-xs font-semibold text-[#585075] transition hover:border-[#FF875E] hover:bg-[#FFF0E8] hover:text-[#B94D27]"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-5">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`tg-fade-up flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                >
                  <div
                    className={`max-w-[90%] rounded-3xl px-4.5 py-3 text-sm leading-relaxed sm:max-w-[82%] ${
                      msg.role === "user"
                        ? "rounded-br-lg bg-[#29243D] text-white shadow-[0_10px_22px_-12px_rgba(41,36,61,0.45)]"
                        : msg.isError
                        ? "rounded-bl-lg border border-[#F8C6D0] bg-[#FEF0F2] text-[#B42341]"
                        : "rounded-bl-lg border border-[#E7E1F6] border-l-[3px] border-l-[#A78BFA] bg-[#FAF8FF] text-[#29243D]"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.text}</p>
                  </div>

                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <div className="mt-2.5 w-full max-w-[92%] space-y-1.5 sm:max-w-[82%]">
                      <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-[0.16em] text-[#8E84AD]">
                        <span className="h-1.5 w-1.5 rounded-full bg-[#FF875E]" />
                        Live Actions · {msg.tool_calls.length} MCP call{msg.tool_calls.length === 1 ? "" : "s"}
                      </div>
                      {msg.tool_calls.map((tc, idx) => (
                        <ToolCallCard key={`${msg.id}-tc-${idx}`} trace={tc} />
                      ))}
                    </div>
                  )}

                  <span className="mt-1 px-1 text-[10px] font-medium text-[#8E84AD]">
                    {formatTime(msg.timestamp)}
                  </span>
                </div>
              ))}

              {pendingPreview && (
                <div className="max-w-[95%] sm:max-w-[86%]">
                  <OrderPreviewCard
                    preview={pendingPreview}
                    disabled={sending}
                    onConfirm={handleConfirmPreview}
                    onCancel={handleCancelPreview}
                  />
                </div>
              )}

              {lastPlacedOrder && (
                <div className="tg-fade-up flex max-w-[95%] flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#BEE5D6] bg-[#EAF7F2] px-4 py-3.5 text-xs text-[#1A6B52] sm:max-w-[86%]">
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2 className="h-5 w-5 shrink-0 text-[#1A8A65]" />
                    <div>
                      <div className="font-bold text-[#29243D]">
                        Order {lastPlacedOrder.order_number} confirmed · {formatINR(lastPlacedOrder.total_amount)}
                      </div>
                      <div className="text-[#1A6B52]">
                        Status: {lastPlacedOrder.status.replaceAll("_", " ")}
                        {lastPlacedOrder.eta_minutes ? ` · ETA ${lastPlacedOrder.eta_minutes} min` : ""}
                      </div>
                    </div>
                  </div>
                  <Link
                    to="/orders"
                    className="shrink-0 rounded-xl bg-[#29243D] px-3.5 py-2 font-bold text-white transition hover:bg-[#7055C7]"
                  >
                    Track order
                  </Link>
                </div>
              )}

              {sending && (
                <div className="inline-flex items-center gap-2.5 rounded-2xl border border-[#E7E1F6] bg-[#EFEAFF] px-4 py-2.5 text-xs font-semibold text-[#5B40B0]">
                  <Loader2 className="h-4 w-4 animate-spin text-[#7055C7]" />
                  Checking live kitchens &amp; updating your basket…
                </div>
              )}

              <div ref={scrollEndRef} />
            </div>
          )}
        </div>

        {errorBanner && (
          <div className="mx-4 mb-2 flex items-center justify-between gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-2.5 text-xs font-medium text-[#B42341] sm:mx-6">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorBanner}</span>
            </div>
            <button type="button" onClick={() => setErrorBanner(null)} aria-label="Dismiss error">
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Composer */}
        <form onSubmit={handleSubmit} className="border-t border-[#E7E1F6] bg-[#FAF8FF] p-3 sm:p-4">
          <div className="mx-auto flex max-w-3xl items-end gap-2.5">
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={sending}
              placeholder="Ask for dishes, adjust basket, or track…"
              className="max-h-32 flex-1 resize-none overflow-y-auto rounded-2xl border border-[#E7E1F6] bg-white px-4 py-3 text-sm text-[#29243D] shadow-sm transition placeholder:text-[#968CB5] focus:border-[#7055C7] focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              aria-label="Send message"
              className="tg-gradient-btn flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl text-white shadow-[0_10px_20px_-8px_rgba(112,85,199,0.55)] transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
          </div>
        </form>
      </section>

      {/* Desktop Live Basket */}
      <div className="hidden min-h-0 lg:block">
        <CartPanel
          cart={cart}
          loading={cartLoading}
          busyDishId={busyDishId}
          onUpdateQty={handleUpdateQty}
          onRemoveItem={handleRemoveItem}
          onClearCart={handleClearCart}
          onPreviewInChat={() => void sendMessage("Please preview my order")}
          chatBusy={sending}
        />
      </div>

      {/* Mobile Basket Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-[#29243D]/45 backdrop-blur-sm lg:hidden">
          <div className="relative h-full w-full max-w-sm bg-[#F7F4FF] p-3 shadow-2xl">
            <button
              type="button"
              onClick={() => setMobileCartOpen(false)}
              aria-label="Close basket"
              className="absolute right-5 top-5 z-10 rounded-xl bg-[#EFEAFF] p-1.5 text-[#29243D]"
            >
              <X className="h-4 w-4" />
            </button>
            <CartPanel
              cart={cart}
              loading={cartLoading}
              busyDishId={busyDishId}
              onUpdateQty={handleUpdateQty}
              onRemoveItem={handleRemoveItem}
              onClearCart={handleClearCart}
              onPreviewInChat={() => {
                setMobileCartOpen(false);
                void sendMessage("Please preview my order");
              }}
              chatBusy={sending}
            />
          </div>
        </div>
      )}
    </div>
  );
}
