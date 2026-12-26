import { useId } from "react";

interface BrandMarkIconProps {
  size?: number;
  variant?: "light" | "dark";
  className?: string;
}

/**
 * Official Twiggy Genie "Unveiled Dish" brand mark.
 * Sculptural Lavender/Deep Violet bowl paired with a lifted Tangerine cloche lid
 * and a warm Peach Cream reveal arc — unmistakably food discovery & hospitality.
 */
export function BrandMarkIcon({ size = 38, variant = "light", className = "" }: BrandMarkIconProps) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const onDarkBg = variant === "dark";
  const tileId = `tg-tile-${uid}`;
  const lidId = `tg-lid-${uid}`;
  const bowlId = `tg-bowl-${uid}`;

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      className={`shrink-0 ${className}`}
      role="img"
      aria-label="Twiggy Genie logo"
    >
      <defs>
        <linearGradient id={tileId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor={onDarkBg ? "#FFFFFF" : "#29243D"} />
          <stop offset="100%" stopColor={onDarkBg ? "#EFE9FF" : "#3E3266"} />
        </linearGradient>
        <linearGradient id={lidId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#FFA27F" />
          <stop offset="100%" stopColor="#FF7145" />
        </linearGradient>
        <linearGradient id={bowlId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor={onDarkBg ? "#8B6CE8" : "#C4B5FD"} />
          <stop offset="100%" stopColor={onDarkBg ? "#29243D" : "#7055C7"} />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="17" fill={`url(#${tileId})`} />
      <g transform="rotate(-11 32 28)">
        <circle cx="32" cy="14.5" r="3.4" fill={onDarkBg ? "#7055C7" : "#FFF0E8"} />
        <path
          d="M16.5 29.5 C16.5 19.5, 23.4 16.5, 32 16.5 C40.6 16.5, 47.5 19.5, 47.5 29.5 Z"
          fill={`url(#${lidId})`}
        />
        <rect x="14.5" y="28" width="35" height="3.2" rx="1.6" fill="#FF9A76" />
      </g>
      <path
        d="M21 35.5 Q32 31.2 43 35.5"
        fill="none"
        stroke={onDarkBg ? "#FF875E" : "#FFF0E8"}
        strokeWidth="2.2"
        strokeLinecap="round"
        opacity="0.92"
      />
      <path
        d="M14.5 39 H49.5 C49.5 47.8, 42.2 52.5, 32 52.5 C21.8 52.5, 14.5 47.8, 14.5 39 Z"
        fill={`url(#${bowlId})`}
      />
      <rect x="24.5" y="51.2" width="15" height="3" rx="1.5" fill={onDarkBg ? "#7055C7" : "#A78BFA"} />
    </svg>
  );
}

interface BrandLogoProps {
  tone?: "light" | "dark";
  compact?: boolean;
  iconSize?: number;
  subtitle?: string;
}

export function BrandLogo({
  tone = "light",
  compact = false,
  iconSize = 40,
  subtitle = "Taste · Order",
}: BrandLogoProps) {
  const onDarkBg = tone === "dark";
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <BrandMarkIcon size={iconSize} variant={tone} />
      {!compact && (
        <div className="leading-none">
          <div className="flex items-center gap-1">
            <span
              className={`font-display text-[21px] font-extrabold tracking-[-0.04em] ${
                onDarkBg ? "text-white" : "text-[#29243D]"
              }`}
            >
              twiggy
            </span>
            <span
              className="mt-0.5 inline-block h-1.5 w-1.5 rounded-full bg-[#FF875E]"
              aria-hidden="true"
            />
            <span
              className={`font-display text-[21px] font-medium tracking-[-0.03em] ${
                onDarkBg ? "text-[#C4B5FD]" : "text-[#7055C7]"
              }`}
            >
              genie
            </span>
          </div>
          {subtitle && (
            <div
              className={`mt-1 text-[9.5px] font-semibold uppercase tracking-[0.2em] ${
                onDarkBg ? "text-[#FFF0E8]/75" : "text-[#6F668E]"
              }`}
            >
              {subtitle}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
