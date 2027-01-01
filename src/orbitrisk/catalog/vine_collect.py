"""Complete the four-month Sentinel-2 cache in the neighbouring vineyard windows."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.error import HTTPError

from orbitrisk.catalog import dated_assets, dated_collect, season_collect

Data = dict[str, Any]
# Fixed windows, independent of yields. The data builder also checks every
# annual mask in all 90 windows to catch any additional eligible sites.
NEIGHBOURS: dict[str, tuple[int, ...]] = {
    code: (1, 2) for code in ("11", "17", "32", "33", "34", "49", "84")
}
NEIGHBOURS["37"] = (2,)
CENTRES = ("33", "34", "11", "30", "84", "21", "17", "49", "32", "37")
MONTHS = (3, 4, 5, 6)


def slots(code: str, year: int, grid: Data) -> dict[tuple[int, int], Data]:
    path = season_collect.ROOT / f"{code}-{year}" / "index.json"
    items = json.loads(path.read_bytes())
    selection = season_collect.select(items, year, grid)
    if not selection or len(selection) != len(items):
        raise ValueError(f"{path} · Catalogue incohérent.")
    return {k: v for k, v in selection.items() if k[0] in MONTHS}


def collect(code: str, year: int, grid: Data, m: int, h: int, item: Data) -> None:
    dated_assets.collect(item, month=m)
    positions = NEIGHBOURS.get(code, ())
    if positions:
        dated_collect.collect(code, year, grid, h, item, month=m, positions=positions)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=5, choices=range(1, 17))
    jobs = {}
    with ThreadPoolExecutor(max_workers=cli.parse_args().workers) as pool:
        for (code, year), grid in sorted(
            season_collect.grids(fields=True).items(), key=lambda i: (-i[0][1], i[0][0])
        ):
            if code in CENTRES or code in NEIGHBOURS:
                for (m, h), item in sorted(slots(code, year, grid).items()):
                    jobs[pool.submit(collect, code, year, grid, m, h, item)] = (code, year, m, h)
        failed = []
        for job in as_completed(jobs):
            try:
                job.result()
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    for waiting in jobs:
                        waiting.cancel()
                    raise
                failed.append(jobs[job])
                print("ERROR", jobs[job], str(exc)[:150], flush=True)
    if failed:
        raise SystemExit(f"Échecs à relancer {failed}")
    print("Séries vérifiées", len(jobs))


if __name__ == "__main__":
    main()
