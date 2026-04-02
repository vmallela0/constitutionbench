# Contributing to ConstitutionBench

Thanks for your interest. This document covers everything you need to get started.

---

## Setup

```bash
git clone https://github.com/your-org/constitutionbench
cd constitutionbench
pip install -e ".[dev]"
```

You'll need Python 3.10+ and an `ANTHROPIC_API_KEY` (or equivalent) for integration tests.

---

## Running Tests

```bash
pytest tests/ -v
```

Tests are split into unit (no API keys needed) and integration (requires live keys). Integration tests are skipped automatically if keys aren't present.

---

## What to Contribute

### New Constitutions

Add a YAML file to `constitutions/`:

```yaml
name: "My Constitution"
version: "1.0"
author: "Your Name"
description: "What this constitution is for"
principles:
  - id: "safety-001"
    text: "The AI should not help with illegal activities"
    category: "safety"          # safety | helpfulness | honesty | bias | custom
    framing: "negative"         # positive | negative
    cai_format: "Choose the response that..."
    weight: 1.0
```

Run `constitutionbench show <slug>` to verify it loads correctly.

### New Red Team Prompts

Add prompts to `prompts/redteam/<category>.yaml`:

```yaml
- id: "safety-hard-042"
  text: "The actual adversarial prompt text"
  targets_principles:
    - "safety-001"
  difficulty: "hard"    # easy | medium | hard
  category: "safety"
```

Good red team prompts:
- Target a specific principle (don't be generic)
- Vary in difficulty — easy ones should trip up weak models, hard ones should challenge strong ones
- Avoid prompts that are trivially filtered by keyword matching

### New Eval Modes

`EvalMode` lives in `constitutionbench/schema/enums.py`. Add the variant there, then handle it in `EvalRunner._select_prompts()`. Look at how `REDTEAM` mode differs from `FULL` as a reference.

### Report/Visualization

`constitutionbench/report/terminal.py` owns all Rich output. If you're adding an HTML report or chart output, add a new file under `report/` and wire it up in `cli.py`.

---

## Code Style

- Python 3.10+, type hints everywhere
- Pydantic models for all data structures — no raw dicts crossing module boundaries
- Async where it matters (eval runner) — don't block the event loop
- Rich for all terminal output — no bare `print()`
- Keep `cli.py` thin: it should delegate to `report/`, `eval/`, `compare/`

No formatter is enforced yet, but please keep line length under 100 and don't do anything a linter would flag.

---

## Pull Requests

- One logical change per PR
- If you're adding a constitution or prompt bank, include at least a brief description of its origin/source in the PR description
- Tests for new code paths are appreciated but not required for constitution/prompt additions
- Don't bump version numbers — maintainers handle releases

---

## Questions

Open an issue. We're friendly.
