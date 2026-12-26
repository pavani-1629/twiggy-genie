import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, Save, ShieldCheck, Wallet } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../lib/api";
import { CITIES, COMMON_ALLERGENS, DIET_OPTIONS, formatINR, getDietMeta } from "../lib/format";
import type { DietType } from "../types/api";

export function ProfilePage() {
  const { user, setUser } = useAuth();

  const [name, setName] = useState(user?.name ?? "");
  const [city, setCity] = useState(user?.city ?? "Bengaluru");
  const [address, setAddress] = useState(user?.address ?? "");
  const [diet, setDiet] = useState<DietType>(user?.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.allergens ?? []);
  const [budget, setBudget] = useState(user?.budget ? String(user.budget) : "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (user) {
      setName(user.name ?? "");
      setCity(user.city ?? "Bengaluru");
      setAddress(user.address ?? "");
      setDiet(user.diet);
      setAllergens(user.allergens ?? []);
      setBudget(user.budget ? String(user.budget) : "");
    }
  }, [user]);

  const toggleAllergen = (key: string) => {
    setSaved(false);
    setAllergens((prev) => (prev.includes(key) ? prev.filter((a) => a !== key) : [...prev, key]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaved(false);

    const parsedBudget = budget.trim() ? Number(budget) : null;
    if (parsedBudget !== null && (!Number.isInteger(parsedBudget) || parsedBudget <= 0)) {
      setError("Budget must be a positive whole number in rupees.");
      return;
    }

    setSaving(true);
    try {
      const updated = await api.updateProfile({
        name: name.trim() || null,
        city,
        address: address.trim() || null,
        diet,
        allergens,
        budget: parsedBudget,
      });
      setUser(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  const dietMeta = getDietMeta(diet);
  const initials = (name || user?.email || "TG").slice(0, 2).toUpperCase();

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {/* Header Banner */}
      <div className="tg-hero-glow flex flex-wrap items-center justify-between gap-4 rounded-[28px] p-6 text-white sm:p-8">
        <div className="flex items-center gap-4">
          <div className="tg-gradient flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl font-display text-xl font-extrabold text-white shadow-lg">
            {initials}
          </div>
          <div>
            <h1 className="font-display text-2xl font-bold tracking-[-0.02em]">
              {name || "Your Dining Profile"}
            </h1>
            <p className="mt-0.5 text-sm text-white/75">{user?.email ?? "Guest User"}</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-semibold text-white backdrop-blur">
            <span className={`h-2 w-2 rounded-full ${dietMeta.dotColor}`} />
            {dietMeta.label}
          </span>
          {budget && Number(budget) > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF0E8] px-3 py-1.5 text-xs font-bold text-[#B94D27]">
              <Wallet className="h-3.5 w-3.5" />
              {formatINR(Number(budget))} budget
            </span>
          )}
        </div>
      </div>

      <div className="tg-shadow-card rounded-[28px] border border-[#E7E1F6] bg-white p-6 sm:p-8">
        <div className="mb-6 flex items-center gap-3 rounded-2xl border border-[#D6CBFA] bg-[#EFEAFF] px-4 py-3 text-xs font-medium text-[#4D3896]">
          <ShieldCheck className="h-4 w-4 shrink-0 text-[#7055C7]" />
          <span>
            Dietary and allergen preferences are strictly enforced at the backend before any dish can enter your
            basket.
          </span>
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-4 py-3 text-xs font-medium text-[#B42341]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {saved && (
          <div className="mb-4 flex items-center gap-2 rounded-2xl border border-[#BEE5D6] bg-[#EAF7F2] px-4 py-3 text-xs font-bold text-[#1A6B52]">
            <CheckCircle2 className="h-4 w-4" />
            Your dining preferences have been saved.
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="pf-name" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Display Name
              </label>
              <input
                id="pf-name"
                type="text"
                value={name}
                onChange={(e) => {
                  setSaved(false);
                  setName(e.target.value);
                }}
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              />
            </div>

            <div>
              <label htmlFor="pf-city" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Delivery City
              </label>
              <select
                id="pf-city"
                value={city}
                onChange={(e) => {
                  setSaved(false);
                  setCity(e.target.value);
                }}
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label htmlFor="pf-address" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Delivery Address
              </label>
              <input
                id="pf-address"
                type="text"
                value={address}
                onChange={(e) => {
                  setSaved(false);
                  setAddress(e.target.value);
                }}
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              />
            </div>

            <div>
              <label htmlFor="pf-budget" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Default Budget (₹)
              </label>
              <input
                id="pf-budget"
                type="number"
                min={1}
                step={1}
                value={budget}
                onChange={(e) => {
                  setSaved(false);
                  setBudget(e.target.value);
                }}
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              />
            </div>
          </div>

          <div>
            <span className="mb-2.5 block text-xs font-bold text-[#29243D]">Dietary Preference</span>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {DIET_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setSaved(false);
                    setDiet(opt.value);
                  }}
                  className={`rounded-2xl border px-3.5 py-3 text-left transition ${
                    diet === opt.value
                      ? "border-[#7055C7] bg-[#EFEAFF] ring-2 ring-[#A78BFA]/45"
                      : "border-[#E7E1F6] bg-white hover:border-[#A78BFA]"
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-xs font-bold text-[#29243D]">
                    <span className={`h-2.5 w-2.5 rounded-full ${opt.dotColor}`} />
                    {opt.label}
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#6F668E]">{opt.description}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <span className="mb-2.5 block text-xs font-bold text-[#29243D]">Allergens to Avoid</span>
            <div className="flex flex-wrap gap-2">
              {COMMON_ALLERGENS.map((item) => {
                const active = allergens.includes(item.key);
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => toggleAllergen(item.key)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                      active
                        ? "border-[#FF875E] bg-[#FFF0E8] text-[#B94D27]"
                        : "border-[#E7E1F6] bg-[#F7F4FF] text-[#585075] hover:border-[#A78BFA]"
                    }`}
                  >
                    {active ? `No ${item.label}` : item.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="submit"
              disabled={saving}
              className="tg-gradient-btn inline-flex items-center gap-2 rounded-2xl px-6 py-3 text-sm font-bold text-white shadow-[0_10px_22px_-10px_rgba(112,85,199,0.5)] transition hover:opacity-95 disabled:opacity-60"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save preferences
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
