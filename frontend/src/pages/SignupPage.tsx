import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, Loader2, ShieldCheck } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../lib/api";
import { CITIES, COMMON_ALLERGENS, DIET_OPTIONS } from "../lib/format";
import type { DietType } from "../types/api";

export function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState("500");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const toggleAllergen = (key: string) => {
    setAllergens((prev) => (prev.includes(key) ? prev.filter((a) => a !== key) : [...prev, key]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const parsedBudget = budget.trim() ? Number(budget) : null;
    if (parsedBudget !== null && (!Number.isInteger(parsedBudget) || parsedBudget <= 0)) {
      setError("Default budget must be a positive whole number in rupees.");
      return;
    }

    setSubmitting(true);
    try {
      await signup({
        email: email.trim(),
        password,
        name: name.trim() || undefined,
        city,
        address: address.trim() || `${city} (Default Delivery Address)`,
        diet,
        allergens,
        budget: parsedBudget,
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to create account. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F7F4FF] px-4 py-8 sm:p-10">
      <div className="tg-shadow-float grid w-full max-w-[1040px] overflow-hidden rounded-[28px] border border-[#E7E1F6] bg-white lg:grid-cols-[0.78fr_1.22fr]">
        {/* Left Accent Column */}
        <div className="tg-hero-glow hidden flex-col justify-between p-9 text-white lg:flex">
          <BrandLogo tone="dark" iconSize={40} subtitle="Taste · Discover" />

          <div className="space-y-4">
            <h1 className="font-display text-3xl font-bold leading-tight tracking-[-0.025em]">
              Set your palate once.
              <br />
              <span className="text-[#FF875E]">Order with confidence.</span>
            </h1>
            <p className="text-sm leading-relaxed text-white/75">
              Every restaurant search, menu recommendation, and cart addition respects your diet, allergens,
              and city automatically.
            </p>
            <div className="overflow-hidden rounded-2xl border border-white/15">
              <img
                src="/cuisines/street-food.jpg"
                alt="Freshly plated Indian street food bowls"
                className="h-40 w-full object-cover"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-2xl border border-white/15 bg-white/10 p-3 text-xs text-[#FFF0E8]">
            <ShieldCheck className="h-4 w-4 shrink-0 text-[#A78BFA]" />
            <span>Safety rules enforced on the server, never skipped.</span>
          </div>
        </div>

        {/* Right Form */}
        <div className="p-6 sm:p-10">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <div className="lg:hidden">
              <BrandLogo tone="light" iconSize={36} subtitle="" />
            </div>
            <div className="hidden text-xs font-semibold uppercase tracking-[0.16em] text-[#7055C7] lg:block">
              New Dining Profile
            </div>
            <Link
              to="/login"
              className="text-xs font-bold text-[#7055C7] underline decoration-[#FF875E] underline-offset-4 hover:text-[#29243D]"
            >
              Already a member? Sign in
            </Link>
          </div>

          <h2 className="font-display text-2xl font-bold tracking-[-0.025em] text-[#29243D]">
            Create your account
          </h2>
          <p className="mt-1 text-sm text-[#6F668E]">
            Tell us where you eat and what we should keep off your plate.
          </p>

          {error && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-2.5 text-xs font-medium text-[#B42341]"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div className="grid gap-3.5 sm:grid-cols-2">
              <div>
                <label htmlFor="su-name" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Name
                </label>
                <input
                  id="su-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aarav"
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                />
              </div>

              <div>
                <label htmlFor="su-email" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Email address *
                </label>
                <input
                  id="su-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                />
              </div>

              <div>
                <label htmlFor="su-password" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Password * (min 6)
                </label>
                <input
                  id="su-password"
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                />
              </div>

              <div>
                <label htmlFor="su-city" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Delivery city
                </label>
                <select
                  id="su-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid gap-3.5 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label htmlFor="su-address" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Delivery address
                </label>
                <input
                  id="su-address"
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="12th Main, Indiranagar"
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                />
              </div>

              <div>
                <label htmlFor="su-budget" className="mb-1 block text-xs font-bold text-[#29243D]">
                  Budget (₹)
                </label>
                <input
                  id="su-budget"
                  type="number"
                  min={1}
                  step={1}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  className="w-full rounded-xl border border-[#E7E1F6] bg-[#F7F4FF] px-3.5 py-2.5 text-sm text-[#29243D] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
                />
              </div>
            </div>

            <div>
              <span className="mb-2 block text-xs font-bold text-[#29243D]">Dietary preference</span>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {DIET_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setDiet(opt.value)}
                    className={`rounded-xl border px-3 py-2 text-left transition ${
                      diet === opt.value
                        ? "border-[#7055C7] bg-[#EFEAFF] ring-2 ring-[#A78BFA]/40"
                        : "border-[#E7E1F6] bg-white hover:border-[#A78BFA]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-xs font-bold text-[#29243D]">
                      <span className={`h-2 w-2 rounded-full ${opt.dotColor}`} />
                      {opt.label}
                    </div>
                    <div className="mt-0.5 text-[10px] text-[#6F668E]">{opt.description}</div>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <span className="mb-2 block text-xs font-bold text-[#29243D]">Allergens to avoid</span>
              <div className="flex flex-wrap gap-1.5">
                {COMMON_ALLERGENS.map((item) => {
                  const active = allergens.includes(item.key);
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => toggleAllergen(item.key)}
                      className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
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

            <button
              type="submit"
              disabled={submitting}
              className="tg-gradient-btn mt-1 inline-flex w-full items-center justify-center gap-2 rounded-2xl px-4 py-3.5 text-sm font-bold text-white shadow-[0_12px_24px_-10px_rgba(112,85,199,0.55)] transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Creating profile…
                </>
              ) : (
                <>
                  Enter Twiggy Genie
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
