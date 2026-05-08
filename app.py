"""
GPU Compare – Flask Backend
============================
Endpoints:
  GET  /api/gpus              list all GPUs (with optional search/filter)
  GET  /api/gpus/<id>         single GPU detail
  POST /api/crawl             trigger a crawl job (background)
  GET  /api/crawl/status      job status
  GET  /api/compare?ids=1,2,3 compare N GPUs side-by-side

Run:
    python app.py

Config via .env:
    DATABASE_URL=postgresql://user:pass@localhost:5432/gpudb
    PORT=5000
    DEBUG=true
"""

import os
import threading
import logging
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, jsonify, request, render_template
from flask_cors import CORS
from sqlalchemy import or_

from models import db, GPU
from crawler import crawl_all

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
#  App factory
# ──────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app)

    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/gpudb",
    )
    app.config["SQLALCHEMY_DATABASE_URI"] = db_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()

    return app


app = create_app()

# ──────────────────────────────────────────────
#  Crawl job state
# ──────────────────────────────────────────────

crawl_state = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "count": 0,
    "error": None,
}


def _run_crawl(max_gpus: int = 80):
    crawl_state.update({"running": True, "started_at": datetime.utcnow().isoformat(),
                         "finished_at": None, "count": 0, "error": None})
    try:
        gpus_data = crawl_all(max_gpus=max_gpus)
        with app.app_context():
            for data in gpus_data:
                name = data.get("name")
                if not name:
                    continue
                gpu = GPU.query.filter_by(name=name).first() or GPU()
                for key, val in data.items():
                    if hasattr(gpu, key) and val is not None:
                        setattr(gpu, key, val)
                gpu.updated_at = datetime.utcnow()
                db.session.add(gpu)
            db.session.commit()
        crawl_state["count"] = len(gpus_data)
        logger.info("Crawl finished: %d GPUs saved", len(gpus_data))
    except Exception as exc:
        logger.exception("Crawl error: %s", exc)
        crawl_state["error"] = str(exc)
    finally:
        crawl_state["running"] = False
        crawl_state["finished_at"] = datetime.utcnow().isoformat()


# ──────────────────────────────────────────────
#  Routes – API
# ──────────────────────────────────────────────

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/gpus")
def list_gpus():
    """
    Query params:
      q        – name search
      brand    – NVIDIA / AMD / Intel
      min_vram – float GB
      max_tdp  – int watt
      sort     – name|vram_gb|fp32_tflops|passmark_score (default: name)
      order    – asc|desc (default: asc)
      page     – int (default: 1)
      per_page – int (default: 50, max: 200)
    """
    q = request.args.get("q", "").strip()
    brand = request.args.get("brand", "").strip()
    min_vram = request.args.get("min_vram", type=float)
    max_tdp = request.args.get("max_tdp", type=int)
    sort_col = request.args.get("sort", "name")
    order = request.args.get("order", "asc")
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 50, type=int), 200)

    query = GPU.query

    if q:
        query = query.filter(GPU.name.ilike(f"%{q}%"))
    if brand:
        query = query.filter(GPU.brand.ilike(brand))
    if min_vram is not None:
        query = query.filter(GPU.vram_gb >= min_vram)
    if max_tdp is not None:
        query = query.filter(GPU.tdp_watt <= max_tdp)

    # Sorting
    allowed_sort = {"name", "vram_gb", "fp32_tflops", "passmark_score",
                    "tdp_watt", "boost_clock_mhz", "release_year"}
    if sort_col not in allowed_sort:
        sort_col = "name"
    col = getattr(GPU, sort_col)
    query = query.order_by(col.desc() if order == "desc" else col.asc())

    total = query.count()
    gpus = query.offset((page - 1) * per_page).limit(per_page).all()

    return jsonify({
        "total": total,
        "page": page,
        "per_page": per_page,
        "data": [g.to_dict() for g in gpus],
    })


@app.get("/api/gpus/<int:gpu_id>")
def get_gpu(gpu_id: int):
    gpu = GPU.query.get_or_404(gpu_id)
    return jsonify(gpu.to_dict())


@app.get("/api/compare")
def compare_gpus():
    """
    ?ids=1,2,3  →  returns list of GPUs with same fields for side-by-side compare
    """
    raw = request.args.get("ids", "")
    ids = [int(x) for x in raw.split(",") if x.strip().isdigit()]
    if not ids or len(ids) > 6:
        return jsonify({"error": "Provide 2–6 GPU ids"}), 400

    gpus = GPU.query.filter(GPU.id.in_(ids)).all()
    return jsonify({"data": [g.to_dict() for g in gpus]})


@app.get("/api/brands")
def brands():
    rows = db.session.query(GPU.brand).distinct().all()
    return jsonify([r[0] for r in rows if r[0]])


@app.get("/api/stats")
def stats():
    total = GPU.query.count()
    nvidia = GPU.query.filter_by(brand="NVIDIA").count()
    amd = GPU.query.filter_by(brand="AMD").count()
    intel = GPU.query.filter_by(brand="Intel").count()
    return jsonify({"total": total, "NVIDIA": nvidia, "AMD": amd, "Intel": intel})


# ──────────────────────────────────────────────
#  Crawl control
# ──────────────────────────────────────────────

@app.post("/api/crawl")
def start_crawl():
    if crawl_state["running"]:
        return jsonify({"error": "Crawl already running"}), 409
    max_gpus = request.json.get("max_gpus", 80) if request.is_json else 80
    thread = threading.Thread(target=_run_crawl, args=(max_gpus,), daemon=True)
    thread.start()
    return jsonify({"message": "Crawl started", "max_gpus": max_gpus}), 202


@app.get("/api/crawl/status")
def crawl_status():
    return jsonify(crawl_state)


# ──────────────────────────────────────────────
#  Run
# ──────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
