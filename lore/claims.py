"""What Lore may claim about people, on every load, partial or not.

Anna's second App Review of Lore for Anna (Nov 17, 2026) tested a load that was NOT partial and still found an
answer calling one contributor the only person who broadly understood the repo, Knowledge risk treating little
public activity as proof that nobody else understood an area, and a drafted issue reply that made a commitment
for the project. Lore for Anna v0.1.2 fixed it; this module is the same fix for this repo.

The point: public GitHub activity shows who has worked on code, never who understands it. People also learn
code by reading it, in chat and in private work. So careful wording is the default, not only when the data is
partial (lore/coverage.py adds its banner and note on top of this when it is).

  EVIDENCE_RULES      the rule every prompt carries
  overclaims(text)    sentences that claim who understands the code, or who doesn't
  commitments(text)   sentences in a draft that promise something for the project or the user
  rewrite_request()   the one follow-up Lore sends the model when either check finds something
"""
import re

EVIDENCE_RULES = """Lore sees public GitHub activity only: who authored, reviewed and commented on which pull requests. That is evidence of who has worked on the code, not of who understands it.
- Describe what the history shows, with counts, dates and citations: "@x authored 5 and reviewed 3 of the 9 merged PRs touching src/planner since 2026-03-02", citing each PR by the id the tools give it, in square brackets.
- Never say who understands or knows the code, and never say who doesn't. No "only @x knows", "the only person who understands", "nobody else", "sole maintainer", "bus factor", "single point of failure", "go-to person", "expert".
- Few people in an area's history is not proof that nobody else understands it. Say so if it matters."""

DRAFT_RULES = """A drafted reply is for the person using Lore to edit and post themselves, if they want to. They may not be a maintainer, so it must not speak for the project.
- You may mention people as having worked on related PRs ("@x authored [FalkorDB/falkordb-py#262], which changed the same code", with the real id), never as knowing the area best.
- No promises: no "we will", no fix, release, version or date, no one "will look at this", no assignments. The person decides those."""


def _strip(s):
    return re.sub(r"^[\s>*-]+", "", s).strip()


def sentences(text):
    return [s for s in (_strip(x) for x in re.split(r"(?<=[.!?])\s+|\n+", text or "")) if s]


def _clip(s):
    return s if len(s) <= 160 else s[:157] + "…"


# "It doesn't mean nobody else understands it" is the caveat we want, not a claim: drop such clauses first.
# Real-model runs (Dec 2) also wrote "does **not** prove that nobody else..." and "do not by themselves prove who...".
NEGATED_RE = re.compile(r"\b(?:doesn't|does\s+not|don't|do\s+not|isn't|is\s+not|aren't|are\s+not|nor\s+does)\s+(?:\w+\s+){0,3}?"
                        r"(?:mean|prove|show|proof|imply|indicate|tell)\b.*$", re.I)
# "nobody else has a merged PR here" describes the record; "nobody else knows it" claims something about people.
RECORD_RE = re.compile(r"\b(?:PRs?|pull\s+requests?|history|record|data|activity|appears?|shows?\s+up|commits?|reviews?)\b", re.I)
KNOW = r"(?:knows?|understands?|maintains?|owns?|gets|is\s+familiar|is\s+an?\s+expert)"
OVERCLAIM_RES = [re.compile(p, re.I) for p in (
    rf"\bonly\s+(?:\*\*)?@?[\w-]+(?:\*\*)?\s+(?:really\s+|actively\s+|currently\s+|truly\s+|fully\s+)?{KNOW}",
    rf"\b(?:nobody|no\s+one|no\s+other\s+\w+|none\s+of\s+the\s+others?)\s+(?:else\s+)?(?:really\s+)?{KNOW}",
    r"\bsingle\s+point\s+of\s+failure\b",
    r"\bbus\s+factor\b",
    r"\b(?:depends?|relies|rely|dependent)\s+(?:entirely|solely|completely|only|wholly)\s+on\b",
    r"\b(?:broadly|deeply|fully|really|truly|best)\s+understands?\b",
    r"\bunderstands?\s+(?:the\s+)?(?:whole|entire|overall|full)\b",
    r"\bknows?\s+(?:the\s+)?(?:whole|entire|overall)\s+(?:repo|repository|codebase|project|code)\b",
    r"\bknows?\s+(?:[\w`/.*-]+\s+){0,4}(?:best|well|inside\s+out|most\s+about)\b",
    r"\b(?:the\s+)?(?:go-to|key)\s+(?:person|expert|maintainer)\b",
    r"\b(?:the|an?|our)\s+(?:main\s+|top\s+|resident\s+)?expert\s+(?:on|in|for)\b",
    r"\bif\s+(?:@?[\w-]+|that\s+person|they|he|she)\s+(?:leaves?|left|goes|steps\s+away)\b",
    # Seen in real-model drafts (Dec 2): "the maintainer most familiar with this area", "Their expertise is shown by".
    r"\b(?:most|very|deeply|intimately|especially|particularly)\s+familiar\b",
    r"\b(?:their|his|her|the)\s+expertise\b|\bfor\s+expertise\b|\bexpertise\s+(?:in|on|with)\b",
)]
# "The only person" and "sole contributor" claim something about people unless the sentence is plainly about the
# record: "areas where only one active person has public activity" describes what the tool counted (Dec 2).
ONLY_RES = [re.compile(p, re.I) for p in (
    r"\b(?:the\s+)?only\s+(?:one\s+)?(?:active\s+)?(?:person|people|maintainer|contributor|expert|developer|reviewer|one)\b",
    r"\bsole(?:ly)?\s+(?:\w+\s+)?(?:maintainer|expert|owner|contributor|author|responsible|maintained|owned|person)\b",
)]
UNDERSTANDING_RE = re.compile(r"\b(?:know|knows|knew|knowledge|understand\w*|familiar|expert\w*|maintainer|owner|owns?)\b", re.I)
ABSENCE_RE = re.compile(r"\b(?:nobody|no\s+one)\s+else\b", re.I)


def overclaims(text):
    """Sentences that claim who understands the code (or who doesn't), beyond what public activity shows.
    Runs on every answer and draft, partial data or not."""
    found = []
    for sentence in sentences(text):
        s = NEGATED_RE.sub("", sentence.replace("**", "").replace("__", ""))
        about_record = RECORD_RE.search(s) and not UNDERSTANDING_RE.search(s)
        if (any(r.search(s) for r in OVERCLAIM_RES) or (any(r.search(s) for r in ONLY_RES) and not about_record)
                or (ABSENCE_RE.search(s) and not RECORD_RE.search(s))):
            found.append(_clip(sentence))
    return found


DAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|today)"
COMMITMENT_RES = [
    re.compile(r"\bwe(?:'ll|\s+will|\s+shall|'re\s+going\s+to|\s+are\s+going\s+to|\s+plan\s+to|\s+intend\s+to|'re\s+working\s+on|\s+are\s+working\s+on)\b", re.I),
    re.compile(r"\bI(?:'ll|\s+will|'m\s+going\s+to|\s+am\s+going\s+to|'m\s+working\s+on|\s+am\s+working\s+on)\b"),
    re.compile(r"\bwill\s+(?:be\s+)?(?:fixed|addressed|resolved|merged|released|included|shipped|patched|looked\s+at|reviewed|prioriti[sz]ed|handled|picked\s+up)\b", re.I),
    re.compile(r"\b(?:will|should|is\s+going\s+to|is\s+expected\s+to)\s+(?:land|ship|go\s+out|be\s+(?:in|out|part\s+of|available))\b", re.I),
    re.compile(r"\b(?:in|for|by|with)\s+the\s+(?:next|upcoming|coming|following)\s+(?:release|version|sprint|minor|major|patch|milestone)\b", re.I),
    re.compile(rf"\b(?:by|before|on|until|next)\s+{DAYS}\b|\b(?:this|next)\s+(?:week|month|sprint)\b|\bwithin\s+(?:a|an|\d+)\s+(?:hours?|days?|weeks?)\b|\bby\s+(?:the\s+)?end\s+of\b", re.I),
    re.compile(r"@[\w-]+\s+(?:will|can|is\s+going\s+to|'ll|should\s+be\s+able\s+to)\s+(?:take|look|review|handle|fix|pick|work|help|investigate|check)\b", re.I),
    re.compile(r"\bassign(?:ed|ing)?\s+(?:this\s+|it\s+)?to\b|\b(?:I|we)(?:'ve|\s+have)\s+assigned\b", re.I),
    re.compile(r"\b(?:a|the)\s+(?:fix|patch)\s+is\s+(?:on\s+(?:its|the)\s+way|coming|in\s+progress|planned|underway)\b", re.I),
    re.compile(r"\b(?:on\s+(?:our|the)\s+roadmap|(?:has\s+been|is)\s+prioriti[sz]ed|(?:high|top)\s+priority\s+for\s+us)\b", re.I),
    # Seen in real-model drafts (Dec 2): "We're looking into the gap and will keep you posted", "the fix is already
    # being worked on in PR #300".
    re.compile(r"\bwe(?:'re|\s+are)\s+(?:looking\s+into|investigating|digging\s+into|on\s+it|checking|reviewing)\b", re.I),
    re.compile(r"\b(?:will|'ll)\s+(?:keep\s+(?:you|the\s+thread|this\s+(?:issue|thread))\s+(?:posted|updated|informed)|follow\s+up|get\s+back\s+to\s+you|update\s+(?:you|this|the\s+thread))\b", re.I),
    re.compile(r"\bwe(?:'re|\s+are)\s+tracking\b|\b(?:a\s+)?fix\s+is\s+being\s+tracked\b", re.I),
    re.compile(r"\b(?:is|are)\s+(?:already\s+)?being\s+(?:worked\s+on|fixed|looked\s+(?:at|into)|addressed|handled)\b", re.I),
]


def commitments(text):
    """Sentences that promise something on behalf of the project or the user: fixes, releases, dates, or someone
    taking the issue. Lore can't make those promises; only the user can. Checked without the model."""
    return [_clip(s) for s in sentences(text) if any(r.search(s) for r in COMMITMENT_RES)]


def rewrite_request(over, promised):
    """The one follow-up Lore sends when a text breaks the rules: the sentences, and what to do instead."""
    parts = []
    if over:
        parts.append("These sentences claim who understands the code, or who doesn't, which public activity can't show:\n"
                     + "\n".join(f'- "{s}"' for s in over)
                     + "\nRestate them as what the PRs show (who authored, reviewed or commented on which PRs, with counts and citations).")
    if promised:
        parts.append("These sentences make a promise on behalf of the project or the user:\n"
                     + "\n".join(f'- "{s}"' for s in promised)
                     + "\nRemove the promise. No fixes, releases, dates, or anyone taking the issue; the user decides those.")
    parts.append("Keep everything else, including the citations. Reply with the full revised text only.")
    return "\n\n".join(parts)
