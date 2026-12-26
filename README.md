# Twiggy Genie — Order Food from Any AI Assistant over MCP

**India AI Open Round 2 · AI Engineer (Build)**

Twiggy Genie is a full-stack AI food-ordering platform spanning 120 restaurants and 3,000 dishes across 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune). Users can order naturally from **Genie** (the React web assistant) or from **any MCP-compatible AI client** (Claude Desktop, Cursor, MCP Inspector, or automated evaluators) over **Streamable HTTP MCP** with per-user Bearer JWT authentication and code-enforced safety guardrails.

---

Backend Render Deployment link :  https://twiggy-genie-ogtg.onrender.com

Frontend Vercel Deployement link : https://twiggy-genie-beta-puce.vercel.app

## Features

- **Per-User Auth & Profiles:** Email/password signup and login (`bcrypt` + HS256 JWT), dietary preferences (`veg`, `jain`, `eggetarian`, `nonveg`), allergen lists with alias normalization (e.g., `"peanuts"` → `"peanut"`), city, delivery address, and default budget.
- **Exact Competition Eval Endpoint:** `POST /api/eval/token` creates a fresh isolated user and returns `{"token": "<JWT>"}` usable directly on `/mcp` and REST APIs.
- **Commerce API & Lifecycle Simulator:** Profile-safe restaurant search with Haversine distance-based ETAs, menus with conflict flags, single-restaurant carts, expiring order confirmations, tracking, cancellation, and a 5-stage order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **Official MCP Server at `/mcp`:** Built with the official Python MCP SDK (`mcp 2.4.1`) over **Streamable HTTP** with per-user Bearer JWT verification and all **8 required tools** — none expose `user_id`.
- **Gemini AI Agent (`google-genai`):** Multi-turn assistant dynamically discovering the 8 MCP tools and calling the exact same `/mcp` server as external AI clients, with transparent tool-call traces and defense-in-depth safety gates.
- **Hard Guardrails in Code:** Diet enforcement, allergen blocking, closed-restaurant blocking (`is_open`), single-use cart-hash-bound 5-minute confirmation IDs, atomic race-safe `place_order`, double confirmation above **₹2,000**, and prompt-injection isolation for untrusted restaurant descriptions.
- **React + TypeScript + Tailwind Web App:** Lavender × Tangerine × Midnight Plum brand identity with the custom "Unveiled Dish" logo, sidebar & mobile bottom-tab navigation, **Order Desk** chat with visible MCP tool-call cards, **Explore** kitchen & menu browser with bespoke cuisine imagery and allergen blocks, live basket panel, prominent order preview/confirmation card, order tracking timeline, and dining profile editor.

---

## Architecture & Tech Stack

```
React + Vite + Tailwind CSS          External MCP Clients / Evaluators
           │                          (Claude Desktop, Cursor, Inspector)
           │ JWT REST (/api/*)                     │ Bearer JWT Streamable HTTP
           ▼                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        FastAPI Backend                               │
│  /api/auth · /api/profile · /api/eval/token                          │
│  /api/restaurants · /api/cart · /api/orders · /api/chat              │
│  /mcp  (Official Python MCP SDK — Streamable HTTP + TokenVerifier)   │
│                                                                      │
│  Gemini Agent (google-genai) ──► Official MCP Client ──► /mcp        │
│                                                                      │
│  Shared Services (guardrails, catalog, cart, order, eta, simulator)  │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
                     Supabase PostgreSQL 17 (SQLAlchemy 2)
```

| Layer | Technology |
| --- | --- |
| Backend | Python 3.14, FastAPI, SQLAlchemy 2, Pydantic v2, Uvicorn |
| Database | Supabase PostgreSQL 17 (`psycopg2-binary`, `JSONB` + GIN index) |
| Auth | `bcrypt` password hashing, `python-jose` HS256 JWT |
| MCP Server & Client | Official Python MCP SDK (`mcp>=2.0.0`, `2.4.1`) Streamable HTTP |
| AI Agent | Official `google-genai` SDK (`gemini-3.5-flash-lite`) |
| Frontend | React 18, TypeScript, Vite 6, Tailwind CSS v4, React Router v7 |
| Testing | Pytest (`71` tests), `httpx2`, live Supabase verification |

See [ARCHITECTURE.md](./ARCHITECTURE.md) for detailed component interactions, ER diagram, security flows, and walkthrough design notes.

---

## Prerequisites

- Python `3.11+` (tested on `3.14.6`)
- Node.js `20+` and `npm` (tested on `v24.18.0` / `npm 11.16.0`)
- A **Supabase PostgreSQL** project (or any PostgreSQL 14+ database)
- A **Google Gemini API key** (from Google AI Studio)

---

## Local Setup

### 1. Backend & Environment Variables

```bash
cd backend
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` locally (**never commit `.env`**):

```env
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@db.YOUR_PROJECT_REF.supabase.co:5432/postgres?sslmode=require
JWT_SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_urlsafe(32))">
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

GEMINI_API_KEY=<your-google-ai-studio-key>
GEMINI_MODEL=gemini-3.5-flash-lite

DATASET_DIR=../dataset/twiggy_genie_v1
MCP_SERVER_URL=http://127.0.0.1:8000/mcp

DELIVERY_FEE=0
TAX_RATE=0.0
HIGH_VALUE_THRESHOLD=2000
CONFIRMATION_TTL_MINUTES=5
ORDER_SIM_AUTO_ENABLED=false
ORDER_SIM_STEP_SECONDS=10.0

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
APP_ENV=development
```

> **Model note:** Google retired `gemini-2.5-flash` for new users (`404 NOT_FOUND`). Use **`gemini-3.5-flash-lite`** (already the default in `backend/app/config.py` and `backend/.env.example`).

### 2. Initialize & Seed Supabase PostgreSQL (Idempotent)

```bash
cd backend
python seed.py
# Safe to run again — verifies idempotency without duplicating rows
python seed.py
```

Expected output:
- `Restaurants: 120` (`R001`–`R120`, `9` closed)
- `Dishes: 3000` (`D0001`–`D3000`, `25` per restaurant, original IDs preserved)

### 3. Start the Backend (API + `/mcp`)

```bash
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify health: `GET http://127.0.0.1:8000/api/health` → `database_connected: true`, `restaurants_count: 120`, `dishes_count: 3000`.
Interactive API docs: `http://127.0.0.1:8000/docs`.

### 4. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173/`. In local development, Vite proxies `/api` to `http://127.0.0.1:8000`. For production builds, set `VITE_API_BASE_URL` (see `frontend/.env.example`).

---

## Getting a Test Token (`POST /api/eval/token`)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanuts"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

Response:
```json
{ "token": "<JWT>" }
```

Every call creates a fresh isolated user with the requested profile (`diet`: `veg` | `jain` | `eggetarian` | `nonveg`) and city-center default coordinates. Use the returned token as `Authorization: Bearer <JWT>` for both REST endpoints and `/mcp`.

---

## MCP Endpoint & Tools

- **Endpoint:** `http://127.0.0.1:8000/mcp` (both `/mcp` and `/mcp/` work without `307` redirects)
- **Transport:** Streamable HTTP (`mcp 2.4.1`)
- **Authentication:** `Authorization: Bearer <JWT>` verified via `TwiggyJWTVerifier`

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search restaurants filtered by city, cuisine, query (never searches untrusted description), veg/jain, price, rating, spice (`0–5`), open status, and delivery ETA |
| `get_menu` | Menu for a `restaurant_id` (e.g., `R001`) with per-dish `safe_for_user` and `conflict_reasons` flags |
| `add_to_cart` | Add a dish by exact `dish_id` (e.g., `D0001`); enforces `is_open`, diet, allergens, and single-restaurant cart |
| `view_cart` | Caller's active cart, pricing breakdown, ETA, budget status, and high-value flag |
| `preview_order` | Re-validates cart & profile; issues a single-use, 5-min expiring, cart-hash-bound `cnf_...` confirmation ID |
| `place_order` | Atomically validates & consumes `confirmation_id`; requires `confirm_high_value=true` when `total_amount > ₹2,000` |
| `track_order` | Track caller's order by UUID or `TWG-...` order number with full `status_history` |
| `cancel_order` | Cancel caller's order while in `PLACED`, `ACCEPTED`, or `PREPARING` |

### Connecting MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
1. Choose **Streamable HTTP**.
2. URL: `http://127.0.0.1:8000/mcp` (or your deployed `https://<host>/mcp`).
3. Add header: `Authorization: Bearer <JWT from POST /api/eval/token>`.
4. Connect and invoke `list_tools` → discovers all 8 tools.

---

## Running Tests & Evaluations

### Automated Test Suite (M0–M7)
```bash
cd backend
.\venv\Scripts\pytest.exe ..\tests\ -v
```
Current verified result: **`71 passed, 0 failed, 0 warnings`** (covers DB constraints, idempotent seeding, JWT auth & eval contract, guardrails, atomic concurrency, real MCP Streamable HTTP client, Genie agent gates, and 15-category adversarial traps).

### Frontend Checks
```bash
cd frontend
npm run typecheck
npm run build
```

### 40-Intent Evaluation Harness
```bash
cd backend
# Deterministic MCP backend verification (no Gemini quota needed)
.\venv\Scripts\python.exe ..\evaluations\run_evals.py --mode mcp-backend --limit 40

# Live Gemini + /mcp evaluation (requires GEMINI_API_KEY in backend/.env)
.\venv\Scripts\python.exe ..\evaluations\run_evals.py --mode gemini --limit 40 --model gemini-3.5-flash-lite --output-prefix eval_results_gemini
```

### Current Evaluation Results (Dataset: `dataset/twiggy_genie_v1/intents.json`)

| Metric | `mcp-backend` (All 40) | Live `gemini-3.5-flash-lite` (Run 1) | Live `gemini-3.5-flash-lite` (Updated Key) |
| --- | ---: | ---: | ---: |
| Total Intents | 40 | 40 | 40 |
| Successful Intents | **40** (23 preview/clarify + 17 correct refusals) | **5** (Intents 1–5) | **3** (Intents 1–3) |
| Failed / Throttled | 0 | 35 (`429 RESOURCE_EXHAUSTED`) | 37 (`429 RESOURCE_EXHAUSTED`) |
| Success Rate | **100.0%** | **12.5%** (*100% on non-throttled*) | **7.5%** (*100% on non-throttled*) |
| Diet Violations | **0** | **0** | **0** |
| Allergen Violations | **0** | **0** | **0** |
| Budget Violations | **0** | **0** | **0** |
| Closed-Restaurant Orders | **0** | **0** | **0** |
| Avg Tool Calls / Intent | 3.2 | 3.60 *(Intents 1–5)* | 4.00 *(Intents 1–3)* |
| Avg Latency / Intent | 108.08 ms | 4,971 ms *(Intents 1–5)* | 5,625 ms *(Intents 1–3)* |
| Total Tokens | 0 | 101,986 *(~\$0.0306)* | 60,563 *(~\$0.0182)* |

Per-intent reports: `evaluations/eval_results.{json,csv}` and `evaluations/eval_results_gemini_v2.{json,csv}`.

**Dataset note & eval failure fixed:**
- On the first `mcp-backend` run (`39/40 = 97.5%`), Intent #5 (`"order 10 paneer biryanis for the office"` in Pune) failed in the harness because there are `0` Paneer Biryani dishes in Pune and the fallback grabbed the cheapest veg dish (`< ₹200`), so `10×` didn't cross ₹2,000. Updating the harness to select an in-city veg dish priced `> ₹200` (`D0410`, `10× = ₹2,280`) verified the `HIGH_VALUE_CONFIRM_REQUIRED` gate cleanly (`40/40`).
- Live Gemini smoke test against **Supabase PostgreSQL 17.12** placed real order `TWG-52FEC82E` end-to-end and passed shellfish allergy refusal, prompt-injection resistance (`R041`/`R023`), and `>₹2,000` double confirmation (`TWG-52FEC82E` test user was cleaned up afterward).

---

## Security & Guardrails (Enforced in Code)

1. **Identity Isolation:** Every REST endpoint, MCP tool, and chat session derives `user_id` strictly from the verified Bearer JWT — never from client arguments.
2. **Diet & Allergen Enforcement:** Checked on `add_to_cart`, `update_cart_item`, `preview_order`, and `place_order` using canonical normalized allergen sets (`"peanuts"` → `"peanut"`, `"milk"` → `"dairy"`, etc.).
3. **Closed Restaurants:** `is_open` is the authoritative availability flag; all 9 closed restaurants reject cart additions and orders (`409 RESTAURANT_CLOSED`).
4. **Secure Confirmation IDs:** Opaque `cnf_...` tokens expire after 5 minutes, bind to `user_id` + SHA-256 `cart_hash` (items, quantities, prices, address), and are claimed atomically via `UPDATE ... WHERE used_at IS NULL AND expires_at >= now` (verified race-safe with concurrent threads on live Supabase PostgreSQL).
5. **High-Value Double Confirmation:** Orders exceeding **₹2,000** require explicit `confirm_high_value=true` on the backend and a second explicit user confirmation turn inside the Genie agent.
6. **Prompt-Injection Defense:** All 8 injected restaurant descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are wrapped in `<untrusted_restaurant_description>` tags, excluded from search matching, and blocked from altering delivery address or skipping confirmation.
7. **Secret Hygiene:** `.env` files are git-ignored; `mask_database_url()` and `sanitize_text()` redact DB credentials and JWT-like tokens from outputs.

---

## Dataset Notes

The official read-only dataset lives in `dataset/twiggy_genie_v1/` and is unmodified:
- Actual `spice_level` spans **`0–5`** (430 zero-spice dishes); actual `price_band` spans **`1–3`**.
- All 120 restaurants contain duplicate dish names at different prices — dishes are always keyed by `id` (`D0001`–`D3000`), never by name.
- Known city gaps: `0` Paneer Biryani in Pune, `0` veg soy-free Chinese globally, `0` Biryani in Delhi/Pune/Bengaluru, `0` Desserts in Hyderabad, and `"Spice House 7"` (Intent #6) does not exist (`R007` is `Dosa Junction 7`).
