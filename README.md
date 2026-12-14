# Aadukalam Sports Arena - Booking App

JRBA Section 2 - Full-Stack Application Developer (Fresher) submission.

- **Live app:** https://jrba-fullstack-421623104107.onrender.com
- **Repository:** https://github.com/Osho03/jrba-fullstack-421623104107

Customers register, log in, pick a court and a date, see which hours are free, get a
price quote and book. They can see and cancel only their own bookings. Staff can see
every booking for a day.

## How to run locally

```bash
python -m venv .venv
.venv\Scripts\activate         # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python app.py                  # http://127.0.0.1:5000
```

The database is built from `schema.sql` + `seed.sql` the first time the app starts.
Delete `arena.db` to start again from the sample data.

## Tests

```bash
python -m pytest -v
node --test tests/quote.test.js
```

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` turns on Secure cookies and refuses the default secret |
| `SECRET_KEY` | `dev-only-secret` | Signs the session cookie. **Must be set in production** |
| `DATABASE_PATH` | `arena.db` | Path to the SQLite database file |

See `.env.example` for safe example values. Never commit a real secret.

## Deploy on Render

This repo includes `render.yaml`, so it deploys as a Render Blueprint:

1. In Render: **New +** → **Blueprint** → pick this repository → **Apply**.
2. Render installs `requirements.txt`, generates `SECRET_KEY`, sets `APP_ENV=production`,
   and starts `gunicorn app:app`.
3. Copy the service URL into the **Live app** link at the top of this README.

Free instances have an ephemeral disk, so the SQLite file is rebuilt from `seed.sql` on
each deploy/restart. Add a persistent disk (or a managed database) if bookings must
survive restarts.

## API endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/api/health` | public | `{"status":"ok","env":APP_ENV}` |
| GET | `/api/courts` | public | Active courts (`?sport=` filter, case-insensitive) |
| GET | `/api/courts/<id>` | public | One active court |
| GET | `/api/courts/<id>/slots?date=YYYY-MM-DD` | public | 16 hourly slots with availability |
| GET | `/api/quote?court_id=&date=&start_hour=&hours=` | public | Price breakdown (lines, subtotal, gst, total) |
| POST | `/api/auth/register` | public | Create a customer and log in |
| POST | `/api/auth/login` | public | Log in |
| POST | `/api/auth/logout` | public | Log out |
| GET | `/api/auth/me` | login | Current user |
| POST | `/api/bookings` | login | Book a slot (server calculates the amount) |
| GET | `/api/bookings/mine` | login | The logged-in user's bookings |
| POST | `/api/bookings/<id>/cancel` | login | Cancel a booking (owner or staff) |
| GET | `/api/admin/bookings?date=` | staff | All bookings for a date |

## Bugs fixed

See `BUGS.md` for the six quote-feature bugs and the tests that prove each fix.
