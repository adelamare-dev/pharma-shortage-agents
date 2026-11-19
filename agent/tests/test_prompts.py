from __future__ import annotations

import re

from figure_guard import extract_figures
from prompts import ORCHESTRATOR_PROMPT, SUBSTITUTION_AGENT_PROMPT

# Characters that mark French text: accented letters and the French-only ligatures.
FRENCH_LETTERS = re.compile(r"[àâçéèêëîïôûùüÿœæ]", re.IGNORECASE)
FRENCH_WORDS = re.compile(r"\b(le|la|les|des|une|pour|avec|vous|est)\b", re.IGNORECASE)


def test_the_prompt_is_in_english():
    assert not FRENCH_LETTERS.search(ORCHESTRATOR_PROMPT)
    assert not FRENCH_WORDS.search(ORCHESTRATOR_PROMPT)


def test_the_prompt_carries_no_figure_of_its_own():
    assert extract_figures(ORCHESTRATOR_PROMPT) == []


def test_the_prompt_forbids_a_figure_no_tool_returned():
    text = ORCHESTRATOR_PROMPT.lower()
    assert "never state a figure that does not come from a tool result" in text
    assert 'start the reply with the exact words "i don\'t have this data"' in re.sub(r"\s+", " ", text)


def test_the_prompt_forbids_computing_a_figure_in_the_model():
    text = re.sub(r"\s+", " ", ORCHESTRATOR_PROMPT.lower())
    assert "never compute a total, average, difference or percentage yourself" in text


def test_the_prompt_states_the_demo_is_not_clinical():
    assert "not for clinical use" in re.sub(r"\s+", " ", ORCHESTRATOR_PROMPT.lower())


def test_the_prompt_sets_the_substitution_workflow():
    text = re.sub(r"\s+", " ", ORCHESTRATOR_PROMPT.lower())
    assert "call assess_substitution once" in text
    assert "then call request_approval" in text
    assert "cites each alternative by its cis and its name" in text
    assert "never name a substance" in text


def test_the_substitution_prompt_is_in_english_and_carries_no_figure():
    assert not FRENCH_LETTERS.search(SUBSTITUTION_AGENT_PROMPT)
    assert not FRENCH_WORDS.search(SUBSTITUTION_AGENT_PROMPT)
    assert extract_figures(SUBSTITUTION_AGENT_PROMPT) == []
