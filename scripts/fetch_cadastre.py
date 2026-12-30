"""Fetch the pinned pilot archives. Never overwrite an existing local file."""

from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from orbitrisk.cadastre.loader import archive_path
from orbitrisk.schemas.releases import ReleaseManifest

ROOT = Path("data/raw/cadastre")


def main() -> None:
    manifest = ReleaseManifest.model_validate_json(
        Path("examples/cadastre_pilot.json").read_bytes()
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    for release in manifest.releases:
        path = archive_path(ROOT, release)
        if path.exists():
            release.verify_file(path)
            continue
        if release.url.scheme != "https" or release.url.host != "cadastre.data.gouv.fr":
            raise ValueError("Unexpected archive host")
        with NamedTemporaryFile(dir=ROOT) as temp:
            with urlopen(str(release.url), timeout=90) as response:
                copyfileobj(response, temp)
            temp.flush()
            candidate = Path(temp.name)
            release.verify_file(candidate)
            path.hardlink_to(candidate)
        print(path)


if __name__ == "__main__":
    main()
