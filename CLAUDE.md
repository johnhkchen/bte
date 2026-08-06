# CLAUDE.md

## Project

bte — LLM-native business turnaround engine: closed-loop demand discovery, validation, and experimentation system.

## Stack

- Python 3.12+, uv for package management
- SQLite (stdlib) for local-first storage
- Click CLI (`bte` command)
- Pydantic models for data contracts between modules
- httpx + beautifulsoup4 for web scraping
- Direct Anthropic API with thin wrapper (no frameworks)

## Commands

```bash
uv sync                    # Install dependencies
uv run bte --help          # CLI help
uv run bte status          # System status
uv run pytest              # Run tests
uv run ruff check src/     # Lint
```

## Source Layout

```
src/bte/
  cli/                     # Click CLI commands
  core/                    # Shared infrastructure
    models.py              # Pydantic data contracts (spec section 5.1)
    db.py                  # SQLite storage layer
    llm.py                 # Thin Anthropic API wrapper
    config.py              # Operator profile and system config
  modules/                 # One package per BTE module
    workflow_miner/        # 1A: Domain candidate discovery
    customer_discovery/    # 1B: Deep pain point research
    mve_generator/         # 2A: Minimum viable experiment generation
    experiment_factory/    # 2B: Prototype building
    signal_evaluator/      # 2C: Central signal scoring
    domain_translator/     # 3A: Capability-to-buyer language
    partnership_matchmaker/ # 3B: Contact-experiment matching
    exposure_scheduler/    # 3C: Outreach pipeline
    portfolio_manager/     # 4A: Weekly experiment review
    auto_documentarian/    # 4B: Automatic case studies
tests/
```

## Data Flow

Modules communicate through shared SQLite DB. State changes act as implicit events.
Core data types: DomainCandidate → PainPoint → Experiment → Signal (see `core/models.py`).

## Spec Reference

Full specification: `docs/knowledge/specification_first_draft.md`

### Directory Conventions

```
docs/active/tickets/    # Ticket files (markdown with YAML frontmatter)
docs/active/stories/    # Story files (same frontmatter pattern)
docs/active/work/       # Work artifacts, one subdirectory per ticket ID
docs/knowledge/         # Reference documents and specifications
```

---

The RDSPI workflow definition is in docs/rdspi-workflow.md and is injected into agent context by lisa automatically.
