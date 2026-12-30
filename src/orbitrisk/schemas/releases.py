"""Immutable metadata for dated vector releases, independent of the database."""

from datetime import date
from hashlib import file_digest
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class VectorRelease(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    commune: str = Field(pattern=r"^[0-9A-Z]{5}$")
    edition: date
    layer: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    url: HttpUrl
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    feature_count: int = Field(ge=0)

    def verify_file(self, path: Path) -> None:
        with path.open("rb") as stream:
            actual = file_digest(stream, "sha256").hexdigest()
        if actual != self.sha256:
            raise ValueError(f"Unexpected source digest for {path.name}")


class ReleaseManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    releases: tuple[VectorRelease, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_releases(self) -> Self:
        keys = {(r.commune, r.edition, r.layer) for r in self.releases}
        if len(keys) != len(self.releases):
            raise ValueError("Duplicate commune, edition and layer")
        return self
