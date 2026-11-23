"""Download the BDPM files and the EDQM CEP export into a dated snapshot directory.

Files are written exactly as downloaded (no decoding) so the sha256 recorded in
`manifest.json` stays meaningful.

Run from `agent/`:
`uv run python scripts/collect_snapshot.py --out ../data/snapshots --source-updated YYYY-MM-DD`

A collection is refused when its source date does not advance past the latest snapshot's.
`--prune` (alone, without collecting) removes the snapshots beyond the two newest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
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

AVAILABILITY_FILE = "CIS_CIP_Dispo_Spec.txt"
_DATED_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class StaleSourceError(Exception):
    """The requested source date does not advance past the latest snapshot's."""


def _dated_folders(out_root: Path) -> list[Path]:
    """Folders named `YYYY-MM-DD`, oldest first; anything else is ignored."""
    root = Path(out_root)
    if not root.is_dir():
        return []
    found: list[Path] = []
    for entry in root.iterdir():
        if not _DATED_NAME.match(entry.name):
            continue
        try:
            date.fromisoformat(entry.name)
        except ValueError:
            continue
        if entry.is_dir():
            found.append(entry)
    return sorted(found, key=lambda p: p.name)


def latest_manifest(out_root: Path) -> dict | None:
    """The manifest of the most recent dated folder, or None when there is none."""
    folders = _dated_folders(out_root)
    if not folders:
        return None
    return json.loads((folders[-1] / "manifest.json").read_text(encoding="utf-8"))


def same_dispo(a: dict, b: dict) -> bool:
    """True when both manifests record the same availability file hash."""
    return a["files"].get(AVAILABILITY_FILE) == b["files"].get(AVAILABILITY_FILE)


def prunable(out_root: Path, keep: int = 2) -> list[Path]:
    """Dated folders beyond the `keep` newest, oldest first."""
    folders = _dated_folders(out_root)
    return folders[: max(len(folders) - keep, 0)]


def _check_advances(out_root: Path, source_updated: date | None) -> None:
    latest = latest_manifest(out_root)
    if latest is None:
        return
    previous = latest.get("sourceUpdated")
    folder = latest["snapshotDate"]
    if source_updated is None:
        raise StaleSourceError(
            f"--source-updated is required: the latest snapshot {folder} has source updated "
            f"{previous}; nothing was written"
        )
    if previous and source_updated <= date.fromisoformat(previous):
        raise StaleSourceError(
            f"source updated {source_updated.isoformat()} does not advance past {previous} "
            f"(latest snapshot {folder}); nothing was written"
        )


def collect(
    out_root: Path,
    today: date,
    fetch: Callable[[str], bytes],
    *,
    source_updated: date | None = None,
) -> Path:
    """Fetch every source into `out_root/<today>/` and write `manifest.json`.

    The folder appears only once complete; on any failure nothing is left behind.
    Raises `StaleSourceError`, before any download, when `source_updated` does not
    advance past the latest snapshot's.
    """
    _check_advances(Path(out_root), source_updated)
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
    parser.add_argument(
        "--prune",
        action="store_true",
        help="remove the snapshots beyond the two newest and exit, without collecting",
    )
    args = parser.parse_args()
    if args.prune:
        if args.source_updated is not None:
            parser.error("--prune does not collect: drop --source-updated")
        root = args.out.resolve()
        old = prunable(args.out)
        if not old:
            print("Nothing to prune: at most two snapshots.")
        for folder in old:
            if root not in folder.resolve().parents:
                raise SystemExit(f"refusing to remove {folder}: outside {args.out}")
            shutil.rmtree(folder)
            print(f"Removed {folder}")
        return
    try:
        out = collect(args.out, date.today(), _http_fetch, source_updated=args.source_updated)
    except StaleSourceError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    print(f"Snapshot written to {out}")
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    folders = _dated_folders(args.out)
    if len(folders) >= 2:
        previous = json.loads((folders[-2] / "manifest.json").read_text(encoding="utf-8"))
        if same_dispo(manifest, previous):
            print("warning: the availability file is identical to the latest snapshot; the diff will be empty")
    old = prunable(args.out)
    if old:
        print("Snapshots beyond the two newest (nothing was deleted):")
        for folder in old:
            print(f"  {folder}")
        print(f"To remove them: uv run python scripts/collect_snapshot.py --out \"{args.out}\" --prune")


if __name__ == "__main__":
    main()
