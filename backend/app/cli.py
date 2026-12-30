"""Maintenance commands:
  python -m app.cli rematch             re-run product matching + quantities for all receipts
  python -m app.cli recategorize        let the LLM re-file unconfirmed products after taxonomy changes
  python -m app.cli demo [--weeks N]    add made-up receipts (source 'demo') for trying out the dashboard
  python -m app.cli demo --clear        remove them again
  python -m app.cli evaluate [--runs N] [--extraction|--matching] [--tag-baseline] [--baseline RUN_ID] [--live]
                                        score the model against the confirmed receipts (on a copy of the database, see docs/evaluation.md)"""
import sys

from sqlalchemy import select

from . import demo, matching, services
from .config import get_settings
from .db import session_scope
from .models import Receipt


def rematch() -> int:
    with session_scope() as db:
        ids = db.scalars(select(Receipt.id)).all()
        for rid in ids:
            services.enqueue(db, 'match', receipt_id=rid)
    return len(ids)


def main(args: list[str]) -> str:
    if args == ['rematch']:
        return f'queued matching for {rematch()} receipts (the worker processes them)'
    if args[:1] == ['evaluate']:
        from .evaluation.commands import evaluate
        rest = args[1:]
        runs = int(rest[rest.index('--runs') + 1]) if '--runs' in rest else 1
        baseline = rest[rest.index('--baseline') + 1] if '--baseline' in rest else None
        code = evaluate(runs, '--matching' not in rest, '--extraction' not in rest, '--tag-baseline' in rest, baseline, '--live' in rest)
        return f'evaluation finished with code {code}'
    if args == ['recategorize']:
        with session_scope() as db:
            changes = matching.recategorize(db, get_settings())
        return '\n'.join(f'{name}: {old} -> {new}' for name, old, new in changes) + f'\n{len(changes)} products moved'
    if args == ['demo', '--clear']:
        with session_scope() as db:
            return f'removed {demo.clear(db)} demo receipts'
    if args[:1] == ['demo'] and (len(args) == 1 or (len(args) == 3 and args[1] == '--weeks' and args[2].isdigit())):
        with session_scope() as db:
            return f'added {demo.generate(db, weeks=int(args[2]) if len(args) == 3 else 26)} demo receipts'
    sys.exit(__doc__)


if __name__ == '__main__':
    print(main(sys.argv[1:]))
