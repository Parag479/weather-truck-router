# Weather-Aware Truck Routing

A React + Django web application that helps truck drivers choose the safest route based on **weather forecasts**, **load weight**, and **travel time**.

## Features
- **3 Truck Route Options**: Fetches up to 3 truck-specific routes via the TomTom Routing API (`travelMode=truck`, `vehicleWeight` converted from `lb` to `kg`).
- **Place Autocomplete & Geocoding**: Origin and destination search powered by the TomTom Search API via backend endpoints.
- **ETA Weather Checkpoints**: Samples checkpoints every **10**, **25**, or **50** miles along each route, calculates ETA at every checkpoint, and fetches hourly forecasts from **Open-Meteo** (`mph` wind, `inch` rain/snow).
- **Risk & Load Rules**: Pure, tested risk classification across Wind (sustained speed), Rain, and Snow with truck load overrides (`>30,000 lb` and `>40,000 lb`) and `"unknown"` handling for missing forecast data.
- **Best Route Recommendation**: Ranks routes by fewest `No Travel` miles, fewest `Severe` miles, fewest `High` miles, lowest average risk, and shortest travel time.
- **Interactive MapLibre Map**: Displays all 3 routes, color-coded checkpoints, interactive popups with weather & ETA breakdowns, and route summary cards.
- **0–48h Corridor Heatmap**: Pre-computes a 49-hour (`+0h` to `+48h`) spatial corridor risk matrix per route search so scrubbing or playing the forecast slider updates the MapLibre heatmap smoothly with **zero API calls on slider move**.

## Risk Rules & Assumptions
| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| **Wind (sustained)** | `< 25 mph` | `25–34 mph` | `35–44 mph` | `45–54 mph` | `>= 55 mph` |
| **Rain** | `< 0.10 in/hr` | `0.10–0.25 in/hr` | `0.25–0.50 in/hr` | `0.50–1.00 in/hr` | `> 1.00 in/hr` |
| **Snow** | `< 0.5 in/hr` | `0.5–1.0 in/hr` | `1.0–2.0 in/hr` | `2.0–3.0 in/hr` | `> 3.0 in/hr` |

- **Load Overrides**:
  - Wind `>= 55 mph` → `No Travel` for any load
  - Wind `45–54 mph` + load `> 30,000 lb` → `No Travel`
  - Wind `35–44 mph` + load `> 40,000 lb` → `Severe`
- **Boundary Values**: Exact boundaries map to the higher risk level, except Rain `1.00 in/hr` and Snow `3.0 in/hr` stay `Severe`.
- **Missing Forecasts**: Missing hours or fields are classified as `"unknown"` (never `Low`).

See [SPEC.md](SPEC.md) for the full product specification and risk assumptions.

## Architecture
- `/backend` — Django + Django REST Framework (`config` project, `routing` app)
  - `routing/risk.py` — pure, side-effect-free classification, mileage attribution, and ranking functions
  - `routing/services/tomtom.py` — TomTom geocoding and truck routing client
  - `routing/services/checkpoints.py` — polyline distance & ETA checkpoint sampler
  - `routing/services/weather.py` — batched Open-Meteo hourly forecast client
  - `routing/services/heatmap.py` — 0–48h deduplicated corridor heatmap builder
- `/frontend` — React + Vite + MapLibre GL JS

## Local Development

### 1. Backend (`/backend`)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set your TomTom API key in `backend/.env`:
```env
TOMTOM_API_KEY=your_tomtom_api_key_here
```

Start the Django API server:
```bash
python manage.py runserver 8000
```

### 2. Frontend (`/frontend`)
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## Running Tests
- **Backend unit tests**:
  ```bash
  backend/.venv/Scripts/python.exe backend/manage.py test routing -v 2
  ```
- **Frontend tests & production build**:
  ```bash
  cd frontend
  npm test
  npm run build
  ```

## API Endpoints
- `GET /api/health/` — Health check (`{"status": "ok"}`)
- `GET /api/geocode/?q=<query>` — TomTom place/address candidates
- `POST /api/routes/` — Evaluates up to 3 truck routes, ETA checkpoint weather, route ranking, and 0–48h `corridor_heatmap`

## Deployment (Render + Vercel)

### Backend on Render
1. Push this repository to GitHub.
2. In Render, click **New +** -> **Blueprint** (to use [render.yaml](render.yaml)) or **Web Service** with root directory `backend`.
3. Set environment variables:
   - `TOMTOM_API_KEY` = your TomTom API key
   - `CORS_ALLOWED_ORIGINS` = your deployed Vercel URL (e.g. `https://spotter-truck-router.vercel.app`)
   - `DJANGO_SECRET_KEY` = auto-generated strong secret
   - `DJANGO_DEBUG` = `False`
   - `DJANGO_ALLOWED_HOSTS` = `.onrender.com`

### Frontend on Vercel
1. Import the GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Add environment variable:
   - `VITE_API_BASE_URL` = your Render backend URL (e.g. `https://spotter-truck-router-api.onrender.com`)
3. Deploy (uses [frontend/vercel.json](frontend/vercel.json)).
4. Update `CORS_ALLOWED_ORIGINS` on Render if your final Vercel domain changed, then redeploy Render.
