# SwaraSadhana

SwaraSadhana is a Carnatic swara pitch-accuracy training and sadhana platform featuring:

1. **Streamlit Web Studio** (`app.py`) — desktop/web practice studio with live pitch visualization, WAV/MP3 uploads, dashboard, history, and progress tracking.
2. **Flask Cloud Sync API** (`flask_backend/`) — REST & JWT authentication/synchronization backend sharing the SQLite data layer (`database.py`).
3. **Offline-First Android Application** (`mobile_app/`) — React + TypeScript + Vite + Capacitor Android app supporting offline SQLite accounts, live microphone YIN pitch detection, offline audio file analysis, local history/progress, and cloud sync when online.

---

## Repository Structure

```text
.
├── app.py                     # Streamlit desktop/web application entry point
├── audio_processing.py        # WAV/MP3 ingestion, mono downmix, silence & clipping checks
├── auth_ui.py                 # Streamlit login / signup / password reset views
├── curriculum_data.py         # Curriculum catalog & reference synthesis helpers
├── dashboard_ui.py            # Streamlit practice summary & recent history view
├── database.py                # Shared SQLite schema, PBKDF2 auth & sync deduplication
├── evaluation.py              # Pitch accuracy, cents deviation & stability scoring
├── history_ui.py              # Practice history & audio playback view
├── input_validation.py        # Singing vs. silence / speech validation
├── pitch_estimation.py        # pYIN / YIN fundamental frequency tracking
├── profile_ui.py              # User profile & Shruti preferences
├── progress_ui.py             # Accuracy trends & Swara mastery analytics
├── reference_mapping.py       # Sharp-only Kattai/Shruti frequencies & Swara ratios
├── theme.py                   # Midnight navy / purple / gold UI palette
├── visualization.py           # Plotly & pitch contour charts
├── components/mic_recorder/   # Streamlit HTML5 Web Audio mic component
├── config/evaluation.json     # Scoring & validation thresholds
├── data/swara_references.csv  # Carnatic reference ratios table
├── assets/                    # SVG branding assets
├── flask_backend/             # Flask cloud synchronization & JWT authentication API
│   ├── app.py                 # WSGI/Flask factory (`create_app`, `app`)
│   ├── Procfile               # Gunicorn startup command
│   ├── render.yaml            # Blueprint copy for reference
│   ├── requirements.txt       # Lean Python dependencies for Render deployment
│   └── .env.example           # Backend environment template
├── mobile_app/                # React + Vite + Capacitor Android application
│   ├── src/                   # UI pages, YIN DSP (`audio/pitchEngine.ts`), SQLite, sync
│   ├── android/               # Native Android Capacitor project
│   ├── capacitor.config.ts    # Capacitor native app configuration
│   ├── vite.config.ts         # Vite bundler configuration
│   ├── package.json           # Frontend dependencies & scripts
│   └── .env.example           # Frontend `VITE_API_BASE_URL` template
├── tests/                     # Pytest test suite (web app, DSP, DB & Flask API)
├── render.yaml                # Root Render Blueprint configuration
└── requirements.txt           # Streamlit application Python dependencies
```

---

## Running Locally

### 1. Streamlit Web Application
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```
Open `http://localhost:8501`.

### 2. Flask Cloud Sync Backend
```powershell
pip install -r flask_backend/requirements.txt
gunicorn --chdir . flask_backend.app:app --bind 0.0.0.0:5000 --workers 2
```
Health check: `GET /api/health` returns `{"status": "ok", "service": "swarasadhana-api"}`.

### 3. React + Vite & Capacitor Android App
```powershell
cd mobile_app
npm install
npm test
npm run build
npx cap sync android
```
Set `VITE_API_BASE_URL` in `mobile_app/.env.production` to your deployed HTTPS Flask URL before building production APKs.

---

## Testing

- **Python / Backend / DSP / Database tests**:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Mobile Offline DSP, Auth & Sync tests**:
  ```powershell
  cd mobile_app
  npm test
  ```

---

## Render Deployment Configuration

The root [render.yaml](render.yaml) configures:
- **Build Command**: `pip install -r flask_backend/requirements.txt`
- **Start Command**: `gunicorn --chdir . flask_backend.app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60`
- **Health Check**: `/api/health`
- **Environment Variables**: `JWT_SECRET_KEY`, `SWARASADHANA_DB_PATH`, `CORS_ORIGINS`

> Never commit `.env`, `.db` databases, `.keystore` files, `keystore.properties`, or compiled `__pycache__/*.pyc` artifacts.
