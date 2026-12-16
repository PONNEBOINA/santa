# 🎄 Christmas Secret Santa 2026

A complete, production-ready Secret Santa web app. Built with **Python + Flask + SQLite**.

## Features

| Feature | Detail |
|---|---|
| Registration | Name + wishlist, one entry per person, duplicate-blocked |
| Countdown | Live timer to 22 Dec 2026, 09:00 AM IST |
| Assignment algorithm | Randomized derangement — no self-assignments, every person assigned exactly once |
| Spinning wheel | Canvas animation lands on the **backend-assigned** recipient |
| Wishlist reveal | Only your assigned recipient's wishlist is accessible |
| Multi-spin prevention | Assignment is permanent; refresh/re-open shows the same result |
| Concurrency-safe | SQLite WAL + atomic DB writes |
| Admin dashboard | View registrations, generate & lock assignments, monitor reveals |
| Responsive | Works on mobile, tablet and desktop |
| Falling snow | CSS canvas animation (respects `prefers-reduced-motion`) |

## Quick Start

```bash
# 1. Install dependency (Flask is likely already available)
pip install flask

# 2. Run
python run.py
```

Open http://localhost:5000/ — registration page is live immediately.

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `5000` | TCP port |
| `ADMIN_PASSWORD` | `admin2026` | Admin panel password |
| `SECRET_KEY` | auto-generated | Flask session signing key |
| `DB_PATH` | `santa.db` | SQLite file path |
| `FLASK_DEBUG` | `0` | Set `1` for debug mode |

**Change `ADMIN_PASSWORD` before deploying!**

## Admin Workflow

1. Share `http://your-domain/` with the team.
2. Members register until ready.
3. Go to `/admin`, log in with your admin password.
4. Optionally click **Close Registration** first to freeze the list.
5. Click **⚡ Generate & Lock Assignments** — this runs the derangement algorithm and permanently locks assignments.
6. On 22 December 2026 at 9:00 AM IST, the wheel automatically becomes available to all participants.

## Deployment (Render / Railway / Fly.io / VPS)

### Render (free tier)
1. Push this folder to a GitHub repo.
2. Create a new **Web Service** on [render.com](https://render.com).
3. Build command: `pip install flask`
4. Start command: `python run.py`
5. Set env vars in the dashboard.

### Any VPS (Linux)
```bash
pip install flask gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 "app:app"
```

### Docker
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install flask
EXPOSE 5000
CMD ["python", "run.py"]
```

## Security Notes

- Each participant gets a unique random **token** (256-bit URL-safe random) stored in their browser `localStorage`.
- The backend validates the token on every sensitive request.
- Wishlists are **never** returned to anyone except the assigned giver.
- The assignment mapping is **never** exposed through any public API.
- Admin endpoints require `X-Admin-Password` header or `?pw=` query param — use HTTPS in production.

## Running Tests

```bash
python test_app.py
```

All 9 tests cover: derangement correctness, duplicate registration blocking, assignment generation + lock, no self-assignments, spin-before-reveal blocking, wishlist access control, admin auth, and the status endpoint.
