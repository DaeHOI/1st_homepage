"""
GPU Crawler
-----------
Sources:
  1. TechPowerUp GPU Database  https://www.techpowerup.com/gpu-specs/
  2. Nanoreview                 https://nanoreview.net/en/gpu-list

Run standalone:
    python crawler.py

Or call crawl_all() from the Flask app.
"""

import re
import time
import logging
from datetime import datetime

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# ─────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────

def _get(url: str, retries: int = 3, delay: float = 2.0) -> BeautifulSoup | None:
    for attempt in range(retries):
        try:
            resp = SESSION.get(url, timeout=15)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "lxml")
        except Exception as exc:
            logger.warning("GET %s failed (attempt %d): %s", url, attempt + 1, exc)
            time.sleep(delay * (attempt + 1))
    return None


def _parse_int(text: str | None) -> int | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d]", "", text)
    return int(cleaned) if cleaned else None


def _parse_float(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", text)
    try:
        return float(cleaned)
    except ValueError:
        return None


# ─────────────────────────────────────────────
#  TechPowerUp GPU DB
# ─────────────────────────────────────────────

TPU_BASE = "https://www.techpowerup.com"
TPU_LIST = "https://www.techpowerup.com/gpu-specs/"

# Only crawl modern GPUs (RTX 30/40, RX 6000/7000, Arc)
TPU_FILTER_PARAMS = "?mfr=AMD,NVIDIA,Intel&released=2020,2021,2022,2023,2024&mobile=No&workstation=No&server=No&igp=No&sort=Name"


def _tpu_list_urls(max_gpus: int = 100) -> list[str]:
    """Return a list of per-GPU detail page URLs from TechPowerUp."""
    url = TPU_LIST + TPU_FILTER_PARAMS
    soup = _get(url)
    if not soup:
        return []

    links = []
    for a in soup.select("table.processors a"):
        href = a.get("href", "")
        if "/gpu-specs/" in href and href.endswith(".html"):
            full = TPU_BASE + href if href.startswith("/") else href
            if full not in links:
                links.append(full)
        if len(links) >= max_gpus:
            break
    logger.info("TechPowerUp: found %d GPU pages", len(links))
    return links


def _tpu_parse_gpu(url: str) -> dict | None:
    """Parse a single TechPowerUp GPU detail page."""
    soup = _get(url)
    if not soup:
        return None

    data: dict = {"source_url": url}

    # Name
    h1 = soup.find("h1", class_="gpudb-name")
    if not h1:
        h1 = soup.find("h1")
    data["name"] = h1.get_text(strip=True) if h1 else None

    # Brand
    if data.get("name"):
        name_lower = data["name"].lower()
        if "radeon" in name_lower or "rx " in name_lower:
            data["brand"] = "AMD"
        elif "geforce" in name_lower or "rtx" in name_lower or "gtx" in name_lower:
            data["brand"] = "NVIDIA"
        elif "arc" in name_lower or "intel" in name_lower:
            data["brand"] = "Intel"
        else:
            data["brand"] = "Unknown"

    # Spec table  – rows are <dl> or <table> depending on page version
    spec_map: dict[str, str] = {}
    for dl in soup.select("div.gpudb-dd dl"):
        dt = dl.find("dt")
        dd = dl.find("dd")
        if dt and dd:
            spec_map[dt.get_text(strip=True).lower()] = dd.get_text(strip=True)

    # fallback: look for any table rows labelled with specs
    if not spec_map:
        for row in soup.select("table tr"):
            cells = row.find_all(["th", "td"])
            if len(cells) >= 2:
                key = cells[0].get_text(strip=True).lower()
                val = cells[1].get_text(strip=True)
                spec_map[key] = val

    def _spec(key: str) -> str | None:
        for k, v in spec_map.items():
            if key in k:
                return v
        return None

    data["architecture"] = _spec("architecture") or _spec("gpu")
    data["release_year"] = _parse_int(_spec("release date") or _spec("launched"))
    data["vram_gb"] = _parse_float(_spec("memory size"))
    data["vram_type"] = _spec("memory type")
    data["vram_bus_width"] = _parse_int(_spec("memory bus"))
    data["base_clock_mhz"] = _parse_int(_spec("base clock"))
    data["boost_clock_mhz"] = _parse_int(_spec("boost clock"))
    data["tdp_watt"] = _parse_int(_spec("tdp") or _spec("thermal design"))
    data["transistors_billion"] = _parse_float(_spec("transistors"))
    data["die_size_mm2"] = _parse_int(_spec("die size"))
    data["process_node"] = _spec("process")

    shaders = _spec("shaders")
    if shaders:
        n = _parse_int(shaders)
        if data.get("brand") == "NVIDIA":
            data["cuda_cores"] = n
        else:
            data["stream_processors"] = n

    data["memory_bandwidth_gbps"] = _parse_float(_spec("memory bandwidth"))
    data["fp32_tflops"] = _parse_float(_spec("fp32 (float)") or _spec("compute"))

    return data if data.get("name") else None


def crawl_techpowerup(max_gpus: int = 100) -> list[dict]:
    urls = _tpu_list_urls(max_gpus)
    results = []
    for i, url in enumerate(urls):
        logger.info("[TechPowerUp] %d/%d  %s", i + 1, len(urls), url)
        gpu = _tpu_parse_gpu(url)
        if gpu:
            results.append(gpu)
        time.sleep(1.5)   # polite crawl delay
    logger.info("TechPowerUp: scraped %d GPUs", len(results))
    return results


# ─────────────────────────────────────────────
#  Nanoreview – benchmark scores
# ─────────────────────────────────────────────

NR_LIST = "https://nanoreview.net/en/gpu-list/rating"


def _nr_slug(name: str) -> str:
    """Convert GPU name to nanoreview URL slug."""
    slug = name.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
    return slug


def crawl_nanoreview_scores(gpu_names: list[str]) -> dict[str, dict]:
    """
    For each GPU name, fetch Nanoreview and return benchmark scores.
    Returns mapping  name -> {userbenchmark_score, passmark_score, ...}
    """
    scores: dict[str, dict] = {}

    # First, grab the main list page to get proper slugs
    soup = _get(NR_LIST)
    if not soup:
        logger.warning("Nanoreview: could not load list page")
        return scores

    # Build slug → display_name mapping from the list
    slug_map: dict[str, str] = {}
    for a in soup.select("a.item-name"):
        href = a.get("href", "")
        m = re.search(r"/gpu/([^/]+)", href)
        if m:
            slug_map[m.group(1)] = a.get_text(strip=True)

    for gpu_name in gpu_names:
        # Find the best matching slug
        name_lower = gpu_name.lower()
        best_slug = None
        best_score = 0
        for slug, display in slug_map.items():
            # simple token overlap score
            tokens = set(re.findall(r"\w+", display.lower()))
            query_tokens = set(re.findall(r"\w+", name_lower))
            overlap = len(tokens & query_tokens)
            if overlap > best_score:
                best_score = overlap
                best_slug = slug

        if not best_slug or best_score < 2:
            logger.debug("Nanoreview: no match for '%s'", gpu_name)
            continue

        detail_url = f"https://nanoreview.net/en/gpu/{best_slug}"
        detail_soup = _get(detail_url)
        if not detail_soup:
            continue

        gpu_scores: dict = {}

        # Nanoreview overall score
        score_el = detail_soup.select_one("div.overall-score span.value")
        if score_el:
            gpu_scores["userbenchmark_score"] = _parse_float(score_el.get_text())

        # Individual benchmark rows
        for row in detail_soup.select("div.benchmark-item"):
            label_el = row.select_one(".benchmark-label")
            val_el = row.select_one(".benchmark-value")
            if label_el and val_el:
                label = label_el.get_text(strip=True).lower()
                val_text = val_el.get_text(strip=True)
                if "passmark" in label:
                    gpu_scores["passmark_score"] = _parse_int(val_text)
                elif "time spy" in label or "3dmark" in label:
                    gpu_scores["time_spy_score"] = _parse_int(val_text)

        if gpu_scores:
            scores[gpu_name] = gpu_scores
            logger.info("Nanoreview: scores for '%s': %s", gpu_name, gpu_scores)

        time.sleep(1.0)

    return scores


# ─────────────────────────────────────────────
#  Main entry point
# ─────────────────────────────────────────────

def crawl_all(max_gpus: int = 80) -> list[dict]:
    """Crawl specs from TechPowerUp, then enrich with Nanoreview scores."""
    gpus = crawl_techpowerup(max_gpus)

    names = [g["name"] for g in gpus if g.get("name")]
    scores = crawl_nanoreview_scores(names)

    for gpu in gpus:
        name = gpu.get("name", "")
        if name in scores:
            gpu.update(scores[name])

    return gpus


if __name__ == "__main__":
    import json

    results = crawl_all(max_gpus=20)
    print(json.dumps(results[:3], indent=2, default=str))
    print(f"\nTotal crawled: {len(results)}")
