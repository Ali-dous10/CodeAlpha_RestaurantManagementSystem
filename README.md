# 🍽️ Restaurant Management System API

A REST API that runs a restaurant end to end: **menu, inventory, tables, reservations, orders and sales reports**.
Placing an order automatically deducts its ingredients from stock, a table can never be double-booked, and every stock change is recorded in an audit log.

Built with **Django REST Framework** for the **CodeAlpha Backend Development Internship** (Task 3).

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-3.18-A30000)
![Tests](https://img.shields.io/badge/tests-55%20passing-brightgreen)

---

## ✨ Features

| Area | What it does |
|---|---|
| **Authentication** | JWT login and refresh, customer sign-up, profile endpoint. Login and sign-up are rate limited. |
| **Roles** | `admin` › `manager` › `staff` › `customer`, each with its own permissions (see [table](#-roles-and-permissions)). |
| **Menu** | Categories and dishes with filters (category, price range), search and sorting. Each dish has a **recipe** linking it to inventory. Customers only see available dishes and never see recipes. |
| **Inventory** | Ingredients with units and reorder levels. Restock, adjust or record waste through dedicated endpoints. Every change goes to a **stock movement audit log**. |
| **Orders** | Dine-in, takeaway and delivery. Placing an order **deducts ingredients automatically** and is refused if anything is short. A strict status flow: `pending → preparing → ready → served → completed`. Cancelling **returns the stock**. |
| **Tables & reservations** | Availability search, **double-booking prevention**, automatic assignment of the smallest suitable table, and a reservation status flow (`pending → confirmed → seated → completed`, or `cancelled` / `no_show`). |
| **Reports** | Live dashboard, daily sales (revenue, average order, best sellers, split by order type), revenue per day over a range, and low-stock alerts with suggested reorder quantities. |
| **Admin panel** | Every model is manageable at `/admin/`; recipes are edited inline on each dish. |
| **API docs** | Interactive Swagger UI at `/api/docs/` and ReDoc at `/api/redoc/`. |

---

## 🧠 Design decisions

These are the parts I'd point to as the core of the project:

1. **Inventory auto-update in one transaction.** An order for 2 burgers needs 2 patties, 2 buns, 60 g lettuce… The service adds up the needs of every line, locks those inventory rows (`select_for_update`), checks them all, and deducts them together. If one ingredient is short, **nothing** is saved: no order, no partial deduction. The error lists every shortage.
2. **No overselling under concurrency.** Row locks mean two waiters ordering the last burger at the same moment are processed one after the other, so only one succeeds. Rows are locked in a fixed order (by id) to avoid deadlocks.
3. **The database defends itself too.** A `CHECK` constraint makes negative stock impossible even if application code is wrong.
4. **Stock is never edited directly.** The `quantity` field is read-only after creation; it only changes through restock / adjust / orders, which all write to `StockMovement`. Any quantity can be explained line by line, and cancellation returns exactly what the order took, read from that log.
5. **Prices are frozen at order time.** Each order line stores `unit_price`, so changing the menu never rewrites past bills or reports.
6. **Double-booking prevention.** Two reservations overlap when each starts before the other ends. Only *active* reservations (pending, confirmed, seated) block a table, so a cancelled booking frees it immediately. The table row is locked while booking.
7. **State machines for orders and reservations.** Allowed transitions are declared in one dictionary on each model; anything else is refused with a clear message.
8. **Business logic lives in `services.py`,** not in views. The API, the admin and the seed command all go through the same rules.

---

## 🗂️ Database design

```mermaid
erDiagram
    USER ||--o{ ORDER : "places / is served"
    USER ||--o{ RESERVATION : makes
    TABLE ||--o{ RESERVATION : "is booked by"
    TABLE ||--o{ ORDER : "hosts"
    ORDER ||--|{ ORDER_ITEM : contains
    MENU_ITEM ||--o{ ORDER_ITEM : "ordered as"
    CATEGORY ||--o{ MENU_ITEM : groups
    MENU_ITEM ||--o{ RECIPE_INGREDIENT : "is made of"
    INVENTORY_ITEM ||--o{ RECIPE_INGREDIENT : "used in"
    INVENTORY_ITEM ||--o{ STOCK_MOVEMENT : "changes logged in"
    ORDER |o--o{ STOCK_MOVEMENT : causes

    USER { string username string role }
    CATEGORY { string name int display_order }
    MENU_ITEM { string name decimal price bool is_available }
    RECIPE_INGREDIENT { decimal quantity }
    INVENTORY_ITEM { string name string unit decimal quantity decimal reorder_level }
    STOCK_MOVEMENT { decimal change decimal quantity_after string reason }
    TABLE { int number int capacity string location }
    RESERVATION { datetime reserved_for int duration_minutes int party_size string status }
    ORDER { string order_type string status decimal total_amount }
    ORDER_ITEM { int quantity decimal unit_price }
```

---

## 🚀 Getting started

Requires **Python 3.12+** and Git.

```bash
git clone https://github.com/Ali-dous10/CodeAlpha_RestaurantManagementSystem.git
cd CodeAlpha_RestaurantManagementSystem
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

Install, set up the database and load demo data:

```bash
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python manage.py migrate
python manage.py seed_data --with-orders
python manage.py runserver
```

| URL | |
|---|---|
| http://127.0.0.1:8000/api/docs/ | Swagger UI: try every endpoint |
| http://127.0.0.1:8000/admin/ | Admin panel |
| http://127.0.0.1:8000/api/health/ | Health check |

### Demo accounts

All use the password **`Demo@12345`**:

| Username | Role |
|---|---|
| `admin` | Admin (superuser, admin panel) |
| `manager` | Manager |
| `waiter` | Staff |
| `customer` | Customer |

`seed_data` creates 15 ingredients, 9 dishes with recipes and 8 tables. `--with-orders` adds a week of ~65 orders, placed through the real order service, so the reports have data. The command is safe to run more than once.

### Using PostgreSQL

SQLite is used by default so the project runs with zero setup. To use PostgreSQL, set these in `.env`:

```
DB_ENGINE=postgres
DB_NAME=restaurant
DB_USER=postgres
DB_PASSWORD=your-password
DB_HOST=localhost
DB_PORT=5432
```

---

## 🔐 Authentication

```bash
# 1. Get tokens
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
     -H "Content-Type: application/json" \
     -d '{"username": "waiter", "password": "Demo@12345"}'
# → {"refresh": "...", "access": "..."}

# 2. Send the access token with each request
curl http://127.0.0.1:8000/api/orders/ -H "Authorization: Bearer <access>"
```

Access tokens last 60 minutes; use `POST /api/auth/refresh/` with the refresh token (valid 7 days) to get a new one.
In Swagger, click **Authorize** and paste the access token.

---

## 📖 API overview

| Method | Endpoint | Who | Description |
|---|---|---|---|
| `POST` | `/api/auth/register/` | Anyone | Create a customer account |
| `POST` | `/api/auth/login/` | Anyone | Get JWT access + refresh tokens |
| `POST` | `/api/auth/refresh/` | Anyone | Refresh an access token |
| `GET` `PATCH` | `/api/auth/me/` | Logged in | View / edit own profile |
| `GET` `POST` … | `/api/users/` | Manager | Manage staff and customer accounts |
| `GET` | `/api/menu/categories/` | Anyone | List categories (writes: manager) |
| `GET` | `/api/menu/items/` | Anyone | Browse the menu: `?category=`, `?min_price=`, `?max_price=`, `?search=`, `?ordering=price` |
| `POST` `PATCH` `DELETE` | `/api/menu/items/` | Manager | Manage dishes and their recipes |
| `GET` | `/api/inventory/` | Staff | Stock levels, `?low_stock=true` |
| `POST` | `/api/inventory/{id}/restock/` | Manager | Add stock after a delivery |
| `POST` | `/api/inventory/{id}/adjust/` | Manager | Correct a count or record waste |
| `GET` | `/api/inventory/movements/` | Staff | Stock audit log |
| `GET` | `/api/tables/` | Anyone | List tables (writes: manager) |
| `GET` | `/api/tables/availability/` | Anyone | Free tables: `?reserved_for=…&party_size=…` |
| `GET` `POST` | `/api/reservations/` | Logged in | Own reservations (staff: all). `table` is optional: it is auto-assigned. |
| `POST` | `/api/reservations/{id}/cancel/` | Owner / staff | Cancel a reservation |
| `POST` | `/api/reservations/{id}/status/` | Staff | Confirm, seat, complete, no-show |
| `GET` `POST` | `/api/orders/` | Logged in | Own orders (staff: all). Filters: `?status=`, `?date=`, `?table=` |
| `POST` | `/api/orders/{id}/status/` | Staff | Move the order along its lifecycle |
| `POST` | `/api/orders/{id}/cancel/` | Owner / staff | Cancel and return stock |
| `GET` | `/api/reports/dashboard/` | Manager | Live overview |
| `GET` | `/api/reports/daily-sales/` | Manager | `?date=YYYY-MM-DD` |
| `GET` | `/api/reports/sales/` | Manager | Revenue per day: `?start=&end=` |
| `GET` | `/api/reports/low-stock/` | Manager | Ingredients to reorder |

Full request and response schemas are in Swagger at `/api/docs/`.

### Example: placing an order

```http
POST /api/orders/
Authorization: Bearer <waiter token>

{
  "order_type": "dine_in",
  "table": 3,
  "items": [
    {"menu_item": 3, "quantity": 2, "notes": "no onions"},
    {"menu_item": 9, "quantity": 2}
  ]
}
```

```json
{
  "order": {"id": 66, "status": "pending", "table_number": 3, "total_amount": "25.40", "items": ["…"]},
  "low_stock_alerts": []
}
```

If stock is short, nothing is saved and the response lists what is missing:

```json
{
  "detail": "Not enough stock to prepare this order.",
  "shortages": [{"item": "Beef patty", "available": "1.000", "required": "2.000"}]
}
```

---

## 🛡️ Roles and permissions

| Action | Visitor | Customer | Staff | Manager |
|---|:-:|:-:|:-:|:-:|
| Browse menu, check table availability | ✅ | ✅ | ✅ | ✅ |
| See hidden dishes and recipes | | | ✅ | ✅ |
| Book / cancel own reservations | | ✅ | ✅ | ✅ |
| Order takeaway / delivery for self | | ✅ | ✅ | ✅ |
| Place dine-in orders, run the kitchen flow | | | ✅ | ✅ |
| View inventory and audit log | | | ✅ | ✅ |
| Edit menu, tables and stock | | | | ✅ |
| Reports, user management | | | | ✅ |

Customers can cancel an order only while it is still `pending`; after that the kitchen has started.

---

## 🧪 Tests

```bash
pytest
```

**55 tests** cover the business rules, including:

- stock is deducted on order, returned on cancel, and an order with one missing ingredient changes nothing;
- double bookings are refused, back-to-back bookings are allowed, cancelled bookings free the table;
- the smallest suitable table is auto-assigned;
- order and reservation status flows refuse skipped steps;
- prices are frozen at order time;
- every role sees and can do only what it should (sign-up can't grant a role, customers can't see inventory…);
- login is rate limited;
- reports count only completed orders.

---

## 📁 Project structure

```
config/            settings, root URLs
apps/
  accounts/        custom User with roles, auth endpoints, shared permissions, seed_data command
  inventory/       ingredients, stock movements, stock service (locking, all-or-nothing)
  menu/            categories, dishes, recipes
  tables/          tables, reservations, availability service
  orders/          orders, order lines, order service (placement, status flow, cancellation)
  reports/         sales, dashboard and low-stock reports
conftest.py        shared test fixtures
```

Each app follows the same layout: `models.py` (data), `serializers.py` (validation and JSON), `views.py` (endpoints), `services.py` (business rules), `urls.py`, `admin.py` and `tests.py`.

---

## 🛠️ Tech stack

Python · Django 6.1 · Django REST Framework · SimpleJWT · drf-spectacular (OpenAPI) · django-filter · pytest · SQLite / PostgreSQL

---

**Author:** Ali Ahmed Dous, Backend Development Intern at [CodeAlpha](https://www.codealpha.tech)
