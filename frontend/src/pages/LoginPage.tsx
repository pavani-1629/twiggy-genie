import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, Clock, Loader2, ShieldCheck, Star } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../lib/api";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F7F4FF] p-4 sm:p-8">
      <div className="tg-shadow-float grid w-full max-w-[1040px] overflow-hidden rounded-[28px] border border-[#E7E1F6] bg-white lg:grid-cols-[1.08fr_0.92fr]">
        {/* Editorial Midnight Plum Showcase Panel */}
        <div className="tg-hero-glow relative hidden flex-col justify-between overflow-hidden p-10 text-white lg:flex">
          <BrandLogo tone="dark" iconSize={42} subtitle="Taste · Discover · Order" />

          <div className="my-8 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3.5 py-1 text-[11px] font-semibold tracking-wide text-[#FFF0E8] backdrop-blur">
              6 Cities · 120 Kitchens · 3,000 Dishes
            </div>

            <h1 className="font-display text-[40px] font-bold leading-[1.08] tracking-[-0.03em]">
              Crave it.
              <br />
              Say it.{" "}
              <span className="bg-gradient-to-r from-[#C4B5FD] to-[#FF875E] bg-clip-text text-transparent">
                Unveil it.
              </span>
            </h1>

            <p className="max-w-sm text-sm leading-relaxed text-white/75">
              A calmer, smarter way to discover local kitchens, guard your allergens, and order effortlessly
              through conversation or menu browse.
            </p>

            {/* Editorial photo strip */}
            <div className="grid grid-cols-3 gap-2.5 pt-2">
              <div className="group relative overflow-hidden rounded-2xl border border-white/15">
                <img
                  src="/cuisines/south-indian.jpg"
                  alt="Crisp South Indian masala dosa"
                  className="h-24 w-full object-cover transition duration-500 group-hover:scale-105"
                />
                <span className="absolute bottom-1.5 left-1.5 rounded-full bg-[#29243D]/80 px-2 py-0.5 text-[9.5px] font-semibold text-white backdrop-blur">
                  South Indian
                </span>
              </div>
              <div className="group relative overflow-hidden rounded-2xl border border-white/15">
                <img
                  src="/cuisines/biryani.jpg"
                  alt="Saffron Indian biryani bowl"
                  className="h-24 w-full object-cover transition duration-500 group-hover:scale-105"
                />
                <span className="absolute bottom-1.5 left-1.5 rounded-full bg-[#29243D]/80 px-2 py-0.5 text-[9.5px] font-semibold text-white backdrop-blur">
                  Biryani
                </span>
              </div>
              <div className="group relative overflow-hidden rounded-2xl border border-white/15">
                <img
                  src="/cuisines/desserts.jpg"
                  alt="Artisanal plated desserts"
                  className="h-24 w-full object-cover transition duration-500 group-hover:scale-105"
                />
                <span className="absolute bottom-1.5 left-1.5 rounded-full bg-[#29243D]/80 px-2 py-0.5 text-[9.5px] font-semibold text-white backdrop-blur">
                  Desserts
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-[11px] font-medium text-white/80">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-[#A78BFA]" />
              Allergen guardrails
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Star className="h-3.5 w-3.5 text-[#FF875E]" />
              Live MCP menus
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5 text-[#FFF0E8]" />
              Order tracking
            </span>
          </div>
        </div>

        {/* Auth Form Panel */}
        <div className="flex flex-col justify-center p-7 sm:p-11">
          <div className="mb-7 lg:hidden">
            <BrandLogo tone="light" iconSize={38} subtitle="Taste · Discover" />
          </div>

          <h2 className="font-display text-[28px] font-bold tracking-[-0.025em] text-[#29243D]">
            Welcome back
          </h2>
          <p className="mt-1.5 text-sm text-[#6F668E]">
            Sign in to jump back into your dining desk, saved preferences, and orders.
          </p>

          {error && (
            <div
              role="alert"
              className="mt-5 flex items-start gap-2 rounded-2xl border border-[#F8C6D0] bg-[#FEF0F2] px-3.5 py-3 text-xs font-medium text-[#B42341]"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-7 space-y-4">
            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] transition placeholder:text-[#968CB5] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-xs font-bold text-[#29243D]">
                Password
              </label>
              <input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="w-full rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] px-4 py-3 text-sm text-[#29243D] transition placeholder:text-[#968CB5] focus:border-[#7055C7] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#A78BFA]/20"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="tg-gradient-btn mt-2 inline-flex w-full items-center justify-center gap-2 rounded-2xl px-4 py-3.5 text-sm font-bold text-white shadow-[0_12px_24px_-10px_rgba(112,85,199,0.55)] transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Signing in…
                </>
              ) : (
                <>
                  Sign in
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <p className="mt-7 text-center text-xs text-[#6F668E]">
            New to Twiggy Genie?{" "}
            <Link
              to="/signup"
              className="font-bold text-[#7055C7] underline decoration-[#FF875E] underline-offset-4 hover:text-[#29243D]"
            >
              Create your dining profile
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
