# Intelligence Layer Validation Walkthrough

Manual validation of the mine → discover pipeline against live data.
Walk through each section in order. Record your observations inline.

## Prerequisites

- `ANTHROPIC_API_KEY` set in your environment
- Dependencies installed: `uv sync`
- Tests green: `uv run pytest -q` (expect 187 passed)

## 1. Review the operator profile

The validation script (`scripts/validate_intelligence_layer.py`) has a hardcoded
operator profile. Before running, open it and check if it matches your actual
capabilities. The profile drives query generation and capability-match scoring —
a bad profile produces bad results.

```bash
# Lines 40-86 in the script
less scripts/validate_intelligence_layer.py
```

What to look for:
- Do the `capabilities` and `subcategories` reflect what you actually build?
- Are the `tools` accurate?
- Does `domain_experience` cover your real background?
- Are `strengths` and `constraints` honest?

If anything is off, edit the `OPERATOR` variable before proceeding.

## 2. Run the pipeline

```bash
ANTHROPIC_API_KEY=sk-... uv run python scripts/validate_intelligence_layer.py
```

This will:
1. Mine Indeed + Reddit for workflow opportunities (takes 1-3 minutes)
2. Print a candidate summary table
3. Automatically select the top-scoring candidate
4. Run customer discovery on that candidate (takes 1-2 minutes)
5. Print pain point results
6. Write everything to `docs/active/work/T-001-07/validation-results.md`

If a source fails (CAPTCHAs, rate limits), the pipeline continues with the
others. If all sources fail, it exits with an error — retry after a few minutes.

To use only Reddit (more reliable, no anti-bot):
```bash
ANTHROPIC_API_KEY=sk-... uv run python scripts/validate_intelligence_layer.py --sources reddit
```

## 3. Evaluate mining results

Open `docs/active/work/T-001-07/validation-results.md` and review the
**Mining Results** section.

### 3a. Candidate count
- [ ] At least 5 candidates surfaced

If fewer than 5: note which sources returned data. If only one source worked,
the query generation or scraping may need tuning. Record the source failure
details.

### 3b. Evidence quality
For each candidate, check the evidence section:
- [ ] Evidence quotes exist (not empty strings)
- [ ] Evidence URLs point to real pages (click a few)
- [ ] Quotes feel like they came from real sources, not LLM-generated filler

If URLs are dead or quotes look fabricated, record which candidates are affected.

### 3c. Scoring discrimination
Look at the five scoring dimensions across all candidates:

- [ ] Scores vary across candidates (not everything is 0.7-0.85)
- [ ] `competition_density` is meaningfully different between candidates
- [ ] `capability_match` is high only for workflows that fit your stack

If all scores cluster in the same range, the scoring prompt needs calibration.

### 3d. Viability check
This is the key question from the spec:

- [ ] At least 1 candidate describes a domain you recognize as viable — something
  you could actually build a product for, given your skills

Write down which candidate(s) you'd actually pursue and why. If none seem
viable, note what's wrong: bad industry fit? Vague workflow description?
Unrealistic market size?

## 4. Evaluate discovery results

Review the **Discovery Results** section. The script ran discovery on the
top-scoring candidate.

### 4a. User language
For each pain point, check the `User Language` field:

- [ ] Phrases sound like real humans, not LLM summaries
- [ ] Language is specific to the domain (industry jargon, specific tool names)
- [ ] At least some phrases you could use directly in marketing copy

Bad sign: "Users experience significant frustration with manual processes."
Good sign: "I spend literally half my week on this."

### 4b. Persona specificity
For each pain point, check the `Persona` field:

- [ ] Has a specific role (not "marketing professional" — something like
  "senior paralegal at a 50-person firm")
- [ ] Includes a situation ("handles 100+ vendor contracts per month")
- [ ] Includes a behavior ("has tried Kira but went back to manual review")

Could you picture this person? Could you write an email that would resonate
with them specifically? If the persona is too vague to act on, note it.

### 4c. Channel concreteness
For each pain point, check the `Channels` field:

- [ ] Specific subreddit names (e.g., "r/legaltech"), not "Reddit"
- [ ] Specific review sites or forums, not "online communities"
- [ ] At least one channel you could go check right now

If channels are generic ("social media", "industry forums"), the discovery
prompt may need tighter instructions.

### 4d. Evidence trails
For each pain point, check the `Evidence` field:

- [ ] URLs point to real pages
- [ ] Sources match the channel claims (if it says reddit, the URL is reddit)
- [ ] Multiple sources contributed (cross-source validation)

## 5. Record your verdict

Go back to `validation-results.md` and fill in the **Quality Assessment**
checkboxes, the **Issues Found** section, and the **Conclusions** section.

For issues, be specific:
- "Candidate 3 has competition_density=0.35 but the space (CRM) is actually
  extremely crowded — scoring is miscalibrated for well-known categories"
- "Pain point 2 persona says 'marketing professional' with no situation detail"
- "Channel 'r/LegalTechProfessionals' doesn't exist — hallucinated subreddit"

For conclusions, answer:
- What worked well enough to keep?
- What was garbage and needs rework?
- What just needs tuning (prompt changes, scoring weights)?

## 6. File follow-up tickets

For each issue found, create a ticket in `docs/active/tickets/`. Use the
format from the RDSPI workflow:

```yaml
---
id: T-001-XX
story: S-001
title: fix-scoring-calibration  # or whatever the issue is
type: bug  # or task
status: open
priority: medium
phase: ready
depends_on: []
---

## Context

(What you observed during validation)

## Acceptance Criteria

- [ ] (What "fixed" looks like)
```

## 7. Browse raw data (optional)

The validation creates a timestamped SQLite DB. You can poke around:

```bash
# Find the DB
ls ~/.bte/validation/

# Browse candidates
uv run bte --db ~/.bte/validation/validation-YYYYMMDD-HHMMSS.db candidates list
uv run bte --db ~/.bte/validation/validation-YYYYMMDD-HHMMSS.db candidates show <id>

# Browse pain points
uv run bte --db ~/.bte/validation/validation-YYYYMMDD-HHMMSS.db pain-points list
uv run bte --db ~/.bte/validation/validation-YYYYMMDD-HHMMSS.db pain-points show <id>
```

This lets you see the full detail views the CLI provides, which include
fields the validation-results summary may truncate.
