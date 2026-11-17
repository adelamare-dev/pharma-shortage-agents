"""Download the BDPM files and the EDQM CEP export into a dated snapshot directory.

Files are written exactly as downloaded (no decoding) so the sha256 recorded in
`manifest.json` stays meaningful.

Run from `agent/`:
`uv run python scripts/collect_snapshot.py --out ../data/snapshots --source-updated YYYY-MM-DD`
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path

BDPM_BASE = "https://base-donnees-publique.medicaments.gouv.fr/download/file/"
BDPM_FILES = (
    "CIS_bdpm.txt",
    "CIS_COMPO_bdpm.txt",
    "CIS_GENER_bdpm.txt",
    "CIS_CIP_Dispo_Spec.txt",
    "CIS_MITM.txt",
)
CEP_URL = "https://extranet.edqm.eu/4DLink1/4DCGI/EXPORT_WEB_CEP.txt"
SOURCES = {**{name: BDPM_BASE + name for name in BDPM_FILES}, "EXPORT_WEB_CEP.txt": CEP_URL}


def collect(
    out_root: Path,
    today: date,
    fetch: Callable[[str], bytes],
    *,
    source_updated: date | None = None,
) -> Path:
    """Fetch every source into `out_root/<today>/` and write `manifest.json`.

    The folder appears only once complete; on any failure nothing is left behind.
    """
    out = Path(out_root) / today.isoformat()
    # Written beside the final folder and renamed last: a failed download never leaves a dated folder behind.
    partial = Path(out_root) / f".{today.isoformat()}.partial"
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir(parents=True)
    try:
        hashes: dict[str, str] = {}
        for name, url in SOURCES.items():
            data = fetch(url)
            (partial / name).write_bytes(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        manifest = {
            "snapshotDate": today.isoformat(),
            "sourceUpdated": source_updated.isoformat() if source_updated else None,
            "files": hashes,
        }
        text = json.dumps(manifest, indent=2) + "\n"
        (partial / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
        partial.rename(out)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return out


def _http_fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "pharma-shortage-agents-demo"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("../data/snapshots"))
    parser.add_argument("--source-updated", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    out = collect(args.out, date.today(), _http_fetch, source_updated=args.source_updated)
    print(f"Snapshot written to {out}")


if __name__ == "__main__":
    main()
