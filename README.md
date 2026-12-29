# KrushiMitra Backend

FastAPI + MongoDB (Motor async) service powering the Krushi Kendra Management System.

## Modules

```
app/
├── config.py            # environment-driven settings
├── main.py              # FastAPI app, CORS, logging, error handling
├── database/            # connection + index bootstrap
├── schemas/             # Pydantic request models
├── models/              # collection name constants
├── services/            # business logic (products, inventory, purchases, sales,
│                         expenses, dashboard, reports, pdf, assistant, audit)
├── routers/             # REST routers mounted under /api
├── middleware/          # centralized error handling + request logging
└── utils/               # security (bcrypt + JWT), deps, helpers
```

## API Surface

```
POST /api/auth/register        POST /api/auth/login
GET  /api/auth/me              PUT  /api/auth/me
PUT  /api/auth/password        POST /api/auth/logout

GET/POST /api/products         GET/PUT/DELETE /api/products/{id}
GET /api/products/{id}/qr      GET /api/products/categories/list
GET /api/inventory             POST /api/inventory/stock-in
POST /api/inventory/stock-out  GET /api/inventory/history

GET/POST /api/purchases        GET/DELETE /api/purchases/{id}
GET /api/purchases/{id}/pdf
GET/POST /api/sales            GET/DELETE /api/sales/{id}
GET /api/sales/{id}/pdf
GET/POST /api/expenses         PUT/DELETE /api/expenses/{id}
GET /api/expenses/summary      GET /api/expenses/categories

GET/POST /api/suppliers        PUT/DELETE /api/suppliers/{id}
GET/POST /api/customers        DELETE /api/customers/{id}
GET /api/users                 DELETE /api/users/{id}
GET /api/dashboard/owner       GET /api/dashboard/farmer
GET /api/reports/{sales|purchases|expenses|profit|inventory}
GET /api/reports/{report}/pdf
POST /api/assistant/chat       GET /api/audit-logs
GET /api/health
```

Swagger UI is available at `/docs`.

## Security

- Passwords hashed with bcrypt (cost 12); never stored or logged in plain text
- JWT bearer tokens with configurable expiry; role checks (`owner` vs `farmer`) enforced server-side on every protected route
- Owner data is scoped by `owner_id` on every collection query
- Sales use atomic conditional decrements (`quantity >= requested`) to prevent overselling
- AI provider keys stay on the backend via environment variables; the assistant falls back to a rule-based engine when the provider is unavailable

## Profit Model

- Weighted average cost is updated on every purchase line (`avg_cost`)
- Every sale stores a COGS snapshot per line (`quantity * avg_cost`)
- Gross Profit = Revenue (subtotal - discount) - COGS
- Net Profit = Gross Profit - Operating Expenses
- Inventory purchases are capitalised into stock value and excluded from expenses

## Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env    # configure MONGODB_URI / JWT_SECRET
uvicorn app.main:app --reload
```
