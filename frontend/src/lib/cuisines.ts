export const CUISINE_LIST = [
  "All",
  "North Indian",
  "South Indian",
  "Biryani",
  "Chinese",
  "Street Food",
  "Healthy",
  "Seafood",
  "Desserts",
] as const;

const CUISINE_IMAGES: Record<string, string> = {
  Biryani: "/cuisines/biryani.jpg",
  Chinese: "/cuisines/chinese.jpg",
  Desserts: "/cuisines/desserts.jpg",
  Healthy: "/cuisines/healthy.jpg",
  "North Indian": "/cuisines/north-indian.jpg",
  Seafood: "/cuisines/seafood.jpg",
  "South Indian": "/cuisines/south-indian.jpg",
  "Street Food": "/cuisines/street-food.jpg",
};

const CUISINE_TAG_COLORS: Record<string, string> = {
  Biryani: "bg-[#FFF0E8] text-[#B94D27] border-[#FFD3BE]",
  Chinese: "bg-[#EFEAFF] text-[#5B40B0] border-[#D8CEFF]",
  Desserts: "bg-[#FCECF4] text-[#9E356B] border-[#F5CBE0]",
  Healthy: "bg-[#EAF7F2] text-[#1A6B52] border-[#BEE5D6]",
  "North Indian": "bg-[#FFF0E8] text-[#A84723] border-[#FFD3BE]",
  Seafood: "bg-[#EAF3FF] text-[#285A9E] border-[#C6DDFC]",
  "South Indian": "bg-[#FFF5E2] text-[#8E5D14] border-[#F4DFB0]",
  "Street Food": "bg-[#EFEAFF] text-[#7055C7] border-[#D4C8FA]",
};

export function getCuisineImage(cuisine: string): string {
  return CUISINE_IMAGES[cuisine] ?? "/cuisines/biryani.jpg";
}

export function getCuisineTagClass(cuisine: string): string {
  return CUISINE_TAG_COLORS[cuisine] ?? "bg-[#EFEAFF] text-[#5B40B0] border-[#D8CEFF]";
}
