# PR Code Tour

Generate a guided walkthrough (a "tour") of a GitHub pull request so a human reviewer can genuinely understand a large diff: the high-level intent, every changed file and what it does, meaningful change-by-change stops, cross-file code-path trails, the major technical decisions, and the blast radius on other systems.

**This skill PRESENTS and POINTS — it does not judge.** No severity verdicts, no "should fix" — that is `/code-review`'s job. The only editorializing allowed is the attention-flag vocabulary defined at the bottom.

Source of truth: this file lives in `~/mycase/code-review-tour/skill/code-review-tour.md`, symlinked into `~/.claude/commands/`. Repo layout and data locations are documented in the repo README.

Arguments: `$ARGUMENTS`

The first token is the PR number (or full URL), and is OPTIONAL. Everything after is treated as **focus instructions** — areas the tour should emphasize. Examples:
- `/code-review-tour` — tour the PR for the current branch
- `/code-review-tour 1046` — tour PR #1046
- `/code-review-tour https://github.com/org/repo/pull/958 focus on the outbox consumer flow`

Output contract (all five, in order):
1. A per-PR tour directory at `~/.claude/code-review-tour/tours/<repo>-pr<number>/` with the markdown artifact (`tour.md`) and the UI data (`tour.json`)
2. The **Tour UI** served on localhost and opened in the browser (Phase 4.5) — GitHub-style line comments, batched "Synthesize these (N)", finish handoff
3. An offered stop-by-stop chat walkthrough as a parallel surface — chat comments and UI batches land in the SAME **review ledger**
4. If the ledger is non-empty: a synthesized review (inline comments + overall summary) posted to GitHub ONLY after the user approves the exact payload
5. A debrief that updates the reviewer-context files (and, with explicit approval, this skill file itself)

## Phase 0: Repository Verification

Identical to `/code-review` Phase 0: parse `$ARGUMENTS`; resolve the PR from URL (find + `cd` into the matching local clone via `git remote -v`), from a bare number (verify with `gh pr view <number> --json url`), or from the current branch (`gh pr view --json number,url`). If resolution fails at any point, **STOP and tell the user** — never guess. Tell the user which PR was resolved before proceeding.

## Phase 1: Worktree Setup

1. Enter a worktree named `pr-tour-<number>` using the `EnterWorktree` tool (distinct from `pr-review-<number>` so a concurrent review doesn't collide).
2. Verify with `git rev-parse --show-toplevel` — the path MUST contain `pr-tour-<number>`. If not, **STOP**. Never fall back to the main working tree.
3. `gh pr checkout <number>`, then verify with `git branch --show-current`.

## Phase 1.5: Load Reviewer Context

Read both files:
- `~/.claude/code-review-tour/preferences.md` — **personal** reviewing taste (never committed to the repo)
- `~/mycase/code-review-tour/patterns.md` — **team/repo failure modes** (shareable, versioned alongside this skill)

Preferences (always on):
- **Standing priorities** → treat each as a permanent focus instruction, same weight as CLI focus instructions. The tour must explicitly address each one (even if only to note "checked, nothing relevant in this PR").
- **Presentation preferences** → shape the artifact and walkthrough accordingly.
- **Observations** → keep in mind; if this PR triggers one again, note it for promotion in Phase 6.

Patterns (conditional): each entry is a *trigger* (what kind of change activates it) → *checks* (the known traps). In Phase 3, match triggers against the change map. Every activated pattern MUST be resolved at the matching stop or Blast Radius entry — either a 🔍 flag with the specific concern, or an explicit "checked, clean". Untriggered patterns are never mentioned; no checklist theater.

If either file is missing, create it from its template at the bottom of this skill and continue.

## Phase 2: Gather Context

Run in parallel where possible:

- **Metadata**: `gh pr view <number> --json title,body,headRefName,baseRefName,additions,deletions,files,commits,reviews,comments,labels,author`
- **Diff**: `gh pr diff <number>` — if large, save to a temp file and read in chunks.
- **Commits**: the commit sequence often reveals the author's own narrative ordering — use it as a hint for stop ordering.
- **CI & mergeability**: `gh pr checks <number>` and `gh pr view <number> --json mergeable,mergeStateStatus`. Failing checks (in mycase_hal, especially the `sql_audit` gate), merge conflicts, or a badly stale base change how the PR should be read — surface in Orientation. A non-default base branch usually means a stacked PR: say so explicitly and scope the tour to this PR's own diff.
- **Concurrent work**: check open PRs touching this PR's core files (`gh pr list --state open --json number,title,files` and intersect). Overlaps get a one-line note in Orientation — in-flight collision risk is something reviewers routinely lack.
- **Existing reviews & comments**: `gh api repos/{owner}/{repo}/pulls/<number>/reviews` and `.../comments`. These are NOT for triage — they annotate stops with the 💬 flag so the reader sees where discussion already exists.
- **JIRA**: extract `[A-Z]+-\d+` from title/body/branch; fetch via the Atlassian MCP tool (see `_jira-helpers.md` R1). The ticket's intent is cross-checked against the code in Orientation. Continue without it if unavailable.
- **Full files**: for every changed file, read the FULL file, not just hunks. Trails and the change map depend on surrounding context.
- **Related-but-unchanged**: for each changed file, note related files that were NOT changed (tests for new code, migration for model change, serializer for new field, callers of changed signatures). Feeds Blast Radius 🕳 entries.

## Phase 3: Build the Tour Model

Build these five structures before writing anything. For **large PRs (> ~1500 changed lines or > ~25 files)**, fan out subagents: one per semantic area to draft stop narrations (each returns structured markdown with hunk references), plus one per candidate trail to trace the call chain. Synthesize, verify, and write in the main context — the map must be coherent in one head. Match pattern triggers (Phase 1.5) against the change map here and carry the activated checks into the relevant stops and Blast Radius.

### 3a. Change Map with weight classes

Classify every changed file:

| Weight | Meaning |
|--------|---------|
| `core` | The point of the PR — where the real behavior change lives |
| `supporting` | Adapts to the core change (call-site updates, type plumbing, config) |
| `mechanical` | Renames, lockfiles, generated artifacts, formatting — skimmable |
| `tests` | Test files |

In mycase_hal, check generated/copied artifacts (per AGENTS.md: `services/api/app/docs/*`, `services/authorizer/lib/`, etc.) — mark those `mechanical` and point at the true source.

### 3b. Decision Ledger

Identify the 3–7 real technical decisions embodied in the diff: new table vs. new column, sync call vs. queued task, where an abstraction boundary landed, error-handling strategy, backfill approach, retry semantics. For each: what was decided, where it lives (file:line), what it implies, and what the implicit alternative was. Only decisions actually visible in the code — do not invent counterfactuals.

### 3c. Stops

One stop = one **meaningful change**, not one file. A stop may span hunks across several files; a big file may contain several stops. Order stops by **dependency order** — schema → models → business logic → API/interface surface → wiring/config → tests — never alphabetically. Each stop gets: a title, its files/hunks, a narration (what changed, why, how it connects to the previous and next stop), and any attention flags.

Assign each stop a **review priority**: `must` (core behavior, decision-dense, pattern-triggered, blast-radius-touching, or lacking test coverage), `should`, or `skim`. Priorities drive Orientation's suggested reading order and its time-boxed line — "show them what's most important" is the product.

### 3d. Trails

For each major runtime flow the PR touches (usually 1–4): walk it end-to-end across files — e.g. "webhook lands at endpoint X → validated in Y → enqueues task Z → worker consumes → writes table W". Each step: file:line, marked **new / modified / unchanged**, with a short code excerpt for new/modified steps.

**Trails must be grep/read-verified call chains.** Every edge (A calls B) must be confirmed by reading the call site — never narrated from plausibility. If an edge cannot be verified, mark it 🕳 as a possible discontinuity instead of papering over it. Include a Mermaid sequence diagram per trail.

### 3e. Blast Radius

External contracts touched, each verified against the diff and codebase:
- DB migrations — locking behavior, backfill dependencies, downgrade path
- API request/response shapes (breaking vs. additive)
- Queue/event/topic schemas (SQS messages, outbox events, Celery signatures)
- Env vars, config, feature flags (and whether `.env` / `.env.dev.tmpl` were updated)
- Shared-library surfaces (`hal-utils`, `catalyst-context`) that other services import
- **Callers not updated** — grep for callers of every changed function/signature; list any call site not in the diff
- **Expected but missing** — from the Phase 2 related-but-unchanged check

## Phase 4: Write the Tour Artifacts

Create the per-PR tour directory `~/.claude/code-review-tour/tours/<repo>-pr<number>/` and write BOTH artifacts (re-touring overwrites; the recorded head SHA makes staleness detectable). Tell the user the paths.

1. **`tour.md`** — the markdown artifact (template below).
2. **`tour.json`** — the same tour model as data for the Tour UI. All narrative fields are markdown strings; each stop's `diff` is raw unified diff text for exactly that stop's hunks; `fullDiff` is the COMPLETE PR diff (`gh pr diff <number>` output) — it powers the commentable Total Diff section and every code deep-link. **Cite code as `path:line` everywhere** (narration, `decisions[].where`, trail `steps[].where`, blast radius) — the UI auto-links every such reference into the Total Diff. Schema:

```json
{
  "meta": {"title", "number", "repo", "base", "head", "sha", "files", "additions", "deletions", "commits"},
  "fullDiff": "<complete unified PR diff>",
  "orientation": {"summary", "ci", "mergeable", "baseNote", "concurrent",
                  "standingPriorities": [], "activatedPatterns": [], "readingOrder", "timeBoxed", "flagIndex"},
  "changeMap": [{"file", "area", "weight", "what", "stops": []}],
  "decisions": [{"id", "decision", "where", "implies", "alternative"}],
  "stops": [{"id", "priority", "title", "flags": ["decision"|"scrutinize"|"discussed"|"gap"],
             "files": [], "narration", "connects": {"prev", "next"}, "diff"}],
  "trails": [{"id", "name", "mermaid", "steps": [{"n", "what", "where", "status", "note"}]}],
  "blastRadius": {"sections": [{"title", "body"}], "callersNotUpdated", "expectedMissing"},
  "coverage": {"rows": [{"stop", "testedBy", "gaps"}], "todos", "questions"}
}
```

Validate before serving: `python3 -c "import json; json.load(open('<dir>/tour.json'))"`.

`tour.md` template:

```markdown
# Tour: <PR title> (#<number>)
<owner>/<repo> · <base> ← <head> @ <short-sha> · <N> files · +<add>/−<del> · <N> commits · toured <date>

## 1. Orientation
<What this PR does and why — PR body + JIRA cross-checked against what the code ACTUALLY does; call out discrepancies explicitly.>
CI: <checks summary, incl. sql_audit> · Mergeable: <state> · Base: <note if non-default → stacked>
Concurrent work: <open PRs overlapping these files, or "none">
<Standing priorities from preferences: one line each on whether/where this PR touches them.>
Activated patterns: <trigger → where it's resolved, or "none triggered">
Suggested reading order: <stop sequence, e.g. "Stops 1–3, Trail A, Stops 4–6, Blast Radius">
Time-boxed? <the must-priority path, e.g. "~30 min: Stops 2, 5, Trail A, Blast Radius">
Flags: <count of ⚠ / 🔍 / 💬 / 🕳 with one-line index>

## 2. Change Map
| File | Area | Weight | What it does | Stops |
|------|------|--------|--------------|-------|
<grouped by semantic area; mechanical files collapsed to one row per group where sensible>

## 3. Decision Ledger
| # | Decision | Where | Implies | Alternative was |
|---|----------|-------|---------|-----------------|

## 4. Stops
### Stop <N> (<must|should|skim>): <title> <flags>
Files: <file:line list>
<Narration: what changed, why, how it connects. ← Stop N−1 because …; → Stop N+1 because …>
```diff
<the relevant hunks, trimmed to what matters>
```

## 5. Trails
### Trail <A>: <flow name>
```mermaid
sequenceDiagram
  <participants and calls, changed steps annotated>
```
| Step | Where | Status | Note |
|------|-------|--------|------|
| 1. <what happens> | file:line | new/modified/unchanged | <excerpt or link to stop> |

## 6. Blast Radius
<subsections per contract type; explicit "none" where checked and clean>
**Callers not updated:** <grep-verified list, or "none">
**Expected but missing:** <🕳 list, or "none">

## 7. Coverage & Open Questions
| Stop | Tested by | Gaps |
|------|-----------|------|
<TODOs found in the diff>
<Questions worth asking the author — questions, not verdicts>
```

## Phase 4.5: Launch the Tour UI

The UI is the primary review surface. Assets live in this repo: `~/mycase/code-review-tour/assets/server.py` + `tour.html` (single-file page; diff2html + Mermaid + marked via CDN).

1. Start the server as a **background** Bash task:
   `python3 ~/mycase/code-review-tour/assets/server.py --dir ~/.claude/code-review-tour/tours/<repo>-pr<number> --port 8790`
   It prints `TOUR_URL http://127.0.0.1:<port>` (auto-increments past busy ports). Parse the URL, verify `/health` with curl, then `open <url>`.
2. Tell the user how it works: hover any diff line → `+` to comment (or "Comment on this stop"); **Synthesize these (N)** sends the pending batch to Claude and clears it — keep touring; polished drafts appear under each raw comment; **Finish review** hands off for final approval + posting. Chat stays live in parallel.
3. **Batch loop** — while the server runs, wait with the Monitor tool for the next unprocessed `batches/batch-<n>.json` in the tour dir. When one lands:
   - Run Phase 5.5 step 1 (polish) on its comments.
   - Write `results/batch-<n>.json` as `[{"id": "<comment id>", "polished": "<final text>"}, ...]` — the page polls and threads these under the user's raw comments.
   - Merge the batch into `ledger.json` (status `synthesized`), then resume waiting. Never post to GitHub from the batch loop.
4. **Finish** — the Finish button makes the server write `finish.json` (full comment state) and exit; the background task completing wakes this session. Read `finish.json`, reconcile with `ledger.json`, then run Phase 5.5 steps 2–4 (summary, payload approval in chat, post).
5. If the server dies without `finish.json`, just restart it — the page retries unacked sends and nothing is lost (localStorage + `pending.json` + batch files on disk).

## Phase 5: Interactive Walkthrough (chat surface)

With the UI open, also print **Orientation + Change Map + Decision Ledger** (compact) in chat and offer: walk the stops in order / start with a trail / browse the UI only. Chat comments and UI batches land in the SAME ledger. On large PRs, don't make the reviewer wait: present Orientation + Change Map as soon as Phases 3a–3b settle, while stops and trails are still being built — the complete artifacts land when Phase 4 finishes.

If walking:
- One stop per message: narration + trimmed hunks, ending with a position marker like `[Stop 3/9 — next: API surface]`.
- Navigation: `next`, `back`, `jump <n>`, `trail <x>`, `expand` (show surrounding full-file context), `background` (explain the pre-existing architecture/flow this stop modifies — read the surrounding code, not just the diff), `map` (re-show change map), `ledger` (show captured comments), `drop <n>` (remove a ledger entry), `synthesize` (polish the current batch of ledger entries into drafts without ending the tour), `done`.
- Answer any question at a stop by actually reading code in the worktree — never from memory of the diff.
- **Silently track debrief signals**: which stops the user drilled into or questioned, which they skipped, what they asked about that the tour hadn't surfaced.

### Review ledger (comment capture)

The walkthrough doubles as comment capture. When the user voices a critique, concern, or ask at a stop — whether prefixed (`comment: ...`, `c: ...`) or just stated naturally — add it to the ledger and confirm in one line: `📝 ledger #3 — worker/tasks.py:88`. If it's ambiguous whether a remark is a comment or a question for you, ask. Ledger entries record: `# | file:line(s) | the user's draft, verbatim | stop/trail of origin`. **Persist every entry to the ledger file (see Phase 5.5) as soon as it's captured** — not at synthesis time. Questions the user asked that revealed a real concern can be offered as ledger entries ("want that on the ledger?") but never auto-added.

## Phase 5.5: Synthesize & Post the Review

Synthesis is **batched and repeatable**: `synthesize` may run any number of times mid-walkthrough — each run takes the not-yet-synthesized ledger entries, performs step 1, shows the polished drafts, and returns to the tour so the user keeps going. `done` triggers the final assembly (steps 2–4) over ALL batches. Skip silently only if the ledger never had entries.

**Persistence: every comment is saved to disk the moment it's captured.** Maintain `~/.claude/code-review-tour/tours/<repo>-pr<number>/ledger.json`, one record per comment: `{id, file, line, side, raw, polished, batch, status: pending|synthesized|posted|dropped, origin}`. Update it on capture, synthesis, drop, and post — a crash or context loss must never lose a comment. `raw` is never overwritten; `polished` sits beside it.

**Re-tours:** if a ledger already exists for this PR (new commits since the last tour), validate every entry's file:line against the fresh diff — remap drifted anchors, and flag any entry whose target hunk disappeared rather than silently dropping it.

1. **Polish each entry in the batch** into a reviewer-voice inline comment: preserve the user's intent and technical substance exactly — sharpen wording, fix grammar, backtick code identifiers, add file/line specificity and code references. Do not soften or editorialize. Map each to `path` + `line` + `side` in the current diff. Show raw → polished side by side; the user can `rework <id>: <guidance>` in any later batch. **No raw, unpolished comment ever goes to GitHub.**
2. **Draft the overall summary** in the user's voice: 1–2 sentence assessment, then themes organized by the tour's structure (decisions reacted to, trails with concerns, blast-radius asks). The user's comments drive the content — tour narration is background, not filler.
3. **Present the complete payload for approval**: every inline comment (with target file:line) plus the summary body, verbatim as it will post. Offer: `post` / edit specific entries / `save only` (write to `~/.claude/code-review-tour/tours/<repo>-pr<number>/review.md` and do not post).
4. **On explicit approval only**, post via the same mechanics as `/code-review` Phase 5: `gh api repos/{owner}/{repo}/pulls/<number>/reviews --method POST` with piped JSON (never `--raw-field` for the comments array), `event: "COMMENT"`, batching if >15 inline comments. Report the posted review URL.

This is the user's review, not Claude's: no findings are added that the user didn't raise. If Claude spotted something 🔍-worthy during the tour that the user didn't comment on, mention it ONCE before step 3 as "not on the ledger — want it included or handled via /code-review?" and respect the answer.

## Phase 6: Debrief → Reviewer Context (the learning loop)

Runs after the walkthrough ends (or after artifact delivery if the user self-reads). Keep it to ONE short message unless the user engages. If the user says "skip", record nothing.

1. **Ask** (briefly): Which parts earned their place? What did you have to dig for yourself that the tour should have surfaced? What was noise?
2. **Harvest implicit signals** gathered in Phase 5 — a question the user asked that the tour didn't answer is a stronger signal than anything they say in the debrief. Ledger entries are prime signal: what the user commented on is what they review for — recurring themes become Observations/Standing priorities.
3. **Classify each learning**:
   - *Review-content preference* (a thing to always check: e.g. "always trace transaction boundaries in worker tasks") → `Standing priorities`, or `Observations` if it's the first occurrence and confidence is low.
   - *Presentation preference* (how to show: e.g. "trails before stops", "collapse test hunks") → `Presentation preferences`.
   - *Team/repo failure mode* (a class of change with a known trap that would bite any reviewer, not just this user) → `~/mycase/code-review-tour/patterns.md` as trigger → checks, citing the PR/incident.
   - *Structural skill change* (phases, template, ordering) → propose a concrete edit to `~/mycase/code-review-tour/skill/code-review-tour.md`, show the diff, apply ONLY with explicit approval. If deferred, append to the V2 / Backlog section below.
   - *One-off, PR-specific* → do not record.
4. **Curate, don't append**: date every entry with the PR reference and a one-line *why*. Merge duplicates. Promote an Observation to Standing after it appears in 2+ debriefs. Delete entries the user contradicts. Keep files tight — if entries exceed ~50 lines, consolidate.

**Miss log — the highest-value learning:** anytime, not only at debrief — if the user reports the tour missed something (another reviewer caught it, a bug shipped, "the tour missed X on PR N"), record it immediately: `patterns.md` if it's a conditional failure mode, preferences if it's taste. Tag the entry `(miss)`.

## Phase 7: Cleanup

Exit and remove the worktree: `ExitWorktree` with `action: "remove"` and `discard_changes: true`. The tour artifact and ledger live outside the worktree and survive.

## Attention Flags (the only editorializing allowed)

| Flag | Meaning |
|------|---------|
| ⚠ decision | A deliberate technical choice the reviewer should evaluate (indexed in the Decision Ledger) |
| 🔍 scrutinize | Load-bearing or easy-to-miss — slow down here (contract change, tricky concurrency, splice point into an existing flow, activated pattern) |
| 💬 discussed | An existing review thread touches this spot |
| 🕳 gap | Expected-but-missing, or an unverifiable trail edge |

Flags point; they never conclude. Factual observations are allowed ("callers in `router/handlers.py` were not updated"); judgments are not ("this is wrong", "should fix"). If a real defect jumps out while touring, mark 🔍 with the factual observation and suggest running `/code-review` — do not review inside the tour.

## Important Rules

1. **Tour content is never posted to GitHub.** The only thing that may post is the Phase 5.5 review — composed solely of user-raised comments, after the user approves the exact payload. Nothing posts without that approval.
2. **Dependency order, never alphabetical.** The reading order is the product.
3. **Trails are verified, not narrated.** Every call edge is confirmed by reading the call site. Unverifiable edges are 🕳, not prose.
4. **Weight classes are honest.** Don't inflate mechanical churn into stops; don't bury a core change inside a "misc" group.
5. **Cross-check stated intent against the code.** If the PR body says X and the code does X+Y, Orientation says so.
6. **Standing priorities are always addressed** (even when the answer is "not touched by this PR"), **and triggered patterns are always resolved** — 🔍 with the specific concern, or an explicit "checked, clean".
7. **The debrief is part of the skill.** Don't skip it silently — but respect "skip".
8. **Stay in your lane.** No severities, no approval recommendations. `/code-review` exists.

## Preferences file template (used by Phase 1.5 on first run — personal, lives at `~/.claude/code-review-tour/preferences.md`)

```markdown
# Code Review Preferences — <user>
Read by /code-review-tour Phase 1.5; updated by Phase 6 debriefs.
Curate: merge duplicates, delete stale/contradicted entries, promote Observations after 2+ occurrences.

## Standing priorities (permanent focus — every tour must address each)

## Presentation preferences (how tours are shaped)

## Observations (candidates — promote to Standing after 2+ debriefs)
```

## Patterns file template (used by Phase 1.5 on first run — team-shareable, lives at `~/mycase/code-review-tour/patterns.md`)

```markdown
# Review Patterns — recurring failure modes (team/repo level)
Read by /code-review-tour Phase 1.5 and /code-review. Conditional: a pattern applies ONLY when its trigger matches the PR's changes; every triggered pattern must be resolved (🔍 or "checked, clean").

## <repo or domain>
- **<trigger — what kind of change>** → check: <the specific traps>. (added YYYY-MM-DD, source PR/incident; tag `(miss)` if learned from a miss)
```

## V2 / Backlog

(The Claude Tour UI shipped 2026-07-02 — `assets/tour.html` + `assets/server.py`, integrated as Phase 4.5.)

- **Static no-server fallback for the Tour UI**: localStorage-only mode + "Export review" button copying structured JSON to clipboard, for when a localhost server isn't possible.
- **GitHub pending-review mode** (no-build interim): user drops draft comments as a PENDING review in GitHub's UI while touring; on "synthesize my review", read the pending review + comments via `gh api` (author can see own PENDING reviews), then run Phase 5.5 steps 1–4 on those drafts.
- **Pattern bootstrap from history**: one-time mining pass over past PR review comments in mycase_hal (Trevor's/Vishal's recurring themes) to grow `patterns.md` from real review history rather than only debriefs.
- Optional VS Code CodeTour emission (`.tours/pr-<n>.tour`) for stepping through stops in-editor against the checked-out branch.
- Local-diff mode (`git diff main...HEAD` with no PR) for pre-PR self-orientation.
- Plugin packaging for the 8am marketplace (like `8am-harness`) once the repo shape settles.
