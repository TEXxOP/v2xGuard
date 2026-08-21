# V2X-Guard

V2X-Guard: A Guardrailed Agentic Framework for Safety-Aware Evaluation of V2X Misbehavior Detection.

> UPES Dehradun major project â€” week 1 deterministic safety baseline.

## Layout

| path | module | description |
| --- | --- | --- |
| `src/v2xguard/sim/` | Module 1 | Blind-intersection scenario behind a SimulatorBackend interface |
| `src/v2xguard/schemas.py` | â€” | Message-event schema and validation |
| `src/v2xguard/rng.py` | â€” | Reproducible RNG seeding |

## Running

```bash
pip install -r requirements.txt
PYTHONPATH=src python3 -m unittest discover -s tests -t .
```
