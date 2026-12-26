import type { DietType } from "../types/api";

export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] as const;

export const COMMON_ALLERGENS = [
  { key: "peanut", label: "Peanut" },
  { key: "dairy", label: "Dairy" },
  { key: "gluten", label: "Gluten" },
  { key: "soy", label: "Soy" },
  { key: "tree_nut", label: "Tree Nut" },
  { key: "egg", label: "Egg" },
  { key: "shellfish", label: "Shellfish" },
] as const;

export const DIET_OPTIONS: {
  value: DietType;
  label: string;
  description: string;
  badgeClass: string;
  dotColor: string;
}[] = [
  {
    value: "veg",
    label: "Vegetarian",
    description: "Veg dishes only",
    badgeClass: "bg-[#EAF7F2] text-[#1A6B52] border-[#BEE5D6]",
    dotColor: "bg-[#1A8A65]",
  },
  {
    value: "jain",
    label: "Jain",
    description: "Veg & Jain-friendly only",
    badgeClass: "bg-[#EFEAFF] text-[#5B40B0] border-[#D6CBFA]",
    dotColor: "bg-[#7055C7]",
  },
  {
    value: "eggetarian",
    label: "Eggetarian",
    description: "Veg & egg dishes",
    badgeClass: "bg-[#FFF5E2] text-[#8E5D14] border-[#F4DFB0]",
    dotColor: "bg-[#E09B2D]",
  },
  {
    value: "nonveg",
    label: "Non-Veg",
    description: "All dish categories",
    badgeClass: "bg-[#FFF0E8] text-[#B94D27] border-[#FFD3BE]",
    dotColor: "bg-[#FF875E]",
  },
];

export function formatINR(amount: number): string {
  return `₹${Math.round(amount).toLocaleString("en-IN")}`;
}

export function formatPriceBand(band: number): string {
  return "₹".repeat(Math.max(1, Math.min(3, band)));
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function getDietMeta(diet: string) {
  return DIET_OPTIONS.find((d) => d.value === diet) ?? DIET_OPTIONS[0];
}

export const ORDER_STATUS_STEPS = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "On the way" },
  { key: "DELIVERED", label: "Delivered" },
] as const;

export function getOrderStatusBadge(status: string): string {
  switch (status) {
    case "DELIVERED":
      return "bg-[#EAF7F2] text-[#1A6B52] border-[#BEE5D6]";
    case "OUT_FOR_DELIVERY":
      return "bg-[#29243D] text-white border-[#29243D]";
    case "PREPARING":
      return "bg-[#FFF0E8] text-[#B94D27] border-[#FFD3BE]";
    case "ACCEPTED":
      return "bg-[#EFEAFF] text-[#5B40B0] border-[#D6CBFA]";
    case "CANCELLED":
      return "bg-[#FEF0F2] text-[#B42341] border-[#F8C6D0]";
    default:
      return "bg-[#EFEAFF] text-[#29243D] border-[#D6CBFA]";
  }
}
