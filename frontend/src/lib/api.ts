import type {
  AuthResponse,
  CartResponse,
  ChatResponse,
  ChatSessionDetail,
  ChatSessionSummary,
  DietType,
  OrderRecord,
  RestaurantMenuResponse,
  RestaurantSummary,
  UserProfile,
} from "../types/api";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const TOKEN_STORAGE_KEY = "twiggy_genie_token";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, unknown>;

  constructor(status: number, message: string, code = "API_ERROR", details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota errors
  }
}

async function request<T>(path: string, options: RequestInit = {}, auth = true): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };

  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, "Unable to reach the Twiggy Genie backend. Make sure FastAPI is running.", "NETWORK_ERROR");
  }

  let payload: unknown = null;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    payload = await response.json();
  } else {
    const text = await response.text();
    payload = text ? { detail: text } : null;
  }

  if (!response.ok) {
    const body = (payload ?? {}) as Record<string, unknown>;
    const detail = body.detail;
    let message = `Request failed (${response.status}).`;
    let code = typeof body.error === "string" ? body.error : "API_ERROR";

    if (typeof detail === "string") {
      message = detail;
    } else if (detail && typeof detail === "object") {
      const dObj = detail as Record<string, unknown>;
      if (typeof dObj.message === "string") message = dObj.message;
      if (typeof dObj.error === "string") code = dObj.error;
    } else if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as Record<string, unknown>;
      if (typeof first.msg === "string") message = first.msg;
    }

    throw new ApiError(
      response.status,
      message,
      code,
      typeof body.details === "object" && body.details ? (body.details as Record<string, unknown>) : undefined
    );
  }

  return payload as T;
}

export const api = {
  // Auth
  signup(data: {
    email: string;
    password: string;
    name?: string;
    city?: string;
    address?: string;
    diet: DietType;
    allergens: string[];
    budget?: number | null;
  }): Promise<AuthResponse> {
    return request<AuthResponse>("/api/auth/signup", { method: "POST", body: JSON.stringify(data) }, false);
  },

  login(email: string, password: string): Promise<AuthResponse> {
    return request<AuthResponse>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }, false);
  },

  // Profile
  getProfile(): Promise<UserProfile> {
    return request<UserProfile>("/api/profile");
  },

  updateProfile(data: {
    name?: string | null;
    city?: string | null;
    address?: string | null;
    diet?: DietType;
    allergens?: string[];
    budget?: number | null;
  }): Promise<UserProfile> {
    return request<UserProfile>("/api/profile", { method: "PATCH", body: JSON.stringify(data) });
  },

  // Chat (Gemini + real /mcp)
  sendChat(message: string, conversation_id?: string | null): Promise<ChatResponse> {
    return request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        conversation_id: conversation_id ?? null,
      }),
    });
  },

  listChatSessions(): Promise<{ total: number; sessions: ChatSessionSummary[] }> {
    return request("/api/chat/sessions");
  },

  getChatSession(conversationId: string): Promise<ChatSessionDetail> {
    return request(`/api/chat/sessions/${encodeURIComponent(conversationId)}`);
  },

  deleteChatSession(conversationId: string): Promise<{ deleted: boolean }> {
    return request(`/api/chat/sessions/${encodeURIComponent(conversationId)}`, { method: "DELETE" });
  },

  // Cart (live synced panel)
  getCart(): Promise<CartResponse> {
    return request<CartResponse>("/api/cart");
  },

  addCartItem(dish_id: string, quantity = 1, replace_cart = false): Promise<CartResponse> {
    return request<CartResponse>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    });
  },

  updateCartItem(dish_id: string, quantity: number): Promise<CartResponse> {
    return request<CartResponse>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
  },

  removeCartItem(dish_id: string): Promise<CartResponse> {
    return request<CartResponse>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: "DELETE" });
  },

  clearCart(): Promise<CartResponse> {
    return request<CartResponse>("/api/cart", { method: "DELETE" });
  },

  // Restaurants (quick discovery view)
  searchRestaurants(params: Record<string, string | number | boolean | undefined> = {}): Promise<{
    city: string | null;
    total: number;
    restaurants: RestaurantSummary[];
  }> {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/api/restaurants${suffix}`);
  },

  getRestaurantMenu(
    restaurantId: string,
    params: Record<string, string | number | boolean | undefined> = {}
  ): Promise<RestaurantMenuResponse> {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<RestaurantMenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu${suffix}`);
  },

  // Orders & Tracking
  listOrders(limit = 30): Promise<{ total: number; orders: OrderRecord[] }> {
    return request(`/api/orders?limit=${limit}`);
  },

  getOrder(orderRef: string): Promise<OrderRecord> {
    return request<OrderRecord>(`/api/orders/${encodeURIComponent(orderRef)}`);
  },

  cancelOrder(orderRef: string, reason?: string): Promise<OrderRecord> {
    return request<OrderRecord>(`/api/orders/${encodeURIComponent(orderRef)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason ?? "Cancelled by user from Twiggy Genie web app." }),
    });
  },

  advanceOrder(orderRef: string): Promise<OrderRecord> {
    return request<OrderRecord>(`/api/orders/${encodeURIComponent(orderRef)}/advance`, {
      method: "POST",
      body: JSON.stringify({ note: "Demo simulator step triggered from tracking view." }),
    });
  },
};
