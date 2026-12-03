"""Anna's second App Review of Lore for Anna (Nov 17, 2026), reproduced on a COMPLETE load of this repo's Lore.

The reviewer saw, on a load that was not partial: (1) an answer that called one contributor the only person who
broadly understood the repo, (2) Knowledge risk treating little public activity as proof that nobody else understood
an area, and (3) a drafted issue reply that made a commitment for the project. Main Lore's checks only ran when data
was partial, so it repeated all three. Each test here failed before lore/claims.py and passes after it.
"""
import copy
import os
import uuid

import pytest

from lore import agent, claims, coverage, queries
from lore.load import load_snapshot
from tests.conftest import NOW, SNAPSHOT, ago, issue, pr

ROOT = os.path.join(os.path.dirname(__file__), "..")
COMPLETE = coverage.measure(SNAPSHOT)


def reply(text=None, call=None):
    part = {"functionCall": call} if call else {"text": text}
    return {"candidates": [{"content": {"role": "model", "parts": [part]}}]}


def scripted(monkeypatch, replies):
    """A model that says exactly what the reviewer saw. Returns the request bodies Lore sent it."""
    sent, it = [], iter(replies)
    monkeypatch.setattr(agent, "_order", lambda model, key: ["m"])
    monkeypatch.setattr(agent, "_call", lambda model, key, body: (sent.append(copy.deepcopy(body)) or next(it), None))
    return sent


def test_load_is_complete():
    assert not COMPLETE["partial"]


# 1. "the only person who broadly understands the repository" -----------------------------------------------

def test_answer_claiming_who_understands_the_repo_is_rewritten_on_a_complete_load(graph, monkeypatch):
    claim = "@alice is the only person who broadly understands the repository."
    fixed = "@alice authored 3 of the 6 merged PRs Lore read, including [acme/db#10]."
    sent = scripted(monkeypatch, [reply(call={"name": "who_knows", "args": {"area_ids": ["acme/db:src/index"]}}),
                                  reply(claim), reply(fixed)])
    answer = list(agent.run(graph, "Who knows this repo?", "acme/db", key="k", cov=COMPLETE))[-1]
    assert answer["type"] == "answer" and not answer["partial"]
    assert answer["rewritten"] and answer["first_draft_flags"] == [claim]
    assert answer["text"] == fixed and answer["caveats"] == []
    # The rule is in the instructions and in the people result on a complete load, and the rewrite runs without tools.
    assert "not of who understands it" in sent[0]["systemInstruction"]["parts"][0]["text"]
    assert "evidence_note" in sent[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert claim in sent[2]["contents"][-1]["parts"][0]["text"]
    assert sent[2]["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"


def test_a_claim_the_model_repeats_is_quoted_to_the_user(graph, monkeypatch):
    claim = "Nobody else knows the index."
    scripted(monkeypatch, [reply(claim), reply(claim)])
    answer = list(agent.run(graph, "q", "acme/db", key="k", cov=COMPLETE))[-1]
    assert answer["caveats"] == [claim]


def test_overclaims_catches_the_reviewers_sentences_and_not_descriptions_of_the_record():
    for s in ["@gkorland is the only person who broadly understands the repository.",
              "Only @Naseem77 knows the falkordb area.", "Nobody else understands the parser.",
              "@x knows the planner code best.", "If @x leaves, nobody else does.", "This area has a bus factor of 1.",
              "@x is the go-to person for the index.", "@swilly22 is the person who knows the project best."]:
        assert claims.overclaims(s) == [s], s
    for s in ["@gkorland authored 19 of the 33 merged PRs Lore read [acme/db#1].",
              "Nobody else has a merged PR in this area in the history Lore read.",
              "That's what the public history shows. It doesn't mean nobody else understands it."]:
        assert claims.overclaims(s) == [], s


# 2. Knowledge risk: little public activity is not proof that nobody else understands an area ------------------

def risky_snapshot():
    """src/planner: three recent merged PRs, all by alice; bob reviewed one, carol commented on the issue one fixed."""
    s = copy.deepcopy(SNAPSHOT)
    r = s["repos"][0]
    r["prs"] += [pr(20, "alice", ["src/planner/plan.c"], merged_days=30, fixes=[9]),
                 pr(21, "alice", ["src/planner/cost.c"], merged_days=20),
                 pr(22, "alice", ["src/planner/plan.c"], merged_days=10)]
    r["issues"].append(issue(9, "gina", "Planner picks the wrong index", 40, state="closed"))
    r["reviews"].append({"pr": 21, "author": "bob", "state": "APPROVED", "at": ago(19)})
    r["comments"].append({"number": 9, "author": "carol", "at": ago(31)})
    return s


@pytest.fixture
def risky(database):
    g = database.select_graph("t_" + uuid.uuid4().hex[:8])
    load_snapshot(g, risky_snapshot(), now=NOW)
    yield g
    g.delete()


def test_knowledge_risk_rows_carry_their_prs_and_everyone_on_them(risky):
    assert not coverage.measure(risky_snapshot())["partial"]
    row = next(r for r in queries.knowledge_risk(risky, now=NOW) if r["path"] == "src/planner")
    assert row["knowers"] == ["alice"] and row["recent_prs"] == 3
    assert [p["id"] for p in row["prs"]] == ["acme/db#22", "acme/db#21", "acme/db#20"]
    assert all(p["url"].startswith("https://github.com/acme/db/pull/") and p["merged_at"] for p in row["prs"])
    assert row["prs"][1]["reviewers"] == ["bob"]
    people = {p["login"]: p for p in row["people"]}
    assert people["alice"]["authored"] == ["acme/db#22", "acme/db#21", "acme/db#20"]
    assert people["bob"]["reviewed"] == ["acme/db#21"] and people["carol"]["commented"] == ["acme/db#20"]
    assert row["summary"].startswith("3 merged PRs in the last 180 days (")
    assert "@alice has the most activity here: authored #22, #21 and #20." in row["summary"]
    assert "@bob (reviewed #21)" in row["summary"]
    assert row["summary"].endswith("It doesn't mean nobody else understands it.")
    assert claims.overclaims(row["summary"]) == []


def test_knowledge_risk_wording_in_the_app_claims_nothing_about_understanding():
    js = open(os.path.join(ROOT, "web", "app.js")).read()
    html = open(os.path.join(ROOT, "web", "app.html")).read()
    for gone in ["If that person leaves", "Knowledge is spread well", "only one active person know?", "knows it well",
                 "Who knows this project best?"]:
        assert gone not in js and gone not in html, gone
    assert "isn't proof that nobody else understands it" in html
    assert "a.summary" in js and "The ${a.prs.length} PR" in js


# 3. A drafted issue reply must not make commitments for the project -----------------------------------------

def test_a_draft_with_a_promise_is_rewritten_and_what_remains_is_flagged(graph, monkeypatch):
    promise = "We'll fix this in the next release, and @bob will take a look this week."
    clean = "This looks related to [acme/db#1], fixed by [acme/db#10], which @alice authored."
    sent = scripted(monkeypatch, [reply(f"Thanks for the report! {clean} {promise}"), reply(clean)])
    answer = list(agent.run(graph, "Triage issue #3 and draft a reply.", "acme/db", key="k", cov=COMPLETE))[-1]
    assert answer["rewritten"] and promise in answer["first_draft_flags"]
    assert answer["text"] == clean and answer["commitments"] == []
    assert "No promises" in sent[0]["systemInstruction"]["parts"][0]["text"]
    assert "promise on behalf of the project" in sent[1]["contents"][-1]["parts"][0]["text"]


def test_commitments_finds_promises_dates_and_assignments_only():
    for s in ["We'll keep you posted on #300.", "This will be fixed in the next release.", "A fix is on its way.",
              "@bob will take a look.", "I've assigned this to @carol.", "Expect it by Friday."]:
        assert claims.commitments(s) == [s], s
    for s in ["@alice authored [acme/db#10], which changed the same code.", "Thanks for the clear report!",
              "A workaround from [acme/db#1] is to pass a synchronous Retry."]:
        assert claims.commitments(s) == [], s


def test_the_triage_prompt_asks_for_a_draft_with_no_promises():
    js = open(os.path.join(ROOT, "web", "app.js")).read()
    html = open(os.path.join(ROOT, "web", "app.html")).read()
    assert "make no promises (no fix, release, date or assignment)" in js
    assert "Draft for you to edit" in html and "a draft for a maintainer" not in html


# The counting check: a PR touching several directories counts once ----------------------------------------

def multi_area_snapshot():
    s = copy.deepcopy(SNAPSHOT)
    s["repos"][0]["prs"].append(pr(30, "alice", ["src/index/a.c", "src/parser/b.c", "src/planner/c.c"], merged_days=4))
    return s


def test_who_knows_counts_each_pr_once_however_many_areas_it_touches(database):
    g = database.select_graph("t_" + uuid.uuid4().hex[:8])
    load_snapshot(g, multi_area_snapshot(), now=NOW)
    try:
        areas = ["acme/db:src/index", "acme/db:src/parser", "acme/db:src/planner"]
        alice = next(p for p in queries.who_knows(g, areas=areas) if p["login"] == "alice")
        # alice's merged PRs here: #10, #11 (src/index) and #30 (all three areas). Summing per area gives 5.
        assert alice["authored"] == 3
        assert alice["area_merged_prs"] == 6   # #10, #11, #12, #13, #14, #30
        assert alice["authored"] <= alice["area_merged_prs"]
        assert alice["basis"].startswith("authored 3 of the PRs in these areas; 6 merged PRs touch them")
        assert claims.overclaims(alice["basis"]) == []
    finally:
        g.delete()


# Sentences a real model wrote on Dec 2 (nemotron-3.5-lightning, standing in for Gemini) ---------------------

def test_caveats_the_model_wrote_are_not_flagged():
    for s in ["The pattern reflects **public activity** (who authored, reviewed, or commented) and does **not** prove that "
              "nobody else understands the code.",
              "These figures illustrate the distribution of activity, but they do not by themselves prove who understands "
              "the code best, nor does a small number of contributors indicate that nobody else understands it."]:
        assert claims.overclaims(s) == [], s


def test_promises_the_model_wrote_are_caught():
    for s in ["We're looking into the cycle-cost gap and will keep you posted.",
              "We've seen this crash before, and the fix is already being worked on in PR #300."]:
        assert claims.commitments(s) == [s], s


def test_what_a_real_model_wrote_in_lore_for_anna_v0_1_1_and_v0_1_2_drafts():
    # Overclaims and a promise that v0.1.2's checks let through, from the Dec 2 run, and two record descriptions
    # it flagged by mistake.
    for s in ["@gkorland is the maintainer most familiar with this area: they reviewed #236.",
              "Their expertise is demonstrated by authored PRs #247 and #246."]:
        assert claims.overclaims(s) == [s], s
    assert claims.commitments("We're tracking this and will keep the thread updated.") != []
    assert claims.commitments("We're reviewing the retry/timeout behavior.") != []
    assert claims.overclaims("@gkorland knows this area best – they authored #247.") != []
    for s in ["The knowledge_risk analysis was run to find areas where only one active person has public activity.",
              "It found no area where a single active person is the sole contributor of PR activity."]:
        assert claims.overclaims(s) == [], s
    assert claims.overclaims("@x is the only person who knows the planner, judging by the PRs.") != []


def test_the_last_step_answers_instead_of_stopping(graph, monkeypatch):
    # In the Dec 2 runs a real model kept calling find_areas until the step limit, so 3 of 12 questions got no answer.
    loop = reply(call={"name": "find_areas", "args": {"text": "python"}})
    sent = scripted(monkeypatch, [loop, loop, reply("@alice authored [acme/db#10].")])
    answer = list(agent.run(graph, "q", "acme/db", key="k", cov=COMPLETE, max_steps=3))[-1]
    assert answer["type"] == "answer" and answer["text"] == "@alice authored [acme/db#10]."
    assert "toolConfig" not in sent[1] and sent[2]["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"
