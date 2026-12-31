"""Observed regional harvest medians for retrospective lead-time reporting only.

Transcribed from the Céré’Obs chart on page 1 of Agreste Île-de-France,
August 2021 (2020 and 2021 columns), and Table 1 on page 3 of the 2025
regional review (2025 harvest column). Five-year averages are excluded.
The dates describe Île-de-France, not each department or the whole country.
Never use them as predictors, cutoffs or filters for a forecast.
"""

from typing import Any

_BASE = "https://driaaf.ile-de-france.agriculture.gouv.fr/IMG/pdf/"
_BULLETIN = _BASE + "2021_08_conjoncture_agricole_Ile-de-France_cle0bd5ed.pdf"
_REVIEW = _BASE + "bilan_agricole_2025_idf.pdf"
_DATES = {
    "wheat": (
        ("2020-07-11", _BULLETIN, 1),
        ("2021-07-27", _BULLETIN, 1),
        ("2025-07-12", _REVIEW, 3),
    ),
    "maize": (("2025-10-09", _REVIEW, 3),),
}


def calendar(crop: str) -> dict[str, Any] | None:
    """Return only directly documented crop-years, without filling gaps."""
    if crop not in _DATES:
        return None
    return dict(
        region="11",
        name="Île-de-France",
        label="Date médiane de récolte régionale (50 %) · FranceAgriMer, Céré’Obs",
        records=[
            dict(year=int(date[:4]), date=date, url=url, page=page)
            for date, url, page in _DATES[crop]
        ],
    )
