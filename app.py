from __future__ import annotations

import base64
import csv
import io
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np
from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:  # pragma: no cover - app still runs; export route reports the issue.
    SimpleDocTemplate = None


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "instance" / "qrshield.sqlite3"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}
HAS_NESTED_TEMPLATES = (BASE_DIR / "templates").exists()
HAS_NESTED_STATIC = (BASE_DIR / "static").exists()

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy", "shorturl.at"}
SUSPICIOUS_KEYWORDS = {
    "login",
    "verify",
    "account",
    "update",
    "bank",
    "wallet",
    "payment",
    "reward",
    "prize",
    "free",
    "crypto",
    "bitcoin",
    "bonus",
    "gift",
}


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder="templates" if HAS_NESTED_TEMPLATES else ".",
        static_folder="static" if HAS_NESTED_STATIC else ".",
        static_url_path="/static",
    )
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
    init_db()

    @app.context_processor
    def inject_asset_paths():
        return {"nested_static": HAS_NESTED_STATIC}

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/dashboard")
    def dashboard():
        return render_template("dashboard.html", stats=get_stats(), recent=get_history(limit=6))

    @app.get("/scan")
    def scan():
        return render_template("scan.html")

    @app.get("/results/<int:scan_id>")
    def results(scan_id: int):
        record = get_scan(scan_id)
        if not record:
            return redirect(url_for("scan"))
        return render_template("results.html", record=record)

    @app.get("/history")
    def history():
        query = request.args.get("q", "").strip()
        threat = request.args.get("threat", "").strip()
        sort = request.args.get("sort", "newest")
        return render_template(
            "history.html",
            records=get_history(query=query, threat=threat, sort=sort),
            query=query,
            threat=threat,
            sort=sort,
        )

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.get("/settings")
    def settings():
        return render_template("settings.html")

    @app.post("/api/decode-frame")
    def decode_frame():
        payload = request.get_json(silent=True) or {}
        image_data = payload.get("image", "")
        content = decode_base64_frame(image_data)
        if not content:
            return jsonify({"ok": False, "message": "No QR code detected yet. Keep the code inside the frame."}), 422
        return jsonify(save_scan_response(content, "Camera"))

    @app.post("/api/decode-upload")
    def decode_upload():
        uploaded = request.files.get("qr_image")
        if not uploaded or not uploaded.filename:
            return jsonify({"ok": False, "message": "Please choose a PNG, JPG, or JPEG image."}), 400
        if not allowed_file(uploaded.filename):
            return jsonify({"ok": False, "message": "Only PNG, JPG, and JPEG images are supported."}), 400
        data = np.frombuffer(uploaded.read(), np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        content = decode_image(image)
        if not content:
            return jsonify({"ok": False, "message": "OpenCV could not decode a QR code from this image."}), 422
        return jsonify(save_scan_response(content, "Upload"))

    @app.post("/history/delete/<int:scan_id>")
    def delete_history(scan_id: int):
        with get_conn() as conn:
            conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
        return redirect(url_for("history"))

    @app.post("/history/clear")
    def clear_history():
        with get_conn() as conn:
            conn.execute("DELETE FROM scans")
        return redirect(url_for("history"))

    @app.get("/export/csv")
    def export_csv():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Date", "Time", "QR Content", "URL", "Verdict", "Risk Score", "Threat Level", "Reasons", "Source"])
        for row in get_history():
            writer.writerow([
                row["date"],
                row["time"],
                row["qr_content"],
                row["url"],
                row["verdict"],
                row["risk_score"],
                row["threat_level"],
                row["reasons"],
                row["source"],
            ])
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=qrshield-history.csv"},
        )

    @app.get("/export/pdf")
    def export_pdf():
        if SimpleDocTemplate is None:
            return "PDF export requires reportlab. Install dependencies from requirements.txt.", 500
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=24, leftMargin=24, topMargin=28, bottomMargin=24)
        styles = getSampleStyleSheet()
        elements = [Paragraph("QRShield AI Scan History", styles["Title"]), Spacer(1, 14)]
        data = [["Date", "Time", "Verdict", "Risk", "Threat", "Source", "URL / Content"]]
        for row in get_history():
            data.append([
                row["date"],
                row["time"],
                row["verdict"],
                str(row["risk_score"]),
                row["threat_level"],
                row["source"],
                Paragraph((row["url"] or row["qr_content"])[:90], styles["BodyText"]),
            ])
        table = Table(data, repeatRows=1, colWidths=[58, 48, 62, 38, 58, 54, 190])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#94a3b8")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
        ]))
        elements.append(table)
        doc.build(elements)
        buffer.seek(0)
        return send_file(buffer, as_attachment=True, download_name="qrshield-history.pdf", mimetype="application/pdf")

    return app


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def decode_base64_frame(image_data: str) -> str | None:
    try:
        _, encoded = image_data.split(",", 1)
        raw = base64.b64decode(encoded)
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        return decode_image(image)
    except Exception:
        return None


def decode_image(image) -> str | None:
    if image is None:
        return None
    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(image)
    return data.strip() if data else None


def analyze_qr_content(content: str) -> dict:
    parsed_url = extract_url(content)
    reasons: list[str] = []
    score = 0

    if not parsed_url:
        return {
            "verdict": "Safe",
            "risk_score": 12,
            "threat_level": "Low",
            "reasons": ["QR content does not contain a URL, so web-based quishing risk is limited."],
            "url": "",
            "url_details": {"contains_url": False},
        }

    parsed = urlparse(parsed_url)
    host = (parsed.hostname or "").lower()
    scheme = parsed.scheme.lower()
    path_query = f"{parsed.path}?{parsed.query}".lower()

    if scheme == "https":
        reasons.append("HTTPS is used, which lowers transport risk.")
        score += 5
    else:
        reasons.append("URL does not use HTTPS.")
        score += 22

    if is_ip_address(host):
        reasons.append("URL uses an IP address instead of a recognizable domain.")
        score += 22

    if host in SHORTENERS:
        reasons.append("URL uses a known shortener that can hide the destination.")
        score += 18

    keyword_hits = sorted({word for word in SUSPICIOUS_KEYWORDS if word in path_query or word in host})
    if keyword_hits:
        reasons.append(f"Suspicious keyword detected: {', '.join(keyword_hits)}.")
        score += min(24, 8 + len(keyword_hits) * 4)

    subdomain_count = max(0, len(host.split(".")) - 2)
    if subdomain_count >= 3:
        reasons.append("URL has excessive subdomains, a common deception pattern.")
        score += 14

    if len(parsed_url) > 95:
        reasons.append("URL is unusually long and harder to inspect.")
        score += 12

    if score <= 15:
        reasons.append("No major phishing indicators were found.")

    score = max(0, min(100, score))
    if score >= 60:
        threat = "High"
    elif score >= 30:
        threat = "Medium"
    else:
        threat = "Low"

    return {
        "verdict": "Suspicious" if score >= 30 else "Safe",
        "risk_score": score,
        "threat_level": threat,
        "reasons": reasons,
        "url": parsed_url,
        "url_details": {
            "contains_url": True,
            "scheme": scheme or "none",
            "domain": host or "unknown",
            "path": parsed.path or "/",
            "uses_shortener": host in SHORTENERS,
            "uses_ip": is_ip_address(host),
            "length": len(parsed_url),
            "subdomains": subdomain_count,
        },
    }


def extract_url(content: str) -> str:
    candidate = content.strip()
    if re.match(r"^https?://", candidate, flags=re.I):
        return candidate
    match = re.search(r"https?://[^\s<>'\"]+", content, flags=re.I)
    return match.group(0) if match else ""


def is_ip_address(host: str) -> bool:
    return bool(re.match(r"^(\d{1,3}\.){3}\d{1,3}$", host))


def save_scan_response(content: str, source: str) -> dict:
    analysis = analyze_qr_content(content)
    now = datetime.now()
    scan_id = save_scan(content, source, now, analysis)
    return {
        "ok": True,
        "scan_id": scan_id,
        "result_url": url_for("results", scan_id=scan_id),
        "analysis": analysis,
        "content": content,
        "source": source,
        "scan_time": now.strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_conn():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                qr_content TEXT NOT NULL,
                url TEXT,
                verdict TEXT NOT NULL,
                risk_score INTEGER NOT NULL,
                threat_level TEXT NOT NULL,
                reasons TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def save_scan(content: str, source: str, now: datetime, analysis: dict) -> int:
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO scans (date, time, qr_content, url, verdict, risk_score, threat_level, reasons, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now.strftime("%Y-%m-%d"),
                now.strftime("%H:%M:%S"),
                content,
                analysis["url"],
                analysis["verdict"],
                analysis["risk_score"],
                analysis["threat_level"],
                "; ".join(analysis["reasons"]),
                source,
                now.isoformat(timespec="seconds"),
            ),
        )
        return int(cursor.lastrowid)


def get_scan(scan_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        return dict(row) if row else None


def get_history(query: str = "", threat: str = "", sort: str = "newest", limit: int | None = None):
    sql = "SELECT * FROM scans WHERE 1=1"
    params: list[str] = []
    if query:
        sql += " AND (qr_content LIKE ? OR url LIKE ? OR reasons LIKE ?)"
        like = f"%{query}%"
        params.extend([like, like, like])
    if threat:
        sql += " AND threat_level = ?"
        params.append(threat)
    sql += " ORDER BY created_at ASC" if sort == "oldest" else " ORDER BY created_at DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(str(limit))
    with get_conn() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def get_stats() -> dict:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
        safe = conn.execute("SELECT COUNT(*) FROM scans WHERE verdict = 'Safe'").fetchone()[0]
        suspicious = conn.execute("SELECT COUNT(*) FROM scans WHERE verdict = 'Suspicious'").fetchone()[0]
        avg = conn.execute("SELECT COALESCE(AVG(risk_score), 0) FROM scans").fetchone()[0]
    return {"total": total, "safe": safe, "suspicious": suspicious, "average": round(avg, 1)}


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)

