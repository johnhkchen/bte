# S-003 Planning Pass

## Task

Research what Sub-Project 3 (MVE Pipeline) should look like, then create the
story and tickets. This follows the same process used for S-002.

## Context

- **Full spec**: `docs/knowledge/specification_first_draft.md`
  - Section 4.3 (Module 2A: MVE Generator) is the primary section
  - Section 4.4 (Module 2B: Experiment Factory) — MVE Generator produces input
    for this, but Experiment Factory is NOT in Sub-Project 3 scope
  - Section 6, Sub-Project 3 block defines the epics and validation criteria
- **Existing patterns**: `docs/active/stories/S-001.md` and `docs/active/stories/S-002.md`
  for story format; `docs/active/tickets/T-001-*.md` and `docs/active/tickets/T-002-*.md`
  for ticket format and granularity
- **RDSPI workflow**: `docs/rdspi-workflow.md` defines ticket frontmatter fields
  and phase lifecycle
- **What's built**:
  - Intelligence Layer (S-001): complete — produces DomainCandidates and PainPoints
  - Signal Infrastructure (S-002): complete — experiments, signals, scoring,
    thresholds, portfolio review
  - `src/bte/modules/mve_generator/` exists as empty stub
  - Core models in `src/bte/core/models.py` (Experiment, PainPoint, etc.)
  - DB layer in `src/bte/core/db.py`
  - LLM wrapper in `src/bte/core/llm.py`
  - Scraping infrastructure in `src/bte/core/scraper.py`
- **What's NOT in scope**: Experiment Factory (2B) is Sub-Project 3 in the spec
  but the spec's Sub-Project 3 description focuses on MVE + moron integration.
  Read the spec carefully to determine exact scope.

## Steps

1. **Read the spec sections**:
   - Section 4.3 (MVE Generator) for module requirements
   - Section 4.4 (Experiment Factory) to understand the boundary — what's SP3 vs later
   - Section 6, Sub-Project 3 for epics, scope, and validation criteria
   - Section 5.1 for any data contracts relevant to MVE output

2. **Read the existing stories and a few tickets** to match format:
   - `docs/active/stories/S-002.md` (most recent, best pattern to follow)
   - `docs/active/tickets/T-002-01.md` and `T-002-04.md` (for format reference)
   - Note the file-boundary constraint pattern used in S-002 for parallel tickets

3. **Read what's already built** that the MVE pipeline will consume or extend:
   - `src/bte/core/models.py` — PainPoint model (MVE input), any MVE-related models
   - `src/bte/core/db.py` — existing tables
   - `src/bte/core/llm.py` — LLM wrapper the MVE generator will use
   - `src/bte/modules/mve_generator/__init__.py` — the stub
   - `src/bte/modules/experiment_factory/__init__.py` — check if this is in scope

4. **Design Story S-003** with 5-7 tickets:
   - Follow the dependency-DAG pattern from S-001 and S-002
   - Look for natural parallelism (S-001 had 2 parallel starters, S-002 had
     a parallel middle pair)
   - If parallel tickets exist, add file-boundary constraints (see S-002 pattern)
   - Keep tickets sized to 1-2 focused implementation sessions
   - The operator is solo, building this for themselves

5. **Write the files**:
   - `docs/active/stories/S-003.md`
   - `docs/active/tickets/T-003-01.md` through `T-003-0N.md`

## Spec Sub-Project 3 Epics (for quick reference)

From the spec section 6:
- Value proposition generator (pain point → one-liner)
- Landing page generator (templated static sites with analytics)
- Moron integration for explainer video generation
- Deployment automation (one-command push to hosting)
- Analytics integration (page views, signups, video engagement)
- Channel-specific copy generation (social, email, ad copy)

## Key Design Questions to Resolve During Planning

1. Is Experiment Factory (2B) in scope for S-003, or just MVE Generator (2A)?
   The spec's Sub-Project 3 title is "MVE Pipeline (MVE Generator + Moron
   Integration)" — suggests 2B is deferred.
2. Does moron actually exist as an available tool? The spec says "degrades
   gracefully without it." Plan for the without-moron path as primary.
3. What's the deployment target? Spec says "static site on
   Vercel/Netlify/Cloudflare Pages." Pick one or make it pluggable.
4. How does MVE output feed into Signal Evaluator? The experiment creation
   (T-002-01) and signal recording (T-002-02) are the integration points.
