"""CLI.  Run from research/extraction/:

  python -m lab extract ../../samples/receipts/*.jpg --out results/run1       # one receipt per file
  python -m lab extract a.jpg b.jpg --group                                    # several photos = ONE receipt
  python -m lab extract FILES --method vision|text|hybrid|auto --second-opinion
  python -m lab extract FILES --knowledge none|profile|examples|both                 # store knowledge as data
  python -m lab show results/run1/<name>.json
  python -m lab debug results/run1                                             # HTML debug view per receipt
  python -m lab simulate ../../samples/receipts/*.png --out ../../samples/simulated
  python -m lab golden results/run1 --out ../../samples/golden                 # write skeletons to verify by hand
  python -m lab score results/run1 --golden ../../samples/golden
"""
import argparse
import json
import sys
from pathlib import Path

from . import cache, config, debug, knowledge, score, simulate
from .extract import Context, extract


def _usage_str(u):
    if not u:
        return ''
    c = ' (cached)' if u.get('cached') else ''
    return f"{u['input_tokens']}/{u['output_tokens']}{c}"


def cmd_extract(a):
    settings = config.load(a.env)
    cache.ENABLED = not a.no_cache
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = [a.files] if a.group else [[f] for f in a.files]
    print(f"{'file':48s} {'seg':3s} {'method':6s} {'chain':8s} {'total':>8s}  checks{'':30s} decision  tokens in/out  s")
    summary = []
    golden, profiles = knowledge.load_golden(a.golden), knowledge.load_profiles()
    for files in groups:
        ctx = Context(settings, a.knowledge, current_key=Path(files[0]).stem, golden=golden, profiles=profiles, k=a.k)
        try:
            records = extract(ctx, files, method=a.method, second_opinion=a.second_opinion)
        except Exception as e:  # keep going; report per file
            print(f'{Path(files[0]).name[:48]:48s} ERROR {e}')
            continue
        for rec in records:
            p = rec['primary']
            name = score.key_for(rec)
            (out_dir / f'{name}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
            checks = ' '.join(f"{c['check'][:6]}{'✓' if c['status'] == 'pass' else '✗' if c['status'] == 'fail' else '-'}"
                              for c in p['validation']['checks'])
            print(f"{name[:48]:48s} {rec['segment']:<3d} {p['method']:6s} {(score.chain_of(p) or '-'):8s} "
                  f"{p['receipt'].get('total')!s:>8s}  {checks:36s} {rec['decision']:8s}  "
                  f"{_usage_str(p['usage']):13s} {p['seconds']}")
            summary.append(rec)
    acc = sum(r['decision'] == 'accept' for r in summary)
    print(f'\n{acc}/{len(summary)} accepted automatically; results in {out_dir}/')


def cmd_show(a):
    rec = json.loads(Path(a.file).read_text(encoding='utf-8'))
    for label in ('primary', 'second_opinion'):
        p = rec.get(label)
        if not p:
            continue
        r = p['receipt']

        print(f"== {label}: {p['method']} chain={score.chain_of(p)} trace={p.get('trace')} {r.get('store_chain')} {r.get('date')} {r.get('time')} "
              f"total={r.get('total')} tse={r['tse'].get('transaction_number')} card={r.get('card_last4')}")
        for l in r['lines']:
            q = f"{l['quantity']}x{l['unit_price']}" if l.get('quantity') not in (None, 1) else ''
            disc = ''.join(f"  [{d['kind']}{'*' if d.get('already_included') else ''} {d['raw_text']} {d['amount']}]"
                           for d in l['discounts'])
            print(f"   {l['type'][:8]:8s} {l['raw_text'][:34]:34s} {q:12s} {l['line_total']!s:>7s} "
                  f"{l['vat_code'] or '':2s} {','.join(l['source_rows'])[:14]:14s}{disc}")
        for adj in r['receipt_adjustments']:
            print(f"   ADJUST   {adj['raw_text'][:34]:34s} {adj['amount']:>20} {adj['kind']} reduces_vat={adj['reduces_vat_base']}")
        for c in p['validation']['checks']:
            print(f"   check {c['check']:15s} {c['status']:5s} {c['detail'][:110]}")
        if r.get('notes'):
            print('   notes:', r['notes'])


def cmd_debug(a):
    out = Path(a.out or Path(a.results) / 'debug')
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for p in sorted(Path(a.results).glob('*.json')):
        rec = json.loads(p.read_text(encoding='utf-8'))
        name = p.stem + '.html'
        (out / name).write_text(debug.render(rec), encoding='utf-8')
        entries.append((name, rec))
    (out / 'index.html').write_text(debug.index(entries), encoding='utf-8')
    print(f'{len(entries)} pages: {(out / "index.html").resolve()}')


def cmd_simulate(a):
    for src in a.files:
        dst = Path(a.out) / (Path(src).stem[:10] + '_sim.jpg')
        print(simulate.degrade(src, dst, seed=a.seed))


def cmd_golden(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for p in sorted(Path(a.results).glob('*.json')):
        rec = json.loads(p.read_text(encoding='utf-8'))
        target = out / f'{score.key_for(rec)}.json'
        if target.exists() and not a.force:
            print('exists, skipped:', target.name)
            continue
        target.write_text(json.dumps(score.to_golden(rec), ensure_ascii=False, indent=1), encoding='utf-8')
        print('written (verify by hand, then set "verified": true):', target.name)


def cmd_score(a):
    golden = score.load_golden(a.golden)
    rows = []
    for p in sorted(Path(a.results).glob('*.json')):
        rec = json.loads(p.read_text(encoding='utf-8'))
        g = golden.get(score.key_for(rec))
        if not g:
            continue
        s = score.compare(rec, g)
        rows.append(s)
        print(f"{score.key_for(rec)[:50]:50s} {'PERFECT' if s['perfect'] else '-------'} total {'✓' if s['total_ok'] else '✗'} "
              f"lines {s['lines_matched']}/{s['lines_expected']} (got {s['lines_got']}) names {s['names_exact']} "
              f"adj {'✓' if s['adjustments_ok'] else '✗'} tse {'✓' if s['tse_ok'] else '✗'}"
              f"{'' if s['verified_golden'] else '  (golden unverified)'}")
    if rows:
        print(f"\nperfect {sum(r['perfect'] for r in rows)}/{len(rows)}, lines "
              f"{sum(r['lines_matched'] for r in rows)}/{sum(r['lines_expected'] for r in rows)}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m lab', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--env', help='path to .env (default: search upwards)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('extract')
    e.add_argument('files', nargs='+')
    e.add_argument('--method', default='auto', choices=['auto', 'text', 'hybrid', 'vision'])
    e.add_argument('--group', action='store_true', help='all files are photos/pages of ONE receipt')
    e.add_argument('--second-opinion', action='store_true', help='on failed checks, let the LLM read the image directly')
    e.add_argument('--out', default='results/latest')
    e.add_argument('--no-cache', action='store_true')
    e.add_argument('--knowledge', default='both', choices=knowledge.MODES,
                   help='store knowledge: none | profile (profiles/*.yaml) | examples (verified golden files) | both')
    e.add_argument('--golden', default=str(knowledge.GOLDEN_DIR), help='where learned examples come from')
    e.add_argument('-k', type=int, default=1, help='number of examples')
    e.set_defaults(fn=cmd_extract)
    s = sub.add_parser('show')
    s.add_argument('file')
    s.set_defaults(fn=cmd_show)
    d = sub.add_parser('debug')
    d.add_argument('results')
    d.add_argument('--out')
    d.set_defaults(fn=cmd_debug)
    m = sub.add_parser('simulate')
    m.add_argument('files', nargs='+')
    m.add_argument('--out', required=True)
    m.add_argument('--seed', type=int, default=7)
    m.set_defaults(fn=cmd_simulate)
    g = sub.add_parser('golden')
    g.add_argument('results')
    g.add_argument('--out', required=True)
    g.add_argument('--force', action='store_true')
    g.set_defaults(fn=cmd_golden)
    c = sub.add_parser('score')
    c.add_argument('results')
    c.add_argument('--golden', required=True)
    c.set_defaults(fn=cmd_score)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
