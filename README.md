# FasalSetu – Agricultural Market Intelligence & Smart Selling

FasalSetu helps farmers decide **where to sell** by comparing what they would actually earn at each mandi after costs, instead of only looking for the highest quoted price.

```
Net realization = Quantity × Modal price − (transport + loading + unloading + commission + mandi fee + other)
```

## Live

| | URL |
|---|---|
| Website | https://fasal-setu-ten.vercel.app |
| API | https://fasalsetu-api.onrender.com/api/ (health check: https://fasalsetu-api.onrender.com/health/) |

The API runs on Render's free plan and sleeps after 15 minutes without traffic, so the first request after a pause can take about 50 seconds.

The repository has three separate apps that share one API:

| Folder | What | Stack |
|---|---|---|
| [backend/](backend/) | REST API, data pipeline, ML forecasting | Django 5 + DRF, PostgreSQL (SQLite for local dev), pandas, scikit-learn, XGBoost, statsmodels |
| [web/](web/) | Website | React 19 + Vite, Tailwind CSS 4, Chart.js, Leaflet |
| [mobile/](mobile/) | Android / iOS app | Expo SDK 58 (React Native), Expo Router, react-native-svg charts, Leaflet in a WebView |

## Features

| Module | Web route | Mobile tab | API |
|---|---|---|---|
| 1. Mandi Price Explorer: min/max/modal price, price date, sort, search, state/district filters | `/` | Prices | `GET /api/prices/` |
| 2. Nearby Mandi Finder: map, road distance, travel time, route + turn-by-turn directions | `/nearby` | Nearby | `GET /api/mandis/nearby/`, `/api/route/`, `/api/geocode/` |
| 3. Smart Profit Calculator: vehicle trips, loading/unloading, commission, fees, best-mandi recommendation | `/profit` | Profit | `POST /api/profit/calculate/` |
| 4. Historical Analytics: 7d to 1y charts, compare up to 4 mandis, record highs/lows, % change per period | `/trends` | Trends | `GET /api/prices/history/` |
| 5. ML Forecast: 7 and 15 day forecasts with an uncertainty band, shown only when validation accuracy is good enough | `/forecast` | Trends → Forecast | `GET /api/prices/forecast/` |
| 6. Farmer Dashboard: my crops, favourite mandis, personalised "where to sell", alerts, notifications, saved comparisons | `/dashboard`, `/alerts` | Me | `GET /api/dashboard/` and the others below |

Both apps also have:
- **Hindi and English**. The language choice is saved to the user's profile.
- **Mobile-first, large-text UI**.
- **Low-internet mode**. The last good responses are cached, so prices still show offline with an "offline – saved data from …" note. On the web, heavy pages (maps, charts) load only when opened; the first load is about 95 KB gzipped.
- **Data honesty**. Every price shows its date and how old it is. Demo data is labelled. Forecasts carry a disclaimer and report their own error rate.

## Keys and accounts you need

| What | Required? | Where to get it | Where to put it |
|---|---|---|---|
| **data.gov.in API key** | **Yes**, for real prices | Sign up at https://data.gov.in → My Account → *Generate API Key* (free) | `backend/.env` → `DATA_GOV_IN_API_KEY` |
| Nominatim User-Agent | Yes (no signup) | Use your app name plus your GitHub/project URL. Placeholder domains like `example.com` are blocked with HTTP 403 | `backend/.env` → `GEOCODER_USER_AGENT` |
| OSRM routing | No key | The public demo server is used by default. For heavy production traffic, self-host OSRM or use a paid provider | `OSRM_BASE_URL` |
| Map tiles | No key | OpenStreetMap tiles (attribution is included) | – |
| Render / Vercel / Expo (EAS) accounts | Only for deployment | render.com, vercel.com, expo.dev | – |

There is no Google Maps key: maps use Leaflet + OpenStreetMap on both web and mobile.

## Run locally

### 1. Backend (http://localhost:8000)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then fill DATA_GOV_IN_API_KEY and GEOCODER_USER_AGENT
python manage.py migrate
python manage.py seed_reference   # crops (with Hindi names), vehicle hire rates
python manage.py createsuperuser  # admin at /admin (login with mobile number)

# Real data
python manage.py fetch_prices                                   # today's prices, all India
python manage.py backfill_prices --days 180 --state "Uttar Pradesh" --commodity Potato   # history for forecasting
python manage.py geocode_mandis --limit 300                     # put mandis on the map (1 req/sec)

python manage.py runserver 0.0.0.0:8000
```

**No key yet?** Run `python manage.py seed_demo` to load clearly labelled synthetic prices for 10 UP mandis so you can try every screen. Remove them with `python manage.py seed_demo --clear` before going live.

Tests: `python manage.py test market`

### 2. Web (http://localhost:5173)

```bash
cd web
npm install
copy .env.example .env    # VITE_API_URL=http://localhost:8000/api
npm run dev
```

### 3. Mobile

```bash
cd mobile
npm install
copy .env.example .env    # EXPO_PUBLIC_API_URL – see the comments in the file
npx expo start
```

Scan the QR code with **Expo Go** on your phone. A real phone needs your PC's LAN IP in `EXPO_PUBLIC_API_URL` (for example `http://192.168.1.5:8000/api`), and Django must run with `runserver 0.0.0.0:8000`. Also add that IP to `DJANGO_ALLOWED_HOSTS`. The Android emulator uses `10.0.2.2`.

## The data pipeline

```
data.gov.in (AGMARKNET)  →  fetch_prices / backfill_prices / import_prices_csv
        →  cleaning (bad dates, zero/implausible prices, min>max swap, modal outside range)
        →  de-duplication (unique mandi+crop+variety+grade+date, upsert)
        →  PostgreSQL  →  Django REST API  →  web + mobile
```

- The government **daily** resource only holds *today's* prices, so history has to be built up. Run `run_daily` every day (fetch → geocode new mandis → check alerts → refresh forecasts). [.github/workflows/daily-fetch.yml](.github/workflows/daily-fetch.yml) does this at 19:00 IST.
- `backfill_prices` pulls past days from the *Variety-wise Daily Market Prices* resource.
- `import_prices_csv file.csv --state "Uttar Pradesh"` imports CSV exports from agmarknet.gov.in.
- Every run is logged in the **IngestionLog** table, visible in Django admin with skip reasons.
- data.gov.in quietly stalls requests sent with the default `python-requests` User-Agent. The client sends its own User-Agent for this reason.

### Mandi locations
data.gov.in does not give coordinates. `geocode_mandis` searches OpenStreetMap for each market within 80 km of its district centre. If nothing is found, it falls back to the district centre, marks the mandi as *approximate*, and the UI says so. You can fix any location in Django admin; this is marked *manual*.

### Transport costs
The default hire rates (tractor-trolley, mini truck, pickup, 10-tonne truck) are in the `VehicleType` table, and you can edit them in admin. Cost = trips × max(minimum charge, km × rate × return-trip factor). Farmers can always type their own transport cost or expected price.

## How forecasting works (Module 5)

- One daily series per crop + mandi (average modal price across varieties). Gaps of up to 7 days are interpolated; a longer gap starts a new series.
- Features: lags 1/2/3/7/14, 7- and 30-day means, 7-day volatility, month, day-of-week, season (kharif/rabi/zaid), day-of-year, and arrivals when reported. The target is the next-day % change.
- Candidate models: **Random Forest**, **XGBoost** and **ARIMA(1,1,1)**, plus a **naive "last price" baseline**.
- Validation uses rolling-origin, 15-day recursive forecasts on the most recent data. The model with the lowest MAPE wins.
- A forecast is **published only if**:
  - there are at least `FORECAST_MIN_POINTS` reported days (default 60),
  - data was reported in the last 21 days,
  - MAPE ≤ `FORECAST_MAX_MAPE` (default 12%),
  - the model is no more than 15% worse than the naive baseline.

  Otherwise the API returns `insufficient` or `low_accuracy` with a reason, and the apps show that reason instead of a chart.
- The uncertainty band is the 10th–90th percentile of validation errors at each horizon.
- Results are cached for 24 hours. `train_forecasts --top 50` pre-computes them for the busiest crop + mandi pairs.

## API summary

All endpoints are under `/api/`. Endpoints marked 🔒 need `Authorization: Bearer <access>`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `auth/register/` | `{phone, name, password, language?, village?}` → user and tokens |
| POST | `auth/token/`, `auth/token/refresh/` | Login with `{phone, password}` / refresh the token |
| GET/PATCH 🔒 | `auth/me/` | Profile: name, language, village, home district, lat/lon |
| GET | `meta/` | Last price date, record counts, data sources |
| GET | `crops/` `states/` `districts/?state=` `mandis/?state=&district=&crop=&search=` `mandis/<id>/` `vehicles/` | Reference data |
| GET | `prices/?crop=Potato&state=Uttar Pradesh&district=&sort=modal_desc&days=15` | Latest price per mandi and variety, with a summary |
| GET | `prices/history/?crop=&mandi=1,2&days=90` (or `&state=` for the state average) | Series, stats and % change by period |
| GET | `prices/forecast/?crop=&mandi=` | Forecast, or a reason why none is available |
| GET | `mandis/nearby/?lat=&lon=&radius=50&crop=` | Nearby mandis with road distance, time and latest price |
| GET | `route/?lat=&lon=&mandi=` | Route geometry, steps, Google/OSM directions links |
| GET | `geocode/?q=` | Village or town search (India) |
| POST | `profit/calculate/` | See [market/serializers.py](backend/market/serializers.py) `ProfitRequestSerializer` |
| 🔒 | `me/crops/`, `me/favorites/`, `alerts/`, `comparisons/`, `notifications/` (`POST notifications/read_all/`) | Farmer data |
| GET 🔒 | `dashboard/` | Everything the dashboard needs in one call |

Example:

```
GET /api/prices/?crop=Potato&state=Uttar Pradesh
{ "crop": {...}, "state": "Uttar Pradesh", "last_updated": "2026-12-12", "count": 10,
  "summary": {"highest": 1866, "lowest": 1434, "average": 1698}, "unit": "₹/quintal",
  "prices": [{"mandi_id": 5, "market": "Etawah", "district": "Etawah", "variety": "Local",
              "min_price": 1612, "max_price": 1950, "modal_price": 1866, "date": "2026-12-12", "days_old": 1, ...}] }
```

## Deployment (100% free tier)

| Part | Service (free plan) | Notes |
|---|---|---|
| Database | **Supabase** PostgreSQL, 500 MB | Raw variety-wise rows are kept for `PRICE_RETENTION_DAYS=20`; a compact per-day table (`DailyPrice`: crop + mandi + date + modal/low/high) is kept for `HISTORY_RETENTION_DAYS=120` and powers trends and forecasts. `run_daily` prunes both, so the database stays around 400 MB |
| API | **Render** free web service | Sleeps after 15 min idle, so the first request takes ~50 s to wake up |
| Daily price fetch | **Your laptop** (Windows Task Scheduler) | data.gov.in refuses connections from outside India, so cloud runners (GitHub, Render US) cannot fetch. Missed days are filled automatically (`--catch-up-days 3`) |
| Daily maintenance | **GitHub Actions** | Geocoding, alerts, pruning, forecasts at 21:00 IST. It also keeps Supabase active, since free projects pause after 7 idle days |
| Website | **Vercel** Hobby | |
| Mobile APK | **Expo EAS** free build | |

1. **Database.** Create a Supabase project (Mumbai region, Data API off). Copy the *Session pooler* URI into `DATABASE_URL` and add `?sslmode=require`. Run `python manage.py migrate` and `python manage.py seed_reference`. To move local data across, run `python manage.py copy_local_data --days 60`; otherwise use `backfill_prices --days 60`.
2. **API.** In Render choose *New → Blueprint* and pick this repo ([render.yaml](render.yaml)). Then fill `DATABASE_URL` and `DATA_GOV_IN_API_KEY`, and set `CORS_ALLOWED_ORIGINS` to your Vercel URL.
3. **Daily data.** On a Windows machine in India, with `backend/.env` pointing at Supabase, run `powershell -ExecutionPolicy Bypass -File scripts\install_daily_task.ps1` once. Output goes to `backend/daily_fetch.log`. For the maintenance job, go to GitHub *Settings → Secrets and variables → Actions* and add `DATABASE_URL`, `DATA_GOV_IN_API_KEY` and `DJANGO_SECRET_KEY`.
4. **Web.** In Vercel import the repo, set the root directory to `web` and `VITE_API_URL=https://<your-api>.onrender.com/api`.
5. **Mobile.** Set `EXPO_PUBLIC_API_URL` to the Render URL in `mobile/.env`, then run `npx eas-cli@latest build -p android --profile preview` to get an installable APK.

## Limitations

- Prices are **market-reported** daily wholesale prices, not guaranteed transaction prices. Your actual sale depends on quality, arrivals and the auction.
- Transport rates are indicative. Commission and mandi fees differ by state; the defaults are 0%, so enter local values.
- Alerts are in-app notifications. SMS or WhatsApp delivery needs a paid gateway (for example MSG91 or Twilio); [market/services/alerts.py](backend/market/services/alerts.py) is the place to add it.
- The public OSRM and Nominatim servers have fair-use limits. Results are cached, but for real scale you should self-host them or use a commercial provider.
