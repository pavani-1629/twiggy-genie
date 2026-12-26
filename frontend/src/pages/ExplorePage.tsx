import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Clock,
  Flame,
  Loader2,
  MapPin,
  Minus,
  Plus,
  Search,
  ShieldCheck,
  ShoppingBag,
  Star,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { CartPanel } from "../components/CartPanel";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../lib/api";
import { CUISINE_LIST, getCuisineImage, getCuisineTagClass } from "../lib/cuisines";
import { CITIES, formatINR, formatPriceBand } from "../lib/format";
import type { CartResponse, MenuDish, RestaurantMenuResponse, RestaurantSummary } from "../types/api";

export function ExplorePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [city, setCity] = useState<string>(user?.city || "Bengaluru");
  const [cuisine, setCuisine] = useState<string>("All");
  const [query, setQuery] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [vegOnly, setVegOnly] = useState(false);

  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loadingList, setLoadingList] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedRestId, setSelectedRestId] = useState<string | null>(null);
  const [menuData, setMenuData] = useState<RestaurantMenuResponse | null>(null);
  const [loadingMenu, setLoadingMenu] = useState(false);
  const [menuQuery, setMenuQuery] = useState("");

  const [cart, setCart] = useState<CartResponse | null>(null);
  const [cartLoading, setCartLoading] = useState(true);
  const [busyDishId, setBusyDishId] = useState<string | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [cartBanner, setCartBanner] = useState<string | null>(null);

  const fetchCart = useCallback(async () => {
    try {
      const data = await api.getCart();
      setCart(data);
    } catch {
      // keep previous snapshot
    } finally {
      setCartLoading(false);
    }
  }, []);

  const fetchRestaurants = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      const data = await api.searchRestaurants({
        city,
        cuisine: cuisine === "All" ? undefined : cuisine,
        query: query.trim() || undefined,
        only_open: onlyOpen || undefined,
        veg_only: vegOnly || undefined,
        limit: 40,
      });
      setRestaurants(data.restaurants);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load restaurants.");
    } finally {
      setLoadingList(false);
    }
  }, [city, cuisine, onlyOpen, query, vegOnly]);

  const fetchMenu = useCallback(
    async (restId: string, q?: string) => {
      setLoadingMenu(true);
      setError(null);
      try {
        const data = await api.getRestaurantMenu(restId, {
          query: q?.trim() || undefined,
          veg_only: vegOnly || undefined,
        });
        setMenuData(data);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Could not load menu.");
      } finally {
        setLoadingMenu(false);
      }
    },
    [vegOnly]
  );

  useEffect(() => {
    void fetchCart();
  }, [fetchCart]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchRestaurants();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [fetchRestaurants]);

  useEffect(() => {
    if (selectedRestId) {
      void fetchMenu(selectedRestId, menuQuery);
    }
  }, [fetchMenu, menuQuery, selectedRestId]);

  const getCartQty = (dishId: string): number => {
    return cart?.items.find((i) => i.dish_id === dishId)?.quantity ?? 0;
  };

  const handleAddToCart = async (dish: MenuDish) => {
    setBusyDishId(dish.id);
    setError(null);
    setCartBanner(null);
    try {
      const updated = await api.addCartItem(dish.id, 1, false);
      setCart(updated);
      setCartBanner(`Added ${dish.name} to your basket.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && /different restaurant|another restaurant/i.test(err.message)) {
        const confirmReplace = window.confirm(
          "Your basket contains dishes from another restaurant. Start a fresh basket with this dish?"
        );
        if (confirmReplace) {
          try {
            const replaced = await api.addCartItem(dish.id, 1, true);
            setCart(replaced);
            setCartBanner(`Switched basket and added ${dish.name}.`);
          } catch (retryErr) {
            setError(retryErr instanceof ApiError ? retryErr.message : "Could not add dish.");
          }
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Could not add dish to basket.");
      }
    } finally {
      setBusyDishId(null);
    }
  };

  const handleUpdateQty = async (dishId: string, quantity: number) => {
    setBusyDishId(dishId);
    setError(null);
    try {
      const updated = await api.updateCartItem(dishId, quantity);
      setCart(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update quantity.");
    } finally {
      setBusyDishId(null);
    }
  };

  const handleRemoveItem = async (dishId: string) => {
    setBusyDishId(dishId);
    setError(null);
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not remove item.");
    } finally {
      setBusyDishId(null);
    }
  };

  const handleClearCart = async () => {
    setCartLoading(true);
    try {
      const cleared = await api.clearCart();
      setCart(cleared);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not clear basket.");
    } finally {
      setCartLoading(false);
    }
  };

  const openPreviewInChat = () => {
    navigate("/", { state: { autoPrompt: "Please preview my order" } });
  };

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_336px]">
      {/* Left Main Discovery / Menu Column */}
      <div className="min-w-0 space-y-5">
        {/* Hero Search Strip (hidden in menu view for clean above-the-fold dishes) */}
        {!selectedRestId && (
          <section className="tg-hero-glow rounded-[28px] p-5 text-white sm:p-7">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-semibold text-[#FFF0E8]">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#A78BFA]" />
                  Filtered for {user?.diet ?? "your"} diet
                  {user?.allergens?.length ? ` · No ${user.allergens.join(", ")}` : ""}
                </div>
                <h1 className="mt-3 font-display text-2xl font-bold tracking-[-0.025em] sm:text-[32px]">
                  Explore kitchens &amp; menus
                </h1>
                <p className="mt-1 text-sm text-white/75">
                  {total} safe kitchen{total === 1 ? "" : "s"} matched in {city === "all" ? "all cities" : city}.
                </p>
              </div>

              <button
                type="button"
                onClick={() => setMobileCartOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-2xl bg-white/15 px-3.5 py-2 text-xs font-bold text-white backdrop-blur transition hover:bg-white/25 lg:hidden"
              >
                <ShoppingBag className="h-3.5 w-3.5 text-[#FF875E]" />
                Basket ({cart?.item_count ?? 0})
              </button>
            </div>

            <div className="mt-5 grid gap-2.5 sm:grid-cols-[minmax(0,1fr)_160px]">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8E84AD]" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search biryani, dosa, paneer, or restaurant…"
                  className="w-full rounded-2xl border border-white/15 bg-white py-3 pl-10 pr-4 text-sm text-[#29243D] shadow-sm placeholder:text-[#968CB5] focus:border-[#A78BFA] focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/25"
                />
              </div>

              <div className="relative">
                <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#FF875E]" />
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-2xl border border-white/15 bg-white py-3 pl-9 pr-3 text-sm font-semibold text-[#29243D] shadow-sm focus:border-[#A78BFA] focus:outline-none"
                >
                  <option value="all">All cities</option>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </section>
        )}

        {error && (
          <div className="flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-4 py-3 text-xs font-medium text-[#B42341]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {cartBanner && (
          <div className="flex items-center justify-between gap-2 rounded-2xl border border-[#BEE5D6] bg-[#EAF7F2] px-4 py-2.5 text-xs font-bold text-[#1A6B52]">
            <span>{cartBanner}</span>
            <button type="button" onClick={() => setCartBanner(null)} aria-label="Dismiss notification">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Restaurant List View */}
        {!selectedRestId ? (
          <>
            {/* Cuisine Pills + Filter Toggles */}
            <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="tg-no-scrollbar flex min-w-0 flex-1 items-center gap-2 overflow-x-auto pb-0.5">
                {CUISINE_LIST.map((item) => {
                  const active = cuisine === item;
                  return (
                    <button
                      key={item}
                      type="button"
                      onClick={() => setCuisine(item)}
                      className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-bold transition ${
                        active
                          ? "border-[#29243D] bg-[#29243D] text-white shadow-sm"
                          : "border-[#E7E1F6] bg-white text-[#585075] hover:border-[#A78BFA] hover:text-[#29243D]"
                      }`}
                    >
                      {item}
                    </button>
                  );
                })}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() => setOnlyOpen((prev) => !prev)}
                  className={`rounded-full border px-3 py-1.5 text-[11px] font-bold transition ${
                    onlyOpen
                      ? "border-[#7055C7] bg-[#EFEAFF] text-[#5B40B0]"
                      : "border-[#E7E1F6] bg-white text-[#6F668E]"
                  }`}
                >
                  Open now
                </button>
                <button
                  type="button"
                  onClick={() => setVegOnly((prev) => !prev)}
                  className={`rounded-full border px-3 py-1.5 text-[11px] font-bold transition ${
                    vegOnly
                      ? "border-[#BEE5D6] bg-[#EAF7F2] text-[#1A6B52]"
                      : "border-[#E7E1F6] bg-white text-[#6F668E]"
                  }`}
                >
                  Veg only
                </button>
              </div>
            </div>

            {loadingList ? (
              <div className="grid gap-4 sm:grid-cols-2">
                {[0, 1, 2, 3].map((i) => (
                  <div
                    key={i}
                    className="h-72 animate-pulse rounded-[24px] border border-[#E7E1F6] bg-white"
                  />
                ))}
              </div>
            ) : restaurants.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-[28px] border border-[#E7E1F6] bg-white px-6 py-16 text-center">
                <div className="tg-gradient-soft mb-3 flex h-12 w-12 items-center justify-center rounded-2xl text-[#7055C7]">
                  <UtensilsCrossed className="h-6 w-6" />
                </div>
                <h2 className="font-display text-lg font-bold text-[#29243D]">No kitchens match those filters</h2>
                <p className="mt-1 max-w-sm text-xs text-[#6F668E]">
                  Try broadening your cuisine filter, switching cities, or turning off Open now.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setCuisine("All");
                    setQuery("");
                    setVegOnly(false);
                    setOnlyOpen(false);
                  }}
                  className="mt-4 rounded-xl bg-[#29243D] px-4 py-2 text-xs font-bold text-white"
                >
                  Reset filters
                </button>
              </div>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2">
                {restaurants.map((rest) => (
                  <article
                    key={rest.id}
                    onClick={() => {
                      setMenuQuery("");
                      setSelectedRestId(rest.id);
                    }}
                    className="tg-shadow-card group flex cursor-pointer flex-col overflow-hidden rounded-[24px] border border-[#E7E1F6] bg-white transition hover:-translate-y-0.5 hover:border-[#A78BFA]"
                  >
                    <div className="relative h-44 overflow-hidden bg-[#EFEAFF]">
                      <img
                        src={getCuisineImage(rest.cuisine)}
                        alt={`${rest.cuisine} dishes at ${rest.name}`}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-[#29243D]/70 via-transparent to-transparent" />

                      <div className="absolute left-3 top-3 flex items-center gap-1.5">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold backdrop-blur ${
                            rest.is_open
                              ? "bg-[#EAF7F2]/95 text-[#1A6B52]"
                              : "bg-[#29243D]/85 text-[#FFF0E8]"
                          }`}
                        >
                          {rest.is_open ? "Open" : "Closed"}
                        </span>
                      </div>

                      <div className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-extrabold text-[#29243D] shadow-sm">
                        <Star className="h-3 w-3 fill-[#FF875E] text-[#FF875E]" />
                        {rest.rating.toFixed(1)}
                      </div>

                      <div className="absolute bottom-3 left-3 right-3 flex items-end justify-between gap-2 text-white">
                        <div className="min-w-0">
                          <h2 className="truncate font-display text-lg font-bold leading-tight drop-shadow-sm">
                            {rest.name}
                          </h2>
                          <p className="text-[11px] font-medium text-white/85">
                            {rest.city} · {formatPriceBand(rest.price_band)}
                          </p>
                        </div>
                        <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#29243D]/85 px-2.5 py-1 text-[10.5px] font-bold backdrop-blur">
                          <Clock className="h-3 w-3 text-[#FF875E]" />
                          {rest.eta_minutes}m
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-1 flex-col justify-between gap-3 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[10.5px] font-bold ${getCuisineTagClass(
                            rest.cuisine
                          )}`}
                        >
                          {rest.cuisine}
                        </span>
                        <span className="text-[11px] font-semibold text-[#6F668E]">
                          {rest.safe_dish_count} safe · from {formatINR(rest.min_dish_price)}
                        </span>
                      </div>

                      {rest.sample_safe_dishes && rest.sample_safe_dishes.length > 0 && (
                        <div className="space-y-1 border-t border-[#F0ECFB] pt-2.5">
                          {rest.sample_safe_dishes.slice(0, 2).map((d) => (
                            <div key={d.id} className="flex items-center justify-between text-xs text-[#585075]">
                              <span className="truncate pr-2">{d.name}</span>
                              <span className="shrink-0 font-bold text-[#29243D]">{formatINR(d.price)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </>
        ) : (
          /* Selected Restaurant Menu View */
          <div className="tg-fade-up space-y-4">
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => {
                  setSelectedRestId(null);
                  setMenuData(null);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#E7E1F6] bg-white px-3.5 py-1.5 text-xs font-bold text-[#29243D] shadow-sm transition hover:border-[#A78BFA] hover:bg-[#EFEAFF]"
              >
                <ArrowLeft className="h-3.5 w-3.5 text-[#7055C7]" />
                Back to kitchens
              </button>

              <button
                type="button"
                onClick={() => setMobileCartOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#FFD3BE] bg-[#FFF0E8] px-3.5 py-1.5 text-xs font-bold text-[#B94D27] lg:hidden"
              >
                <ShoppingBag className="h-3.5 w-3.5" />
                Basket ({cart?.item_count ?? 0})
              </button>
            </div>

            {loadingMenu && !menuData ? (
              <div className="flex h-64 items-center justify-center rounded-[24px] border border-[#E7E1F6] bg-white">
                <Loader2 className="h-6 w-6 animate-spin text-[#7055C7]" />
              </div>
            ) : menuData ? (
              <>
                <div className="tg-shadow-card overflow-hidden rounded-[24px] border border-[#E7E1F6] bg-white">
                  <div className="relative h-48 overflow-hidden">
                    <img
                      src={getCuisineImage(menuData.restaurant.cuisine)}
                      alt={menuData.restaurant.cuisine}
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-[#29243D]/85 via-[#29243D]/30 to-transparent" />
                    <div className="absolute bottom-4 left-5 right-5 flex flex-wrap items-end justify-between gap-3 text-white">
                      <div>
                        <div className="mb-1 flex items-center gap-2">
                          <span className="rounded-full bg-[#FF875E] px-2.5 py-0.5 text-[10px] font-bold text-white">
                            {menuData.restaurant.cuisine}
                          </span>
                          <span className="rounded-full bg-white/20 px-2.5 py-0.5 text-[10px] font-bold backdrop-blur">
                            {menuData.restaurant.is_open ? "Open now" : "Closed"}
                          </span>
                        </div>
                        <h2 className="font-display text-2xl font-bold sm:text-3xl">
                          {menuData.restaurant.name}
                        </h2>
                        <p className="text-xs text-white/85">
                          {menuData.restaurant.city} · Hours {menuData.restaurant.open_hours} ·{" "}
                          {menuData.safe_dishes} of {menuData.total_dishes} dishes fit your profile
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1 text-xs font-extrabold text-[#29243D]">
                          <Star className="h-3.5 w-3.5 fill-[#FF875E] text-[#FF875E]" />
                          {menuData.restaurant.rating.toFixed(1)}
                        </span>
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#29243D]/85 px-3 py-1 text-xs font-bold text-white backdrop-blur">
                          <Clock className="h-3.5 w-3.5 text-[#FF875E]" />
                          {menuData.restaurant.eta_minutes} min
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E7E1F6] bg-[#FAF8FF] px-5 py-3">
                    <div className="relative min-w-[200px] flex-1">
                      <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8E84AD]" />
                      <input
                        type="text"
                        value={menuQuery}
                        onChange={(e) => setMenuQuery(e.target.value)}
                        placeholder="Filter dishes on this menu…"
                        className="w-full rounded-xl border border-[#E7E1F6] bg-white py-2 pl-9 pr-3 text-xs text-[#29243D] focus:border-[#7055C7] focus:outline-none"
                      />
                    </div>
                    <span className="text-[11px] font-medium text-[#6F668E]">
                      Kitchen descriptions are displayed as untrusted data.
                    </span>
                  </div>
                </div>

                {!menuData.restaurant.is_open && (
                  <div className="rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-4 py-3 text-xs font-semibold text-[#B42341]">
                    This restaurant is currently closed and cannot accept orders.
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                  {menuData.dishes.map((dish) => {
                    const qty = getCartQty(dish.id);
                    const isBusy = busyDishId === dish.id;
                    const vegColor =
                      dish.veg_type === "veg"
                        ? "bg-[#1A8A65]"
                        : dish.veg_type === "egg"
                        ? "bg-[#E09B2D]"
                        : "bg-[#FF875E]";

                    return (
                      <div
                        key={dish.id}
                        className={`flex flex-col justify-between gap-3 rounded-2xl border bg-white p-4 transition ${
                          dish.safe_for_user
                            ? "border-[#E7E1F6] hover:border-[#A78BFA] hover:shadow-sm"
                            : "border-[#F8C6D0]/80 bg-[#FEF8F9] opacity-85"
                        }`}
                      >
                        <div className="space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span
                                  className={`h-2.5 w-2.5 shrink-0 rounded-full ${vegColor}`}
                                  title={dish.veg_type}
                                />
                                <h3 className="truncate font-display text-sm font-bold text-[#29243D]">
                                  {dish.name}
                                </h3>
                              </div>
                              <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10.5px] text-[#6F668E]">
                                <span className="font-mono">{dish.id}</span>
                                <span>·</span>
                                <span>{dish.prep_minutes}m prep</span>
                                {dish.jain_friendly && (
                                  <span className="rounded-full bg-[#EFEAFF] px-2 py-0.5 font-bold text-[#5B40B0]">
                                    Jain
                                  </span>
                                )}
                                {dish.spice_level > 0 && (
                                  <span className="inline-flex items-center gap-0.5 font-semibold text-[#B94D27]">
                                    <Flame className="h-3 w-3 text-[#FF875E]" />
                                    {dish.spice_level}/5
                                  </span>
                                )}
                              </div>
                            </div>

                            <span className="shrink-0 font-display text-base font-extrabold text-[#29243D]">
                              {formatINR(dish.price)}
                            </span>
                          </div>

                          {dish.allergens.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {dish.allergens.map((alg) => (
                                <span
                                  key={alg}
                                  className="rounded-full bg-[#FFF0E8] px-2 py-0.5 text-[10px] font-semibold text-[#A84723]"
                                >
                                  {alg}
                                </span>
                              ))}
                            </div>
                          )}

                          {!dish.safe_for_user && (
                            <div className="text-[11px] font-semibold text-[#B42341]">
                              Blocked: {dish.conflict_reasons.join(", ")}
                            </div>
                          )}
                        </div>

                        <div className="flex items-center justify-between pt-1">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#585075]">
                            <Star className="h-3 w-3 fill-[#FF875E] text-[#FF875E]" />
                            {dish.rating.toFixed(1)}
                          </span>

                          {qty > 0 ? (
                            <div className="inline-flex items-center rounded-xl border border-[#7055C7] bg-[#EFEAFF] p-0.5">
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => void handleUpdateQty(dish.id, qty - 1)}
                                className="rounded-lg px-2 py-1 text-[#5B40B0] transition hover:bg-white disabled:opacity-50"
                                aria-label={`Decrease ${dish.name}`}
                              >
                                <Minus className="h-3.5 w-3.5" />
                              </button>
                              <span className="min-w-[24px] text-center text-xs font-extrabold text-[#29243D]">
                                {qty}
                              </span>
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => void handleUpdateQty(dish.id, qty + 1)}
                                className="rounded-lg px-2 py-1 text-[#5B40B0] transition hover:bg-white disabled:opacity-50"
                                aria-label={`Increase ${dish.name}`}
                              >
                                <Plus className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              disabled={!dish.safe_for_user || !menuData.restaurant.is_open || isBusy}
                              onClick={() => void handleAddToCart(dish)}
                              className="inline-flex items-center gap-1 rounded-xl bg-[#29243D] px-3.5 py-2 text-xs font-bold text-white transition hover:bg-[#7055C7] disabled:cursor-not-allowed disabled:bg-[#DDD7EE] disabled:text-[#8E84AD]"
                            >
                              {isBusy ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Plus className="h-3.5 w-3.5 text-[#FF875E]" />
                              )}
                              Add
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : null}
          </div>
        )}
      </div>

      {/* Desktop Live Basket */}
      <div className="sticky top-6 hidden h-[calc(100vh-3rem)] lg:block">
        <CartPanel
          cart={cart}
          loading={cartLoading}
          busyDishId={busyDishId}
          onUpdateQty={handleUpdateQty}
          onRemoveItem={handleRemoveItem}
          onClearCart={handleClearCart}
          onPreviewInChat={openPreviewInChat}
          ctaLabel="Preview & confirm in Order Desk"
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
                openPreviewInChat();
              }}
              ctaLabel="Preview & confirm in Order Desk"
            />
          </div>
        </div>
      )}
    </div>
  );
}
