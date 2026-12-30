"""Offline signal comparison for the archived July-August 2022 validation."""

import json
from datetime import date
from typing import Any

from orbitrisk.demo.replay import DEFAULT_REPORTS
from orbitrisk.timeseries.window import Sample, window_signal


def audit_2022() -> dict[str, Any]:
    start, end = date(2022, 7, 1), date(2022, 8, 31)
    rows = []
    for path in DEFAULT_REPORTS:
        report = json.loads(path.read_text(encoding="utf-8"))
        anchor = date.fromisoformat(report["run"]["baseline_start"])
        for parcel in report["aois"]:
            validation = parcel["validation"]
            samples = [
                Sample(date.fromisoformat(p["date"]), p["ndmi_mean"], p["quality"] == "rejected")
                for p in validation["ndmi_periods"]
            ]
            signal = window_signal(
                samples,
                start=start,
                end=end,
                anchor=anchor,
                temporal="P10D",
                alpha=0.35,
                threshold=0.15,
                min_consecutive=2,
            )
            previous = validation["validation_assessment"]
            rows.append(
                {
                    "aoi_id": parcel["aoi_id"],
                    "v1_classification": previous["classification"],
                    "v1_trigger": previous["inputs"]["trigger_candidate"],
                    "v1_periods": validation["critical_periods"],
                    "v2_trigger": bool(signal.critical_periods),
                    "v2_periods": [p.model_dump(mode="json") for p in signal.critical_periods],
                    "v2_ema_by_bucket_start": {
                        day.isoformat(): value
                        for day, value in zip(signal.period_starts, signal.smoothed, strict=True)
                    },
                    "rejected_in_export": signal.rejected_count,
                }
            )
    return {
        "method": "orbitrisk.windowed_ndmi.v2-preview",
        "window": [start.isoformat(), end.isoformat()],
        "parcels": rows,
    }
