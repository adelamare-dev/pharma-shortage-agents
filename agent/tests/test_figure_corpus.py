"""Legitimate notes on the real snapshot are never flagged.

For every CIS with a dispo line, the note a model is told to write is rebuilt
from the tool texts alone (name with its strength, CIS, status label and date,
then each alternative with its availability and holder), plus the count
sentence a model may add. Every figure in it is legitimate by construction, so
any flag is a false positive, whatever snapshot `data/snapshots/` holds.
"""

from __future__ import annotations

import json

from figure_guard import allowed_identifiers, allowed_values, unverified
from shortage_store import DEFAULT_SNAPSHOT_ROOT, ShortageStore


def _notes(shortage: dict, alts: list[dict]) -> list[str]:
    status = shortage["dispo"][0]
    parts = [f"{shortage['name']} (CIS {shortage['cis']}) is in shortage ({status['label']}, since {status['updated']})."]
    parts += [f"Prefer {a['name']} (CIS {a['cis']}, {a['availability']}, {a['holder']})." for a in alts]
    notes = [" ".join(parts)]
    if alts:
        notes.append(f"There are {len(alts)} alternatives.")
    return notes


def test_legit_notes_are_never_flagged():
    store = ShortageStore(DEFAULT_SNAPSHOT_ROOT)
    flagged: list[str] = []
    for cis in sorted({row.cis for row in store.snapshot.dispo}):
        shortage = store.shortage(cis)
        if shortage is None:
            continue
        alts = store.alternatives(cis)
        tool_texts = [json.dumps(shortage, indent=2), json.dumps(alts, indent=2)]
        user = f"Analyze the shortage of CIS {cis}."
        allowed = allowed_values(tool_texts, {}, user)
        identifiers = allowed_identifiers(tool_texts, user)
        for note in _notes(shortage, alts):
            bad = unverified(note, allowed, identifiers)
            if bad:
                flagged.append(f"{cis}: {[f.raw for f in bad]}")
    assert flagged == [], f"{len(flagged)} legitimate notes flagged, first ones: {flagged[:5]}"
