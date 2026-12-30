"""The command behind `evaluate` (see cli.py)."""
from ..config import get_settings
from ..db import SessionLocal, engine
from . import run, tracking

LIVE_HOST = 'central-postgres'


def brief(report: dict) -> str:
    """One line per number: task, part, name, value (and the interval or the spread over runs)."""
    lines = []
    for task, part in report['tasks'].items():
        for split, body in part['splits'].items():
            for name, v in body['first_run'].items():
                if isinstance(v, dict):
                    lines.append(f"{task:10} {split:5} {name:22} {v['value']:.3f}  ({v['low']:.2f} to {v['high']:.2f}, n={v['n']})")
                elif name != 'calibration':
                    sd = body['runs'].get(name, {}).get('sd')
                    lines.append(f"{task:10} {split:5} {name:22} {v:.3f}" + (f"  (sd over runs {sd:.3f})" if sd else ''))
            lines.append(f"{task:10} {split:5} {'flip_rate':22} {body['flip_rate']:.3f}")
    return '\n'.join(lines)


def evaluate(runs: int = 1, extraction_on: bool = True, matching_on: bool = True, tag_baseline: bool = False,
             baseline: str | None = None, allow_live: bool = False) -> int:
    """Reads the confirmed receipts and asks the model again. Needs a copy of the database: the replays hide products inside a rolled-back savepoint."""
    settings = get_settings()
    if LIVE_HOST in str(engine().url) and not allow_live:
        print('refusing to run against the live database: restore a copy of it (docs/evaluation.md) or pass --live')
        return 2
    db = SessionLocal()
    try:
        report = run.evaluate(db, settings, runs, extraction_on, matching_on)
    finally:
        db.rollback()
        db.close()
    params = {'git_sha': report['git_sha'], 'prompt_hash': report['prompt_hash'], 'model': settings.llm_model,
              'reasoning_effort': settings.llm_reasoning_effort or 'default', 'examples_per_receipt': settings.examples_per_receipt,
              'runs': runs, 'receipts': report['receipts']}
    print(brief(report))
    print('run', tracking.log_report(settings, report, params, tag_baseline, baseline))
    return 0
