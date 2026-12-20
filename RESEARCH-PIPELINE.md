# SKYNET Research Pipeline — verification, persistence, evaluation

Files: `research_lab.py` (pipeline + commands backend), `research_verify.py` (claim extraction and corroboration),
`research_store.py` (SQLite persistence), `research_eval.py` (fixed benchmark), `test_research_lab.py` (offline tests).
Chat wiring: `advanced_capabilities._research_lab_command` (reached through `app.media_command`).

## Chat commands

| Command | What it does |
|---|---|
| `research topic: <question>` / `research autonomously <q>` / `investigate <q>` | Runs the pipeline in the background runner. One run at a time. |
| `research lab status` / `show research lab` / `research status` | Counts, limits, last run, recovery notes. |
| `research history` | Recent runs with ids and summaries. |
| `show research <id>` | Full saved report of a past run (works after restarts). |
| `search research <words>` | Searches saved questions and claims; shows source URLs. |
| `cancel research` | Stops the active run at its next checkpoint; partial results are saved as `cancelled`. |
| `revalidate research` | Re-runs the question behind the oldest claim not checked for 30 days (one question per call). |
| `research eval` | Runs the fixed verifier benchmark and compares it with the saved baseline. |
| `delete research <id>` then `confirm delete research <id>` | Permanently deletes a run and any claims/sources only it used. |

## Pipeline

1. Validate the question (3–160 chars). Refuse if a run is already active or the F4 kill switch is on.
2. `web.search` (existing guarded search) → up to 6 results.
3. Fetch up to 4 pages through `netguard.fetch` (domain allowlist, private-network/SSRF block, redirect checks,
   kill switch, `web_log.txt`). Per request: 12 s timeout, 2 MB cap, 1 retry on network errors (none on policy blocks),
   1.5 s minimum gap per host. Whole run: 150 s budget.
4. Extract text (`knowledge_library._html_text`, PDF supported), title, publication date (metadata/meta tags; "unknown"
   if absent — never guessed). `netguard.clean` removes instruction-like text; the report flags affected sources.
5. Each source is tracked through stages: `discovered → retrieved → indexed → checked`, or `retrieval_failed` / `rejected`
   (e.g. identical content to another source), with the reason stored.
6. Each retrieved page is checked against the topic: it must contain at least half of the topic's subject words
   (generic words such as "current", "systems", "overview" are ignored) and every hyphenated or quoted key phrase
   (e.g. "self-improvement"). Off-topic pages are recorded as `rejected` with the reason and are not indexed.
   On-topic pages are indexed into the existing knowledge library (reference material only).
7. Sentences relevant to the question are extracted and typed (max 4 per page, 8 per run):
   `factual` (entities, figures, dates, events — ranked first), `qualified` (hedged, forecast, estimate), `general`
   (definitions/generic statements — ranked last, no follow-up search), `opinion` (recommendations, rhetoric, framing,
   open questions — never sent to factual verification). Each claim keeps its source URL, sentence and character span.
   Wording only decides what to check; it is never treated as evidence that a claim is true.
8. Every claim is compared with every sentence of every other retrieved page (word coverage ≥ 60 %, ≥ 3 shared content
   words; figures compared with unit scaling — thousand/million/billion/crore/lakh, percentages kept separate, and a
   different figure only counts as a contradiction when both carry the same unit word (2.2 gigawatts vs 2,245 megawatts
   is partial support, not a conflict); explicit negation (not/never/denied/false…) flips agreement into contradiction; different years = different event).
9. Non-general claims that only one source group makes get up to 3 follow-up searches (query of at most 4 words:
   the topic's first two subject words, then the claim's distinctive terms; retry with 3 words on zero results; origin site excluded; 2 pages each). Every follow-up is reported: query, whether it ran, results,
   own-site skips, already-seen, new URLs, retrieved, failed, duplicates, page-limit skips, new independent groups.
   Zero results is reported as zero results, not as "no sources exist".
10. Statuses assigned, everything saved, deterministic report produced (no language model in the loop).

## Evidence statuses

| Status | Criteria |
|---|---|
| `CORROBORATED` | Fully supported (statement and figures) by ≥ 3 independent source groups, or ≥ 2 where one is a primary/official source. |
| `PARTIALLY_CORROBORATED` | ≥ 2 independent groups agree, but the bar above isn't met, or the second source confirms the statement without its figure. |
| `UNVERIFIED` | Only one independent source group says it. |
| `CONTRADICTED` | A group independent of the asserting one states the opposite or a different figure. Both sides are listed. |
| `RETRIEVAL_FAILED` | Sources that could not be fetched; a run where nothing was retrieved (so nothing was checked). |

**Independence.** Sources are merged into one group when they share a registrable domain (`news.bbc.co.uk` = `bbc.co.uk`),
when their page text is largely identical (5-word shingle overlap ≥ 55 % → syndication/copy), when the matching sentences
are near-verbatim (≥ 90 % word-set similarity), or when both attribute the statement to the same named origin
("according to Reuters"). Repetition of one underlying source therefore does not count as corroboration.

**Primary/official** is a domain heuristic (.gov, .gov.in, .nic.in, .edu, .ac.*, .int, regulators, arXiv/DOI/journals,
standards bodies, official docs hosts). It is not a guarantee of accuracy.

**Known limits.** Matching is lexical: paraphrased agreement can be missed (false UNVERIFIED), and similar wording about
different things can be matched. Publication dates depend on page metadata. Statuses describe evidence strength, not truth.

## Persistence (`agent_workspace/research.sqlite3`, git-ignored)

Tables keep material apart: `sources` (URL, title, published, retrieved, excerpt, injection flag), `claims` (statement,
status, rationale, last checked), `claim_evidence` (asserts / supports / supports_partial / contradicts, per run, with
excerpt and independence group), `run_sources` (stage per run), `notes` (generated conclusions/hypotheses), `runs`
(question, status, report). URLs are canonicalised (fragment, tracking and secret-looking query params removed) and
deduplicated; claims are deduplicated by a normalised key and re-checking updates their status.

Recovery: a database failing `PRAGMA quick_check` is moved aside as `research.sqlite3.corrupt-<time>` (never deleted)
and recreated; a corrupt `research_lab.json` is kept as `.corrupt-<time>`. Runs left `running` by a crash become
`interrupted`. Retention: newest 300 runs; `purge_older_than(days)` and per-run delete are available. Credentials-like
strings are redacted before storage.

Indexing and storing records does not train or change the model.

## Improvement loop (measure, propose, approve)

Observe (`research eval`, run reports) → identify weakest benchmark category → a reviewable patch to `research_verify.py`
→ `python run_tests.py` → `research eval` again → compare with baseline → you approve or revert. The evaluator only
measures; nothing edits code, safeguards, network policy or credentials automatically. Results:
`agent_workspace/research_eval.json` (first entry = baseline).

## Changelog

- 2026-12-20 — Claim-level pipeline, SQLite store, statuses, independence grouping, follow-up corroboration, cancel,
  history/search/delete/revalidate, benchmark. Benchmark during development: baseline 17/19 →
  fixed fiscal-year ranges ("2023-24" was parsed as the number −24, turning agreement into partial support) → 18/19 →
  fixed attribution names keeping trailing punctuation ("Reuters." ≠ "Reuters", so same-origin copies counted as
  independent) → 19/19. The benchmark is small and written alongside the code; a full score is not evidence of
  real-world accuracy, so add failing real cases to `research_eval.py` as you find them.
- 2026-12-20 (audit requested via ChatGPT review) — Added 3 benchmark cases first (19/22), then fixed:
  figures in different units were reported as CONTRADICTED; "without"/"failed" were treated as negation; → 22/22.
  Made the one-run-at-a-time check atomic (two simultaneous commands could both start) with a regression test.
  `delete research` now states that knowledge-library page copies are kept.
  Known, not fixed: unit conversion between units (GW↔MW) is not done; netguard checks DNS before urllib connects
  (pre-existing check-then-use gap, unchanged); calling `status()` from a second process would mark the app's
  in-progress run as interrupted.
- 2026-12-20 (Phases 6–8, from live run research-1797734530072, where 8/8 claims were UNVERIFIED and follow-ups
  added nothing) — Added the 8 real claims + 8 hand-written sentences as claim-type cases FIRST: 5/16. Added
  `classify_claim` and typed extraction: 16/16 (tuned). 12 held-out sentences written afterwards and not tuned on:
  9/12 — the 3 misses are opinions classified as `general` (still checked, ranked last); no non-factual sentence is
  classified `factual` in either set (enforced by a test). Follow-up queries previously used stemmed tokens
  ("classifie", "result") — now original words with figures kept ("2,245 megawatts"). Follow-up diagnostics added to
  every report. New DB columns `claims.kind` and `claim_evidence.span` added by migration (existing rows unchanged).
  Tests: 36 (was 30).
- 2026-12-20 (Phase 9, from live run research-1797738266483: 8/8 UNVERIFIED, all 3 follow-ups returned 0 results)
  — Regression cases added first (51/60), then fixed (57/60; held-out still 9/12, not tuned):
  * Follow-up queries: <= 6 terms, named entities/figures/years first; on zero results one retry with a shorter query
    (<= 4 terms); original query, retry query and both result counts are in the report.
  * Reference/bibliography lines (↑, "Retrieved", "Archived from", pp./doi/ISBN, "(Report)") are not claims.
  * Inline citation markers ([3], [citation needed]) are removed from claim text before sentence splitting (they
    had merged a valid sentence with the next line); the stored span still points at the original text.
  * Conditionals (If/Unless/Should..., "would") are typed `qualified`, never `factual`.
  * Dates: `last modified` (meta article:modified_time / og:updated_time / JSON-LD dateModified / Wikipedia
    "last edited on") is kept separately from the publication date. On wiki pages the publication date is labelled
    "page creation date". The outdated warning uses the modified date, or a real publication date — never a creation
    date. Unknown stays "unknown". New columns sources.modified / sources.date_note (migration).
  * Paraphrase: no semantic matcher exists in the project's dependencies; lexical limit kept and tested (a paraphrase
    without shared wording is "no evidence", not agreement).
  * Display: SKYNET's honesty.no_files() (owner rule: no file names in its words) rewrote names in the eval message.
    Display-only; the filter is left as is and the message no longer uses file names.
  * test_netguard: all 11 pass in < 1 s on Linux/Python 3.11; the Windows stall after test 8 was not reproduced
    (output stopped mid-line, consistent with the console pausing output) — cause unconfirmed.
  Tests: 41.
- 2026-12-20 (live run research-1797738909354) — Short follow-up queries + retry worked: 3 follow-ups returned 6 / 0→retry
  6 / 6 results and added 5 new independent source groups (incl. time.com, anthropic.com). Claims still 8/8 UNVERIFIED:
  sources such as TIME appear to say related things in different words, which lexical matching cannot confirm.
  Fixed: a source that failed in this run (Wikipedia, HTTP 429) was counted as retrieved and flagged outdated using
  metadata saved by an earlier run. Retrieval counts and date/outdated checks now use this run's stage only; earlier
  metadata is not shown as if fetched now. Known: short queries can drift off-topic (e.g. "RSI taxonomy" returned
  SQL recursive-CTE pages); such pages cannot create corroboration but use part of the page budget. Tests: 42.
- 2026-12-20 (Phase 2A, branch feature/research-topic-relevance) — Topic relevance. Cases added first from the real
  off-topic pages of run research-1797738909354 (SQL recursive-CTE pages in an AI self-improvement run): 63/75 ->
  72/75. Pages failing the topic check are rejected (not indexed, not used as evidence) and counted in the follow-up
  diagnostics; follow-up and retry queries now start with the topic's first two subject words, so short queries stay
  on topic. Topic held-out 4/4 — weaker evidence than the claim-type held-out set, because its sentences were seen
  while choosing the generic-word list. Known: a page that uses the topic words in an unrelated sense can still pass;
  a relevant page using only synonyms (e.g. "MW" for megawatts) can be rejected. Tests: 44.
- 2026-12-20 (Phase 2A, live run research-1797741866939) — All three 6-word first follow-up queries returned 0 results
  while every 3–4 word retry returned 6. First queries are now at most 4 words (topic anchors + distinctive claim
  terms) and the zero-result retry at most 3. Benchmark limits tightened first (69/75), then fixed (72/75).
