from __future__ import annotations

import asyncio
import json
from datetime import date

from langchain_core.runnables import RunnableConfig

import isolated_subagents
from alternatives import find_alternatives
from isolated_subagents import assess_substitution
from prompts import SUBSTITUTION_AGENT_PROMPT
from tests.fakes import ScriptedToolCaller
from tools import get_shortage, list_alternatives


def test_get_shortage_returns_code_values(store):
    out = json.loads(get_shortage.invoke({"cis": "100"}))
    served = next(s for s in store.signals(date(2026, 1, 1)) if s["cis"] == "100")
    assert out["cis"] == "100"
    assert out["name"] == "ALPHA 500 mg"
    assert out["holder"] == "HOLDER ONE"
    assert out["isMitm"] is True
    # The priority is the one the signals list shows: one computation path.
    assert out["priority"] == served["priority"] == "HIGH"
    assert out["ansmUrl"] == "https://ansm.example/100"
    assert out["dispo"] == [{"cip13": None, "status": 1, "label": "status 1", "updated": "2026-11-12"}]


def test_get_shortage_of_an_unknown_cis_is_an_error_object(store):
    out = json.loads(get_shortage.invoke({"cis": "999"}))
    assert out == {"cis": "999", "error": "no shortage record for this CIS"}


def test_list_alternatives_matches_find_alternatives(store):
    out = json.loads(list_alternatives.invoke({"cis": "100"}))
    expected = find_alternatives(store.snapshot, "100")
    assert [a["cis"] for a in out] == [a.cis for a in expected] == ["200"]
    assert out[0] == {
        "cis": "200",
        "name": "ALPHA GENERIC 500 mg",
        "holder": "HOLDER TWO",
        "kind": "same_substance",
        "availability": "available",
        "genericGroup": None,
    }


def test_list_alternatives_of_an_unknown_cis_is_an_error_object(store):
    out = json.loads(list_alternatives.invoke({"cis": "999"}))
    assert out == {"cis": "999", "error": "no shortage record for this CIS"}


def test_assess_substitution_hands_the_tool_outputs_back_as_sources(store, monkeypatch):
    model = ScriptedToolCaller(
        script=[("get_shortage", {"cis": "100"}), ("list_alternatives", {"cis": "100"})]
    )
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: model)
    call = {"name": "assess_substitution", "args": {"cis": "100"}, "id": "c1", "type": "tool_call"}

    async def run():
        return await assess_substitution.ainvoke(call, config=RunnableConfig())

    message = asyncio.run(run())
    sources = message.artifact["sources"]
    assert json.loads(sources[0])["cis"] == "100"
    assert json.loads(sources[1])[0]["cis"] == "200"
    # The subagent is told never to leave the substance.
    assert "never propose another molecule" in " ".join(SUBSTITUTION_AGENT_PROMPT.lower().split())


def _assess(monkeypatch, model):
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: model)
    call = {"name": "assess_substitution", "args": {"cis": "100"}, "id": "c1", "type": "tool_call"}

    async def run():
        return await assess_substitution.ainvoke(call, config=RunnableConfig())

    return asyncio.run(run())


def test_assess_substitution_returns_the_structured_answer(store, monkeypatch):
    answer = {"summary": "One alternative: CIS 200.", "alternative_cis": ["200"]}
    model = ScriptedToolCaller(
        script=[
            ("get_shortage", {"cis": "100"}),
            ("list_alternatives", {"cis": "100"}),
            ("SubstitutionAssessment", answer),
        ]
    )
    message = _assess(monkeypatch, model)
    assert json.loads(message.content) == answer
    assert len(message.artifact["sources"]) == 2


def test_assess_substitution_falls_back_to_the_final_text(store, monkeypatch):
    model = ScriptedToolCaller(script=[("get_shortage", {"cis": "100"})])
    message = _assess(monkeypatch, model)
    assert json.loads(message.content) == {"summary": "", "alternative_cis": []}


def test_unknown_cis_echo_is_truncated(store):
    out = json.loads(get_shortage.invoke({"cis": "9" * 500}))
    assert len(out["cis"]) <= 40
    assert out["error"] == "no shortage record for this CIS"
