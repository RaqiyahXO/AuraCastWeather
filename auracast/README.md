# AuraCast — Weather & Daily Activity Planner (Django)

AuraCast is a responsive Django weather intelligence platform combining live Open-Meteo forecasts, daily activity scores, outfit recommendations, interactive charts, sun & moon timing, a private per-user watchlist, searchable country-to-city directories (`geonamescache`), admin-managed weather news, live regional news (GDELT), and natural disaster alerts (GDACS) with hover-reveal photography cards.

## Design System
- **Colors**: Deep Navy `#1B2A5E`, Ocean Blue `#0E7FA8`, Coral `#FF7A59`, paired with eye-friendly light (`#F4F6F9` / `#FFFFFF`) and dark (`#0D1424` / `#151E33`) surfaces.
- **Typography**: `IBM Plex Serif` (headings), `Inter` (body & menu), `Urbanist` (logo wordmark).
- **Header**: Fixed transparent navigation bar that smoothly applies frosted blur on scroll (with matching basic headers on About and Natural Disasters).
- **Hero Banner**: Four bundled atmospheric photographs that cross-fade every 6 seconds across Home, Countries, and City pages — tuned for both light and dark modes.
- **Languages**: English (`en`), Somali (`so`), Arabic (`ar`, automatic right-to-left layout), Spanish (`es`), French (`fr`), Chinese (`zh-hans`), and Hindi (`hi`).

## Quick Start

```bash
# 1. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment template (optional for Google OAuth & Gmail alerts)
cp .env.example .env

# 4. Run database migrations (SQLite)
python manage.py migrate

# 5. Compile translation catalogs (optional, requires gettext)
python manage.py compilemessages

# 6. Create an admin account (to manage Weather News in /admin/)
python manage.py createsuperuser

# 7. Start the development server
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`.

## Running Automated Tests

```bash
python manage.py test weather
```

Tests cover:
- Sign-up validation (username regex, uniqueness, email format/uniqueness, password rules, mismatch, preserved fields without passwords)
- Password suggestion strength
- Exact `"Incorrect username or password"` login alert
- Strict per-user watchlist isolation
- Country-to-city directory flow
- Custom exception handling (`CityNotFoundError`, `NetworkUnavailableError`)
- GDACS & GDELT offline graceful fallbacks
- Arabic RTL (`dir="rtl"`) and dark mode persistence

## Enabling Google Sign-In & Login Email Notifications

1. Create OAuth 2.0 Web Client credentials in Google Cloud Console.
2. Add the redirect URI: `http://127.0.0.1:8000/accounts/google/login/callback/`.
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.
4. To send real sign-in notification emails to the user's Google account, configure SMTP in `.env`:
   - `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
   - `EMAIL_HOST_USER=your-email@gmail.com`
   - `EMAIL_HOST_PASSWORD=your-gmail-app-password`
   (By default, `console.EmailBackend` prints emails safely to your terminal.)
