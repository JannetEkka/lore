# Anna's second App Review (Nov 17, 2026), checked on this repo's Lore

Anna's reviewers tested Lore for Anna v0.1.1 on a load that was **not** partial and found three problems: an answer that called one contributor the only person who broadly understood the repo, Knowledge risk treating limited public activity as proof that nobody else understood an area, and a drafted issue reply that made a commitment for the project. Main Lore had the same gap: its careful wording and its claim check only switched on when data was partial.

What's here:

| File | What it is |
|---|---|
| `gemini-before.md`, `gemini-after.md` | **Gemini** (Dec 3): 10 questions through `/api/ask` on main and 12 on this branch. Complete load: FalkorDB/falkordb-py. Partial load: the FalkorDB org snapshot. Each answer names the Gemini model that wrote it. |
| `real-model-before.md`, `real-model-after.md` | The same runs with NVIDIA's Nemotron 3.5 Lightning (Dec 2), from before Gemini was reachable, plus reruns of three questions that stopped early. |
| `tests-on-main.txt`, `tests-on-this-branch.txt` | `tests/test_review_nov17.py` on main (8 of 14 fail; the 6 that pass test only the new check functions) and on this branch (14 pass). |
| `before-*.png`, `after-*.png` | The Ask and Knowledge risk tabs, run locally on the FalkorDB snapshot. |
| `anna-lore/` | Lore for Anna's engine (v0.1.1 published, v0.1.2 in anna-lore PR #3) on a complete load: `gemini-*.md` with gemini-3.5-flash-lite, `real-model-*.md` with Nemotron. |
| `realrun.py`, `anna-lore/realrun.mjs` | The scripts that produced the transcripts. |

**The models.** The Gemini runs use Lore's own Gemini client and fallback order. On Dec 3, gemini-3.8-flash and the other larger Flash models were overloaded (503) or out of free quota (429), so most answers came from Flash-Lite models; each transcript says which. On Dec 2, Gemini couldn't be reached from the cloud session: an environment network secret added an `Authorization` header to every Gemini request, and Google refused them all with `API_KEY_SERVICE_BLOCKED`. Those runs used `nvidia/nemotron-3.5-lightning-30b-a3b` through a converter in `realrun.py`.

To run it again:

```bash
LORE_SNAPSHOTS=<dir with the .json.gz snapshots> GEMINI_API_KEY=<key> PYTHONPATH=. \
  python docs/review-nov17/realrun.py "label" gemini questions.json out.md
```

For Lore for Anna, `anna-lore/realrun.mjs` asks Gemini for JSON on agent steps. Without that, Gemini reads the tool list in the prompt as native tools and stops with `MALFORMED_FUNCTION_CALL` and no text. That is a quirk of calling Gemini directly, not of Anna's model API.

**The complete load.** `FalkorDB__falkordb-py` is the falkordb-py slice of the FalkorDB snapshot of Nov 30. One merged PR (#262) had no files in the snapshot; they were filled in from the public git history (`git diff f7c3de7^1 f7c3de7`). `lore/coverage.py` then measures it as complete: 35 of 35 merged PRs with files and approvals.
