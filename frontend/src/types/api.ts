export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface UserProfile {
  id: string;
  email: string | null;
  name: string | null;
  city: string | null;
  address: string | null;
  lat: number | null;
  lng: number | null;
  diet: DietType;
  allergens: string[];
  budget: number | null;
  is_eval_user: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthResponse {
  token: string;
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface BudgetStatus {
  budget_limit: number | null;
  within_budget: boolean | null;
  over_by: number;
}

export interface CartRestaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  is_open: boolean;
  open_hours: string;
}

export interface CartItem {
  dish_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  quantity: number;
  unit_price: number;
  line_total: number;
  prep_minutes: number;
  safe_for_user: boolean;
  conflict_reasons: string[];
}

export interface CartResponse {
  cart_id: string | null;
  restaurant: CartRestaurant | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  eta_minutes: number | null;
  distance_km: number | null;
  requires_high_value_confirm: boolean;
  budget_status: BudgetStatus;
  has_safety_conflicts: boolean;
}

export interface ToolCallTrace {
  tool: string;
  arguments: Record<string, unknown>;
  ok: boolean;
  summary: string;
  error_code: string | null;
  duration_ms: number;
}

export interface OrderPreviewItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  expires_in_seconds: number;
  restaurant: {
    id: string;
    name: string;
    city: string;
  };
  items: OrderPreviewItem[];
  delivery_address: string;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  eta_minutes: number | null;
  distance_km: number | null;
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
  budget_status: BudgetStatus;
}

export interface OrderStatusEvent {
  from_status: string | null;
  to_status: string;
  note: string | null;
  occurred_at: string;
}

export interface OrderRecord {
  id: string;
  order_number: string;
  restaurant: {
    id: string;
    name?: string;
    city?: string;
    cuisine?: string;
  };
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  cancellable: boolean;
  delivery_address: string | null;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  eta_minutes: number | null;
  placed_at: string;
  updated_at: string;
  items: OrderPreviewItem[];
  status_history: OrderStatusEvent[];
}

export interface ChatResponse {
  conversation_id: string;
  reply: string;
  tool_calls: ToolCallTrace[];
  pending_preview: OrderPreview | null;
  order: OrderRecord | null;
  model: string;
  usage: {
    prompt_tokens: number;
    candidates_tokens: number;
    total_tokens: number;
  } | null;
}

export interface ChatSessionSummary {
  conversation_id: string;
  message_count: number;
  has_pending_preview: boolean;
  last_order_ref: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatTranscriptMessage {
  role: "user" | "assistant";
  text: string;
  tool_calls?: ToolCallTrace[];
  timestamp: string;
}

export interface ChatSessionDetail {
  conversation_id: string;
  messages: ChatTranscriptMessage[];
  pending_preview: OrderPreview | null;
  last_order_ref: string | null;
  created_at: string;
  updated_at: string;
}

export interface SampleSafeDish {
  id: string;
  name: string;
  price: number;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  prep_minutes: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description_untrusted: string;
  description_is_untrusted: boolean;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  eta_minutes: number;
  safe_dish_count: number;
  min_dish_price: number;
  max_dish_price: number;
  sample_safe_dishes?: SampleSafeDish[];
}

export interface MenuDish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  safe_for_user: boolean;
  conflict_reasons: string[];
}

export interface RestaurantMenuResponse {
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    description_untrusted: string;
    description_is_untrusted: boolean;
    rating: number;
    open_hours: string;
    is_open: boolean;
    price_band: number;
    distance_km: number | null;
    eta_minutes: number;
  };
  untrusted_data_notice: string;
  total_dishes: number;
  safe_dishes: number;
  dishes: MenuDish[];
}
