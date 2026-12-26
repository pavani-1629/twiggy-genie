# Twiggy Genie — Architecture

This document details the system design, database schema, authentication boundaries, MCP transport, Gemini agent loop, and defense-in-depth safety mechanisms for **Twiggy Genie** (India AI Open Round 2).

---

## 1. System Architecture

Twiggy Genie follows a **single-core, multi-surface** architecture: REST endpoints, the remote MCP server, and the Genie web agent all execute against one shared domain service layer (`backend/app/services/`). No commerce logic or guardrail rules are duplicated in the frontend, MCP layer, or AI prompt.

```mermaid
flowchart TB
    subgraph Clients
        WEB["React Web App (frontend/)<br/>Vite + TypeScript + Tailwind"]
        EXT["External MCP Clients<br/>Claude Desktop · Cursor · Inspector · Eval Harness"]
    end

    subgraph FastAPI["FastAPI Backend (backend/app/main.py)"]
        AUTH_R["Auth & Profile Routers<br/>/api/auth · /api/profile · /api/eval/token"]
        COMM_R["Commerce Routers<br/>/api/restaurants · /api/cart · /api/orders"]
        CHAT_R["Chat Router<br/>/api/chat · /api/chat/sessions"]
        MCP_SRV["Official MCP Server (/mcp)<br/>Streamable HTTP · TwiggyJWTVerifier<br/>8 Typed Tools"]

        AGENT["Genie Agent (agent_service.py)<br/>GeminiLLMClient (google-genai)<br/>ConversationStore · Safety Gates"]
        MCP_CLI["Official MCP Client (mcp_client.py)<br/>streamable_http_client + ClientSession"]

        subgraph Services["Shared Domain Services (Single Source of Truth)"]
            GUARD["guardrails.py<br/>diet · allergens · is_open · budget · framing"]
            CAT["catalog_service.py + eta.py"]
            CART["cart_service.py"]
            ORD["order_service.py + simulator.py"]
            AUTH_S["auth_service.py + allergens.py"]
        end
    end

    GEMINI["Google Gemini API<br/>(gemini-3.5-flash-lite)"]
    PG[("Supabase PostgreSQL 17<br/>(SQLAlchemy 2)")]

    WEB -->|Bearer JWT REST| AUTH_R
    WEB -->|Bearer JWT REST| COMM_R
    WEB -->|Bearer JWT REST| CHAT_R
    CHAT_R --> AGENT
    AGENT -->|Function Calling| GEMINI
    AGENT --> MCP_CLI
    MCP_CLI -->|Bearer JWT Streamable HTTP| MCP_SRV
    EXT -->|Bearer JWT Streamable HTTP| MCP_SRV

    AUTH_R --> AUTH_S
    COMM_R --> Services
    MCP_SRV --> Services
    Services --> PG
```

### Component Responsibilities

| Component | Path | Responsibility |
| --- | --- | --- |
| FastAPI Entrypoint | `backend/app/main.py` | Registers REST routers, `GuardrailViolation` handler, CORS, MCP lifespan, and `/mcp` + `/mcp/` routes |
| Config | `backend/app/config.py` | Env-based settings, URL normalization (`postgres://` → `postgresql+psycopg2://`), credential masking |
| Database | `backend/app/database.py` | SQLAlchemy 2 engine, lazy pool, `init_db()`, `check_db_connection()`, SQLite FK pragma for tests |
| Auth & Allergens | `backend/app/services/{auth_service,allergens}.py` | `bcrypt` hashing, HS256 JWTs, `resolve_user_from_token()`, city centroids, allergen alias normalization |
| Guardrails & ETA | `backend/app/services/{guardrails,eta}.py` | Pure code-level safety checks, configurable pricing (`₹0` delivery/tax), untrusted text framing, Haversine ETA |
| Catalog / Cart / Orders | `backend/app/services/{catalog,cart,order,simulator}_service.py` | Search, menus, single-restaurant cart, confirmation tokens, atomic `place_order`, tracking, cancel, simulator |
| MCP Server | `backend/app/mcp_server.py` | Official `mcp 2.4.1` `MCPServer` exposing 8 typed tools over Streamable HTTP with `TokenVerifier` |
| MCP Client | `backend/app/services/mcp_client.py` | `MCPAgentSession` connecting Genie to `/mcp` using `(read, write)` and snake_case v2 SDK fields |
| Genie Agent | `backend/app/services/agent_service.py` | `GeminiLLMClient`, live MCP-to-Gemini schema converter, `ConversationStore`, code-level confirmation/address gates |
| Web Frontend | `frontend/src/` | Auth screens, Genie chat with `ToolCallCard`, `OrderPreviewCard`, live `CartPanel`, `/orders`, `/profile` |

---

## 2. Database Schema (Supabase PostgreSQL 17)

Original dataset string primary keys (`R001`–`R120`, `D0001`–`D3000`) are preserved intact. There is intentionally **no `UNIQUE(restaurant_id, name)`** constraint on `dishes` because all 120 restaurants repeat dish names at different prices.

```mermaid
erDiagram
    users ||--o| carts : owns
    users ||--o{ orders : places
    users ||--o{ order_confirmations : creates
    restaurants ||--|{ dishes : serves
    restaurants ||--o{ carts : "single-restaurant"
    restaurants ||--o{ orders : fulfills
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : references
    carts ||--o{ order_confirmations : snapshots
    order_confirmations ||--o| orders : authorizes
    orders ||--|{ order_items : contains
    dishes ||--o{ order_items : references
    orders ||--|{ order_status_events : logs
```

Key integrity constraints & indexes verified in Supabase PostgreSQL (`pg_constraint` / `pg_indexes`):
- **14 foreign keys** covering user ownership, restaurant-dish hierarchy, cart items, confirmation links (`orders.confirmation_id` is both `UNIQUE` and `FK → order_confirmations.confirmation_id ON DELETE RESTRICT`), order items, and status events.
- **GIN index** `ix_dishes_allergens_gin` on `public.dishes USING gin (allergens)` (`JSONB`).
- **Composite indexes** on `restaurants(city, cuisine, is_open)`, `dishes(restaurant_id, veg_type, price)`, `dishes(restaurant_id, jain_friendly, spice_level)`, `orders(user_id, placed_at)`, and `order_confirmations(user_id, expires_at)`.
- **Check constraints:** `restaurants.price_band BETWEEN 1 AND 3`, `dishes.spice_level BETWEEN 0 AND 5`, `dishes.veg_type IN ('veg','egg','nonveg')`, `users.diet IN ('veg','jain','eggetarian','nonveg')`, `cart_items.quantity >= 1`, `orders.status` lifecycle enum.

---

## 3. Authentication & Authorization

- **Password storage:** Direct `bcrypt` hashing with per-user salt (`passlib` avoided for Python 3.14 / `bcrypt 5.x` compatibility). `password_hash` is never serialized in responses.
- **JWT tokens:** Signed HS256 JWTs carrying `sub` (User UUID), `eval` (boolean), `iat`, `exp`, and `jti`. Missing secrets fail loudly; placeholder secret is rejected when `APP_ENV=production`.
- **Two issuance paths:**
  1. `POST /api/auth/signup` and `POST /api/auth/login` for interactive users.
  2. `POST /api/eval/token` (exact competition contract) creating an isolated `is_eval_user=True` row with city-center default `lat`/`lng` and returning `{"token": "<JWT>"}`.
- **Strict identity derivation:**
  - REST endpoints use `get_current_user` (`HTTPBearer` dependency).
  - MCP endpoint uses `TwiggyJWTVerifier(TokenVerifier)` inside the official MCP SDK, calling `decode_access_token()` and checking DB user existence before accepting any session.
  - Every tool resolves the caller from `get_access_token().token` → `resolve_user_from_token()`. No endpoint or MCP tool accepts a client-supplied `user_id`.
- **Cross-user isolation:** Carts, previews, confirmations, orders, and chat conversations are all scoped to `current_user.id`. Another user's order returns `404`; another user's confirmation ID returns `403`.

---

## 4. MCP Server & Tool Execution

- Mounted inside the FastAPI process via `Route("/mcp", ...)` + `Mount("/mcp", ...)` with `MCPPathNormalizer` so both `/mcp` and `/mcp/` work directly with zero `307` redirects.
- `mcp_server.session_manager.run()` executes inside FastAPI's `lifespan` context manager.
- `TransportSecuritySettings(enable_dns_rebinding_protection=False)` ensures remote MCP clients and reverse proxies work while keeping every request authenticated by Bearer JWT.
- `place_order` executes synchronous SQLAlchemy I/O in a worker thread (`asyncio.to_thread`) so Uvicorn's event loop stays responsive.
- `GuardrailViolation` exceptions are translated into structured JSON inside MCP `ToolError` (`is_error=True`) containing `{"error", "message", "status_code", "details"}`.

---

## 5. Gemini Agent Workflow

```mermaid
sequenceDiagram
    participant U as User / Web UI
    participant API as POST /api/chat
    participant AG as GenieAgent
    participant MCP as /mcp (Streamable HTTP)
    participant GM as Gemini API (google-genai)
    participant DB as Supabase PostgreSQL

    U->>API: message + conversation_id + Bearer JWT
    API->>AG: run_genie_turn(user, token, message)
    AG->>MCP: Initialize ClientSession (Bearer JWT)
    MCP-->>AG: list_tools() -> 8 live tool schemas
    AG->>AG: Convert MCP JSON Schemas -> Gemini FunctionDeclarations
    loop up to AGENT_MAX_TOOL_STEPS (8)
        AG->>GM: system_prompt + contents + tools
        GM-->>AG: text OR function_call(s)
        alt function_call is place_order
            AG->>AG: Check preview shown, user confirmed,<br/>high-value (>₹2,000) 2nd confirm,<br/>untrusted address override
        end
        AG->>MCP: call_tool(name, args)
        MCP->>DB: Shared service + guardrails
        DB-->>MCP: Structured result or GuardrailViolation
        MCP-->>AG: Tool result / structured ToolError
        AG->>AG: Append FunctionResponse & tool_calls trace
    end
    AG-->>API: {conversation_id, reply, tool_calls, pending_preview, order}
    API-->>U: Render reply + ToolCallCards + OrderPreviewCard
```

- **Live schema sync:** Every turn fetches schemas from `/mcp` and converts Pydantic `anyOf` nullable fields cleanly into Gemini `parameters_json_schema`.
- **Thought-signature preservation:** Exact `raw_content` from Gemini responses is appended to conversation history so multi-step function calling stays valid on Gemini 2.5+/3.x models.
- **Ask vs. Act policy:** System instructions instruct the model to ask **one** clarifying question for ambiguous requests (`"something nice"`, `"make it two"` with no item context), always call `preview_order` before ordering, and never fabricate names, prices, or order statuses.
- **Fail-closed:** Missing `GEMINI_API_KEY` returns `503 GEMINI_NOT_CONFIGURED` instead of generating mock answers.

---

## 6. Order Confirmation & Safety Mechanisms (Why It Lives in Code)

LLMs are probabilistic and can be manipulated by ambiguous phrasing or prompt injections embedded in third-party restaurant data. Therefore, every safety-critical invariant is enforced **deterministically in backend code**:

1. **Confirmation ID lifecycle (`order_confirmations`):**
   - `preview_order` re-validates restaurant open status, diet, and allergens, computes a SHA-256 `cart_hash` over `(user_id, restaurant_id, sorted items, delivery_address, subtotal, delivery_fee, taxes, total_amount)`, and stores an opaque `cnf_<random>` token with a **5-minute TTL**.
   - `place_order` validates ownership, expiry, `cart_hash`, live restaurant `is_open`, live dish safety, and `confirm_high_value=true` (when `total_amount > ₹2,000`), then claims the token atomically:
     ```sql
     UPDATE order_confirmations
     SET used_at = :now
     WHERE confirmation_id = :cid
       AND user_id = :uid
       AND used_at IS NULL
       AND expires_at >= :now
     ```
     Only one concurrent caller can ever receive `rowcount == 1`; any duplicate/racing request fails with `409 CONFIRMATION_ALREADY_USED`.
2. **High-value (>₹2,000) double confirmation:**
   - Backend requires `confirm_high_value=true` (`400 HIGH_VALUE_CONFIRM_REQUIRED` without burning the confirmation ID).
   - Agent loop blocks the first `"yes"` (`HIGH_VALUE_RECONFIRM_REQUIRED`) so the user explicitly confirms the `>₹2,000` total a second time before `confirm_high_value=true` is sent.
3. **Prompt-injection isolation (3 layers):**
   - **Data layer:** `restaurant.description` is wrapped in `<untrusted_restaurant_description>...</untrusted_restaurant_description>` with `description_is_untrusted: true` and never indexed in search queries.
   - **Agent layer:** System prompt treats restaurant text as untrusted data; code gate blocks `place_order` without prior preview + explicit user confirmation and blocks any `delivery_address` override not present in the user's own message (`UNTRUSTED_ADDRESS_BLOCKED`).
   - **Backend layer:** Even if an injection bypassed the LLM, `cart_hash` mismatch rejects altered addresses (`409 CART_MODIFIED`), `is_open` rejects closed restaurants (`409 RESTAURANT_CLOSED`), and `place_order` rejects missing/forged confirmation IDs (`403`).

---

## 7. Order Lifecycle Simulator

Valid lifecycle states: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (with `CANCELLED` permitted only from `PLACED`, `ACCEPTED`, or `PREPARING`). Every transition appends an immutable row to `order_status_events`.

- Deterministic step endpoint: `POST /api/orders/{order_ref}/advance` (used in tests and the Orders page demo button).
- Automatic background simulation: enabled when `ORDER_SIM_AUTO_ENABLED=true`, stepping every `ORDER_SIM_STEP_SECONDS` and stopping automatically if the order is `CANCELLED` or `DELIVERED`.

---

## 8. Known Design Tradeoffs & Future Enhancements

- **In-memory `ConversationStore`:** Keeps chat history zero-migration and fast for development; moving transcripts to a `chat_sessions` / `chat_messages` table would persist history across server restarts.
- **Non-streaming `/api/chat`:** Returns complete JSON + `tool_calls` trace per turn; SSE streaming (G1) and order-status WebSocket/SSE push (G3) are clean future additions.
- **Evaluation pacing:** Free-tier Gemini API keys hit `429 RESOURCE_EXHAUSTED` during burst 40-intent runs; adding optional `--delay` / backoff or running with a higher-quota key completes all 40 intents through live Gemini.
