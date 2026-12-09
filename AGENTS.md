# AGENTS.md

## Project state

Flask app (Python 3, SQLAlchemy/SQLite, Tailwind CDN). Built from SRS in `srs.md`.

## Startup

| Command | Purpose |
|---------|---------|
| `pip install -r requirements.txt` | Install deps (first time) |
| `python app.py` | Start dev server on `http://localhost:5000` |

No test framework or typechecker configured yet.

## Demo accounts (auto-created on first run)

| Role | Email | Password |
|------|-------|----------|
| Admin | admin@example.com | admin123 |
| Artisan | artisan@example.com | artisan123 |
| Buyer | buyer@example.com | buyer123 |

## Architecture

- **Stack**: Flask, SQLAlchemy + SQLite, server-side Jinja2 templates, Tailwind CSS via CDN
- **Single-file app**: `app.py` contains models, 25+ routes, 10 custom Jinja2 filters, helpers, and startup in one file
- **Templates**: 13 Jinja2 templates extending `base.html` with Amazon/eBay-style theme
- **Auth**: Session-based (Flask `session` cookie). Role stored in session on login.
- **Database**: SQLite (`app.db`), auto-created on first `python app.py`
- **Uploads**: 36 WebP images (12 products × 3 each) saved to `uploads/`, served via Flask static
- **Blockchain**: SHA-256 hash computed on filing; anchoring simulated unless `BLOCKCHAIN_RPC_URL` is set
- **Seed images**: picsum.photos primary (deterministic seed per slot → guaranteed unique images), loremflickr fallback

## Key routes

| Route | Method | Purpose |
|-------|--------|---------|
| `/register` | GET/POST | Create account (consumer or artisan) |
| `/login` | GET/POST | Sign in |
| `/marketplace` | GET | Browse approved products |
| `/product/<code>` | GET | Product detail + blockchain status |
| `/products/file` | GET/POST | Artisan files a product |
| `/cart` | GET | View cart |
| `/checkout` | GET/POST | Place order |
| `/orders` | GET | List orders (role-filtered) |
| `/dashboard/admin` | GET | Admin panel (users, products, logs) |
| `/dashboard/artisan` | GET | Artisan dashboard (products + orders) |
| `/dashboard/consumer` | GET | Consumer order history |

## Custom Jinja2 filters (defined in `app.py`)

| Filter | Purpose |
|--------|---------|
| `\|dt` | Format datetime → `YYYY-MM-DD HH:MM` |
| `\|d` | Format date → `YYYY-MM-DD` |
| `\|first_image` | Get first product image from relationship |
| `\|status_color` | Map status string to Tailwind badge classes |
| `\|truncate(n)` | Truncate text to n chars |

## Custom Jinja2 filters (defined in `app.py`)

| Filter | Purpose |
|--------|---------|
| `\|dt` | Format datetime → `YYYY-MM-DD HH:MM` |
| `\|d` | Format date → `YYYY-MM-DD` |
| `\|first_image` | Get first product image from relationship |
| `\|status_color` | Map status string to Tailwind badge classes |
| `\|truncate(n)` | Truncate text to n chars |

## Known quirks

- SQLite does not support enums; role/status fields are `String` — validated at the app layer
- Cart is stored in Flask session (lost on browser restart, not persistent)
- Orders use simulated payment (`pending_*` tx IDs) — real gateway integration TBD
- Image upload uses Pillow, converts to WebP at quality 85, max width 800px
- Blockchain anchoring is simulated unless `BLOCKCHAIN_RPC_URL` env var points to a real RPC endpoint
- `uploads/` directory must exist and be writable
- Jinja2 does not expose Python `min()` builtin; use `{% for i in range(1, 11) if i <= product.quantity %}` instead
