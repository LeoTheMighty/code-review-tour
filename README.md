# code-review-tour

A guided-walkthrough system for reviewing large PRs with Claude Code. Instead of scrolling a raw diff or delegating the whole review to an agent, `/code-review-tour` builds a **tour**: what the PR does, which files matter (and which are noise), the major technical decisions, change-by-change stops in dependency order, verified cross-file code-path trails, and the blast radius on other systems. The reviewer judges; the tour presents and points.

## How it works

1. **Resolve & isolate** — resolve the PR (current branch, number, or URL), check it out in a `pr-tour-<n>` worktree.
2. **Load reviewer context** — personal preferences + team failure-mode patterns (see below).
3. **Gather** — diff, full files, commits, CI/mergeability, concurrent open PRs, existing review threads, JIRA intent.
4. **Build the tour model** — change map with weight classes, decision ledger, prioritized stops (`must`/`should`/`skim`), grep-verified trails, blast radius.
5. **Walk** — persistent markdown artifact + interactive stop-by-stop walkthrough in chat. Comments voiced at any stop land in a **review ledger** (persisted immediately), `synthesize` polishes batches mid-tour, and `done` assembles inline comments + summary, posting to GitHub only after the exact payload is approved.
6. **Learn** — a debrief routes learnings to the right store: personal taste → preferences, team failure modes → `patterns.md`, structural changes → proposed edits to the skill itself. Misses ("the tour didn't catch X") are the highest-value entries.

Attention flags are the only editorializing: ⚠ decision · 🔍 scrutinize · 💬 discussed · 🕳 gap. No severities, no verdicts — `/code-review` exists for that.

## Layout

```
skill/code-review-tour.md   the skill (symlinked into ~/.claude/commands/)
patterns.md                 team/repo failure modes — conditional trigger → checks (versioned, shareable)
templates/preferences.md    empty personal-preferences template
assets/tour.html            the Tour UI — single-file GitHub-style review page (diff2html + Mermaid via CDN)
assets/server.py            stdlib-only localhost broker between the browser and the Claude session
```

Personal data deliberately lives OUTSIDE this repo, in `~/.claude/code-review-tour/`:

- `preferences.md` — your reviewing taste (standing priorities, presentation, observations)
- `tours/<repo>-pr<n>/` — per-PR tour dirs: `tour.md`, `tour.json`, `ledger.json`, comment `batches/` and polished `results/` (contain private PR content)

## The Tour UI

Phase 4.5 serves `tour.json` through `server.py` and opens the page: sidebar itinerary (waypoint dots + trail line), prioritized stops with inline diffs, Mermaid trail diagrams, and a **Total Diff** section holding the complete PR diff. Every `path:line` reference anywhere in the tour (narration, decision ledger, trail step tables, blast radius) is auto-linked: click to slide to that code in the Total Diff (flash-highlighted), comment there, then return via the back pill or the browser back button — navigation is `#` hash-based so history just works. Comments are anchored by file+line, so a thread shows both at its stop and in the Total Diff. Hover a diff line → `+` → comment (GitHub-style pending threads, mirrored to disk instantly). **Synthesize these (N)** sends the pending set to Claude as a batch and clears it — keep touring; Claude's polished draft threads under each raw comment (that polished text is what will post). Comment on a draft to request rework in the next batch. **Finish review** exits the server, which wakes the Claude session for the overall summary, payload approval in chat, and posting. Crash-safe by construction: localStorage + `pending.json` mirror + batch files on disk.

## Install

```bash
ln -s ~/mycase/code-review-tour/skill/code-review-tour.md ~/.claude/commands/code-review-tour.md
```

Then run `/code-review-tour [<pr-number-or-url>] [focus instructions]` from Claude Code in the target repo. Missing context files are created from templates on first run.

## The two knowledge layers

- **`preferences.md` (personal, always-on)** — what *you* always want emphasized. Every tour must address each standing priority, even if only "not touched by this PR".
- **`patterns.md` (team, conditional)** — recurring failure modes keyed by *trigger*: "Alembic migration touched → check backfill blocking, NOT NULL on backfilling columns, …". A pattern activates only when the PR's changes match its trigger, and every activated pattern must be resolved in the tour (🔍 or "checked, clean"). Grown from debriefs, misses, and incidents.

`/code-review` (the verdict-producing sibling skill) reads both files too, so the same knowledge sharpens autonomous reviews.

## V2 roadmap (specced in the skill's Backlog section)

- Static no-server fallback for the Tour UI (localStorage + export-to-clipboard).
- GitHub pending-review mode (use GitHub's own draft comments as the capture surface).
- Pattern bootstrap by mining past PR review comments.
- VS Code CodeTour emission; local-diff (no-PR) mode; 8am-marketplace plugin packaging.
