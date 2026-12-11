# Restaurant Management System API

A REST API for running a restaurant: menu, inventory, tables, reservations, orders and sales reports.
Built with **Django REST Framework** for the **CodeAlpha Backend Development Internship** (Task 3).

> 🚧 Work in progress. Full documentation is coming as features land.

## Quick start (Windows)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py runserver
```

Then open:
- API docs (Swagger): http://127.0.0.1:8000/api/docs/
- Admin panel: http://127.0.0.1:8000/admin/

## Tech stack

Python 3.13 · Django 6.1 · Django REST Framework · SimpleJWT · drf-spectacular · django-filter · pytest · SQLite / PostgreSQL
