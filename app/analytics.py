"""Analyst views over the observation log.

  coverage      share of requests with a camera within 10 / 25 / 50 km
  latency       p50 / p95 / max of end-to-end report time
  vision_vs_*   confusion matrix + per-class precision / recall / F1 of the camera AI,
                using the weather model or the nearest METAR as the reference label

Run as a script for a text report:  python -m app.analytics
"""
from __future__ import annotations

import argparse
import math

from app.storage import Store

CLASSES = ["none", "rain", "snow"]


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 1)


def coverage(store: Store, mode: str | None = None) -> dict:
    where, params = ("WHERE mode = ?", (mode,)) if mode else ("", ())
    rows = store.query(f"SELECT nearest_camera_km, cameras_found FROM requests {where}", params)
    n = len(rows)
    def share(km: float) -> float | None:
        if not n:
            return None
        return round(sum(1 for r in rows if r["nearest_camera_km"] is not None and r["nearest_camera_km"] <= km) / n, 3)
    return {
        "requests": n,
        "share_with_camera_within_10km": share(10),
        "share_with_camera_within_25km": share(25),
        "share_with_camera_within_50km": share(50),
        "share_with_no_camera": round(sum(1 for r in rows if r["cameras_found"] == 0) / n, 3) if n else None,
        "median_cameras_per_request": _percentile([r["cameras_found"] for r in rows], 0.5),
    }


def latency(store: Store) -> dict:
    vals = [r["latency_ms"] for r in store.query("SELECT latency_ms FROM requests WHERE latency_ms IS NOT NULL")]
    return {"n": len(vals), "p50_ms": _percentile(vals, 0.5), "p95_ms": _percentile(vals, 0.95),
            "max_ms": round(max(vals), 1) if vals else None}


def freshness(store: Store) -> dict:
    vals = [r["image_age_min"] for r in store.query("SELECT image_age_min FROM observations WHERE image_age_min IS NOT NULL")]
    return {"n": len(vals), "p50_min": _percentile(vals, 0.5), "p95_min": _percentile(vals, 0.95),
            "share_older_than_60min": round(sum(1 for v in vals if v > 60) / len(vals), 3) if vals else None}


def confusion(pairs: list[tuple[str, str]]) -> dict:
    """pairs = (reference, predicted). Returns matrix[ref][pred] plus per-class metrics."""
    matrix = {r: {p: 0 for p in CLASSES} for r in CLASSES}
    for ref, pred in pairs:
        if ref in matrix and pred in matrix[ref]:
            matrix[ref][pred] += 1
    n = sum(sum(row.values()) for row in matrix.values())
    correct = sum(matrix[c][c] for c in CLASSES)
    per_class = {}
    for c in CLASSES:
        tp = matrix[c][c]
        fp = sum(matrix[r][c] for r in CLASSES if r != c)
        fn = sum(matrix[c][p] for p in CLASSES if p != c)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = 2 * prec * rec / (prec + rec) if prec and rec else None
        per_class[c] = {
            "support": tp + fn,
            "precision": round(prec, 3) if prec is not None else None,
            "recall": round(rec, 3) if rec is not None else None,
            "f1": round(f1, 3) if f1 is not None else None,
        }
    return {"n": n, "accuracy": round(correct / n, 3) if n else None, "matrix": matrix, "per_class": per_class}


def vision_agreement(store: Store, reference: str = "metar_precip") -> dict:
    if reference not in {"metar_precip", "model_precip"}:
        raise ValueError("reference must be metar_precip or model_precip")
    rows = store.query(
        f"""SELECT {reference} AS ref, vision_precip AS pred FROM observations
            WHERE vision_precip IN ('none','rain','snow') AND vision_usable = 1 AND {reference} IS NOT NULL"""
    )
    out = confusion([(r["ref"], r["pred"]) for r in rows])
    unusable = store.query(
        "SELECT COUNT(*) AS n, SUM(CASE WHEN vision_usable = 0 OR vision_precip = 'unknown' THEN 1 ELSE 0 END) AS bad "
        "FROM observations WHERE vision_model IS NOT NULL"
    )[0]
    out["reference"] = reference
    out["share_unusable_or_unknown"] = round((unusable["bad"] or 0) / unusable["n"], 3) if unusable["n"] else None
    return out


def model_vs_metar(store: Store) -> dict:
    rows = store.query("SELECT metar_precip AS ref, model_precip AS pred FROM requests "
                       "WHERE metar_precip IS NOT NULL AND model_precip IS NOT NULL")
    return confusion([(r["ref"], r["pred"]) for r in rows])


def summary(store: Store) -> dict:
    return {
        "coverage": coverage(store),
        "latency": latency(store),
        "image_freshness": freshness(store),
        "vision_vs_metar": vision_agreement(store, "metar_precip"),
        "vision_vs_model": vision_agreement(store, "model_precip"),
        "model_vs_metar": model_vs_metar(store),
        "top_places": store.query(
            "SELECT place_name, country, COUNT(*) AS requests, ROUND(AVG(cameras_found),1) AS avg_cameras "
            "FROM requests GROUP BY place_name, country ORDER BY requests DESC LIMIT 10"),
    }


def _print_matrix(title: str, m: dict) -> None:
    print(f"\n{title}  (n={m['n']}, accuracy={m['accuracy']})")
    print("ref \\ pred " + "".join(f"{c:>8}" for c in CLASSES))
    for r in CLASSES:
        print(f"{r:<11}" + "".join(f"{m['matrix'][r][p]:>8}" for p in CLASSES))
    for c, s in m["per_class"].items():
        print(f"  {c:<5} support={s['support']:<4} precision={s['precision']} recall={s['recall']} f1={s['f1']}")


def main() -> None:
    from app.config import get_settings

    ap = argparse.ArgumentParser(description="Print an analytics report from the observation log")
    ap.add_argument("--db", default=str(get_settings().db_path))
    args = ap.parse_args()
    s = summary(Store(args.db))
    print("Coverage:", s["coverage"])
    print("Latency:", s["latency"])
    print("Image freshness:", s["image_freshness"])
    _print_matrix("Camera AI vs METAR", s["vision_vs_metar"])
    _print_matrix("Camera AI vs weather model", s["vision_vs_model"])
    _print_matrix("Weather model vs METAR", s["model_vs_metar"])


if __name__ == "__main__":
    main()
