"""Pre-collect reports for a watchlist of places on a schedule, to build a history dataset.

  python -m app.collector                         # one pass over data/watchlist.csv
  python -m app.collector --interval 900          # every 15 minutes until stopped
  python -m app.collector --watchlist my.csv --no-vision

Watchlist CSV columns: name,latitude,longitude[,country]
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import logging
import time
from pathlib import Path

import httpx

from app.config import ROOT, get_settings
from app.models import Place
from app.service import ConditionsService
from app.storage import Store

log = logging.getLogger("collector")


def load_watchlist(path: Path) -> list[Place]:
    with open(path, newline="") as f:
        return [
            Place(name=r["name"], latitude=float(r["latitude"]), longitude=float(r["longitude"]),
                  country=r.get("country") or None)
            for r in csv.DictReader(f)
        ]


async def run_once(svc: ConditionsService, places: list[Place], with_vision: bool, concurrency: int = 4) -> int:
    sem = asyncio.Semaphore(concurrency)
    ok = 0

    async def one(p: Place):
        nonlocal ok
        async with sem:
            try:
                r = await svc.report(p, with_vision=with_vision, origin="collector")
                ok += 1
                log.info("%-20s %-28s cams=%d agreement=%s", p.name, r.consensus.headline,
                         r.coverage.cameras_found, r.consensus.agreement)
            except Exception:
                log.exception("failed: %s", p.name)

    await asyncio.gather(*[one(p) for p in places])
    return ok


async def main_async(args) -> None:
    s = get_settings()
    places = load_watchlist(Path(args.watchlist))
    async with httpx.AsyncClient(timeout=s.http_timeout_s, headers={"User-Agent": s.user_agent}) as http:
        svc = ConditionsService(s, http, Store(s.db_path))
        while True:
            t0 = time.monotonic()
            n = await run_once(svc, places, with_vision=not args.no_vision)
            log.info("pass complete: %d/%d places in %.1fs", n, len(places), time.monotonic() - t0)
            if not args.interval:
                break
            svc.cache = type(svc.cache)()  # fresh data each pass
            await asyncio.sleep(max(0, args.interval - (time.monotonic() - t0)))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--watchlist", default=str(ROOT / "data" / "watchlist.csv"))
    ap.add_argument("--interval", type=int, default=0, help="seconds between passes (0 = run once)")
    ap.add_argument("--no-vision", action="store_true", help="skip camera AI (saves API cost)")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
