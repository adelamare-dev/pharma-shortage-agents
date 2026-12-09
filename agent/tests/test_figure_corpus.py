"""Legitimate notes on the real snapshot are never flagged.

For every CIS with a dispo line, the note a model is told to write is rebuilt
from the tool texts alone (name with its strength, CIS, status label and date,
then each alternative with its availability and holder), plus the count
sentences a model may add (all alternatives, then per availability). Every figure in it is legitimate by construction, so
any flag is a false positive, whatever snapshot `data/snapshots/` holds.
"""

from __future__ import annotations

import json
from collections import Counter

from figure_guard import backing, extract_figures, unverified
from shortage_store import DEFAULT_SNAPSHOT_ROOT, ShortageStore


def _notes(shortage: dict, alts: list[dict]) -> list[str]:
    status = shortage["dispo"][0]
    parts = [f"{shortage['name']} (CIS {shortage['cis']}) is in shortage ({status['label']}, since {status['updated']})."]
    parts += [f"Prefer {a['name']} (CIS {a['cis']}, {a['availability']}, {a['holder']})." for a in alts]
    notes = [" ".join(parts)]
    if alts:
        notes.append(f"There are {len(alts)} alternatives.")
        for availability, n in Counter(a["availability"] for a in alts).items():
            notes.append(f"{n} {availability} alternatives.")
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
        b = backing(tool_texts, {}, user)
        notes = _notes(shortage, alts)
        for counted in notes[1:]:
            assert [f.kind for f in extract_figures(counted)] == ["count"], counted
        for note in notes:
            bad = unverified(note, b)
            if bad:
                flagged.append(f"{cis}: {[f.raw for f in bad]}")
    assert flagged == [], f"{len(flagged)} legitimate notes flagged, first ones: {flagged[:5]}"
