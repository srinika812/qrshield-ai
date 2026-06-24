# QRShield AI

Premium Flask frontend and backend shell for an AI-Powered QR Quishing Detection System.

## Features

- Futuristic aurora and glassmorphism UI
- Live webcam QR scanner
- QR image upload scanner
- OpenCV QR decoding
- Heuristic quishing detection engine
- Risk score and threat level
- SQLite scan history
- Search, filter, sort, delete, and clear history
- CSV and PDF exports
- Dark and light mode
- Dashboard statistics and recent activity

## Run

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000/`.

## Publish

This is a Flask app, so publish it to a Python web host such as Render, Railway, PythonAnywhere, or a VPS. Static hosts such as GitHub Pages will not run the scanner backend or SQLite history.

### Render

1. Push this folder to a GitHub repository.
2. Go to Render and create a new Web Service.
3. Connect the repository.
4. Use these settings:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
   - Runtime: Python 3.11
5. Deploy.

The included `render.yaml`, `Procfile`, and `runtime.txt` are ready for production-style deployment.

The current detection engine is intentionally modular in `app.py` through `analyze_qr_content()`, so it can be replaced by a trained machine learning model later without changing the frontend routes.
