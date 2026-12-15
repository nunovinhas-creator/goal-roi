# Review Scope

## Target

`scangoal/` — Python package (~17.6k LOC, 53 files incl. `trust/` subpackage and `prospective_protocol.json`) of a football betting scan/alert system: parsing, decision audit, Betfair/Polymarket observers and shadow trading, LLM integration (llm.py, llm_eval.py, llm_budget.py), Telegram notifications, reporting, authorization/session guards.

## Files

All files under `scangoal/` (largest: brain.py, notify.py, report.py, llm_eval.py, event_audit.py, polymarket_observer.py, polymarket_shadow.py, results_bsd.py).
Related (context only): tests/, .github/workflows/, requirements.txt.

## Flags

- Security Focus: no
- Performance Critical: no
- Strict Mode: no
- Framework: none (plain Python)

## Review Phases

1. Code Quality & Architecture
2. Security & Performance
3. Testing & Documentation
4. Best Practices & Standards
5. Consolidated Report
