# Anna's second App Review (Nov 17, 2026), checked on this repo's Lore

Anna's reviewers tested Lore for Anna v0.1.1 on a load that was **not** partial and found three problems: an answer that called one contributor the only person who broadly understood the repo, Knowledge risk treating limited public activity as proof that nobody else understood an area, and a drafted issue reply that made a commitment for the project. Main Lore had the same gap: its careful wording and its claim check only switched on when data was partial.

What's here:

| File | What it is |
|---|---|
| `real-model-before.md` | 10 questions asked through `/api/ask` on main, with a real model. Complete load: FalkorDB/falkordb-py. Partial load: the FalkorDB org snapshot. |
| `real-model-after.md` | The same kind of questions on this branch, plus reruns of the three that stopped early. |
| `tests-on-main.txt`, `tests-on-this-branch.txt` | `tests/test_review_nov17.py` on main (8 of 14 fail; the 6 that pass test only the new check functions) and on this branch (14 pass). |
| `before-*.png`, `after-*.png` | The Ask and Knowledge risk tabs, run locally on the FalkorDB snapshot. |
| `anna-lore/` | Lore for Anna's engine (v0.1.1 published, v0.1.2 in anna-lore PR #3) with the same real model on a complete load. |
| `realrun.py`, `anna-lore/realrun.mjs` | The scripts that produced the transcripts. |

**The model.** These runs use `nvidia/nemotron-3.5-lightning-30b-a3b` on NVIDIA's API, standing in for Gemini. Gemini couldn't be reached from the cloud session: the session's network secret for `generativelanguage.googleapis.com` adds an `Authorization` header to every request, and Google refuses that with `API_KEY_SERVICE_BLOCKED` whatever key is sent. `realrun.py` converts Lore's Gemini requests to the OpenAI format and back, so the agent loop, tools, prompts and checks are Lore's own. To run it with Gemini once that secret is fixed:

```bash
LORE_SNAPSHOTS=<dir with the .json.gz snapshots> GEMINI_API_KEY=<key> PYTHONPATH=. \
  python docs/review-nov17/realrun.py "label" gemini questions.json out.md
```

**The complete load.** `FalkorDB__falkordb-py` is the falkordb-py slice of the FalkorDB snapshot of Nov 30. One merged PR (#262) had no files in the snapshot; they were filled in from the public git history (`git diff f7c3de7^1 f7c3de7`). `lore/coverage.py` then measures it as complete: 35 of 35 merged PRs with files and approvals.
