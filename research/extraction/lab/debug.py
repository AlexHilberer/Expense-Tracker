"""Static HTML debug view per extraction record (prototype of the frontend view, SYSTEM_SKETCH.md 12g).

Self-contained page: photo with row overlays (click a row or an item -> linked highlighting), row list, extracted
items/discounts/adjustments with source rows, checks, pipeline trace (store detection, profile, examples used,
tokens), the full prompt, the second opinion side by side, raw JSON.
"""
import base64
import html
import io
import json
from pathlib import Path

from .images import open_image

DISPLAY_W = 700
SEG_COLORS = ['#2563eb', '#d97706', '#059669', '#9333ea']


def _img_data(path, page_w, page_h):
    im = open_image(path).convert('L')
    scale = DISPLAY_W / im.width
    im = im.resize((DISPLAY_W, max(1, round(im.height * scale))))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=80)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode(), im.size, DISPLAY_W / page_w


def _svg(rows, page_idx, size, scale):
    out = []
    for r in rows or []:
        if r.get('page') != page_idx:
            continue
        for poly in r.get('polygons') or []:
            pts = ' '.join(f'{x * scale:.1f},{y * scale:.1f}' for x, y in zip(poly[0::2], poly[1::2]))
            color = SEG_COLORS[r.get('segment', 0) % len(SEG_COLORS)]
            out.append(f'<polygon class="ov" data-row="{r["id"]}" points="{pts}" style="stroke:{color}"/>')
    return f'<svg width="{size[0]}" height="{size[1]}">{"".join(out)}</svg>'


def _rows_attr(ids):
    return html.escape(' '.join(ids or []))


def _receipt_table(p):
    r = p['receipt']
    e = html.escape
    tr = []
    for l in r.get('lines') or []:
        q = f"{l.get('quantity')} {l.get('unit') or ''} × {l.get('unit_price')}" if l.get('quantity') not in (None, 1) else ''
        tr.append(f'<tr class="lnk" data-rows="{_rows_attr(l.get("source_rows"))}"><td>{e(l["type"])}</td>'
                  f'<td>{e(l["raw_text"])}</td><td>{e(q)}</td><td class="n">{l.get("line_total")}</td>'
                  f'<td>{e(l.get("vat_code") or "")}</td><td>{e(l.get("store_section") or "")}</td>'
                  f'<td class="ids">{e(",".join(l.get("source_rows") or []))}</td></tr>')
        for d in l.get('discounts') or []:
            flag = ' (already included)' if d.get('already_included') else ''
            tr.append(f'<tr class="lnk disc" data-rows="{_rows_attr(d.get("source_rows"))}"><td>↳ {e(d["kind"])}</td>'
                      f'<td>{e(d["raw_text"])}{flag}</td><td>{d.get("percent") or ""}</td><td class="n">{d["amount"]}</td>'
                      f'<td></td><td></td><td class="ids">{e(",".join(d.get("source_rows") or []))}</td></tr>')
    for a in r.get('receipt_adjustments') or []:
        tr.append(f'<tr class="lnk adj" data-rows="{_rows_attr(a.get("source_rows"))}"><td>adjustment: {e(a["kind"])}</td>'
                  f'<td>{e(a["raw_text"])} → {e(a.get("candidate_article") or "?")}</td>'
                  f'<td>VAT base reduced: {a.get("reduces_vat_base")}</td><td class="n">{a["amount"]}</td>'
                  f'<td>{e(a.get("vat_code") or "")}</td><td></td><td class="ids">{e(",".join(a.get("source_rows") or []))}</td></tr>')
    head = (f"<p><b>{e(str(r.get('store_chain')))}</b> {e(str(r.get('store_address') or ''))}<br>"
            f"{r.get('date')} {r.get('time')} · total <b>{r.get('total')} {r.get('currency')}</b> · "
            f"paid {e(json.dumps(r.get('payment_methods'), ensure_ascii=False))} · card …{r.get('card_last4')}<br>"
            f"VAT {e(json.dumps(r.get('vat'), ensure_ascii=False))}<br>TSE {e(json.dumps(r.get('tse'), ensure_ascii=False))}"
            f"{'<br>notes: ' + e(r['notes']) if r.get('notes') else ''}</p>")
    return head + ('<table><tr><th>type</th><th>raw text</th><th>qty</th><th>amount</th><th>VAT</th>'
                   '<th>section</th><th>rows</th></tr>' + ''.join(tr) + '</table>')


def _checks(p):
    icon = {'pass': '✅', 'fail': '❌', 'skip': '➖'}
    return '<ul class="checks">' + ''.join(
        f"<li>{icon.get(c['status'], '?')} <b>{html.escape(c['check'])}</b> {html.escape(c['detail'])}</li>"
        for c in p['validation']['checks']) + '</ul>'


def _trace(p):
    t, u = p.get('trace') or {}, p.get('usage') or {}
    ex = ', '.join(t.get('examples') or []) or 'none'
    return (f"<p>path <b>{p['method']}</b> · knowledge mode <b>{t.get('mode')}</b> · store <b>{t.get('chain') or 'unknown'}</b>"
            f" (detected by {t.get('detected_by') or '-'}) · profile v{t.get('profile_version') or '-'} · examples: {html.escape(ex)}<br>"
            f"model {html.escape(str(u.get('model', '')))} · tokens in {u.get('input_tokens')} (cached {u.get('cached_tokens')}) "
            f"/ out {u.get('output_tokens')} (reasoning {u.get('reasoning_tokens')}){' · cache hit' if u.get('cached') else ''}"
            f" · {p.get('seconds')} s{' (OCR ' + str(p['ocr_seconds']) + ' s)' if p.get('ocr_seconds') else ''}</p>"
            f"<details><summary>prompt ({len(p.get('instructions') or '')} chars)</summary><pre>{html.escape(p.get('instructions') or '')}</pre></details>")


def render(record) -> str:
    p = record['primary']
    rows = p.get('rows') or []
    images = []
    for i, path in enumerate(record.get('paths') or []):
        pages = [pg for pg in p.get('pages') or [] if pg['file'] == Path(path).name]
        if not pages or not Path(path).exists():
            continue
        src, size, scale = _img_data(path, pages[0]['width'], pages[0]['height'])
        images.append(f'<div class="photo"><img src="{src}" width="{size[0]}">{_svg(rows, i, size, scale)}</div>')
    row_list = ''.join(f'<div class="row lnk" data-rows="{r["id"]}" style="border-left:4px solid '
                       f'{SEG_COLORS[r.get("segment", 0) % len(SEG_COLORS)]}"><span class="ids">{r["id"]}</span> '
                       f'{html.escape(r["text"])}</div>' for r in rows)
    second = ''
    if record.get('second_opinion'):
        s = record['second_opinion']
        second = (f'<h2>Second opinion ({s["method"]})</h2><div class="cols"><div><h3>primary</h3>{_receipt_table(p)}</div>'
                  f'<div><h3>second opinion</h3>{_receipt_table(s)}{_checks(s)}</div></div>')
    title = html.escape(' + '.join(record['files']) + (f" · receipt {record['segment'] + 1}/{record['segments']}"
                                                       if record.get('segments', 1) > 1 else ''))
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>
body{{font:13px system-ui,sans-serif;margin:0;color:#111}} header{{padding:8px 16px;background:#f3f4f6;position:sticky;top:0;z-index:2}}
.decision-accept{{color:#059669}} .decision-review{{color:#dc2626}}
main{{display:grid;grid-template-columns:{DISPLAY_W + 20}px 380px 1fr;gap:12px;padding:12px}}
.photo{{position:relative}} .photo svg{{position:absolute;left:0;top:0}}
.ov{{fill:transparent;stroke-width:1;cursor:pointer}} .ov.hl{{fill:rgba(250,204,21,.45);stroke:#ca8a04;stroke-width:2}}
.rows{{font:12px ui-monospace,monospace;max-height:90vh;overflow:auto}} .row{{padding:1px 4px;white-space:pre;cursor:pointer}}
.hl{{background:#fef08a}} .ids{{color:#6b7280;font:11px ui-monospace,monospace}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #e5e7eb;padding:2px 4px;text-align:left;vertical-align:top}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}} tr.lnk{{cursor:pointer}} tr.disc td{{color:#b45309}} tr.adj td{{color:#7c3aed}}
.checks{{list-style:none;padding:0}} pre{{white-space:pre-wrap;font-size:11px;background:#f9fafb;padding:8px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
</style></head><body>
<header><b>{title}</b> · decision <b class="decision-{record['decision']}">{record['decision']}</b></header>
<main><div>{''.join(images) or '<p>(no image: text path)</p>'}</div>
<div class="rows">{row_list}</div>
<div><h2>Result</h2>{_receipt_table(p)}<h2>Checks</h2>{_checks(p)}<h2>Pipeline</h2>{_trace(p)}
{second}<details><summary>raw JSON</summary><pre>{html.escape(json.dumps(p['receipt'], ensure_ascii=False, indent=1))}</pre></details></div></main>
<script>
function hl(ids){{document.querySelectorAll('.hl').forEach(e=>e.classList.remove('hl'));
 ids.forEach(id=>document.querySelectorAll('[data-row="'+id+'"],.row[data-rows="'+id+'"]').forEach(e=>e.classList.add('hl')));
 const first=document.querySelector('.ov.hl'); if(first) first.scrollIntoView({{block:'center',behavior:'smooth'}});}}
document.querySelectorAll('.lnk').forEach(e=>e.addEventListener('click',()=>{{hl(e.dataset.rows.split(' ').filter(Boolean));
 document.querySelectorAll('tr.lnk').forEach(t=>t.classList.toggle('hl',t===e));}}));
document.querySelectorAll('.ov').forEach(e=>e.addEventListener('click',()=>{{const id=e.dataset.row; hl([id]);
 document.querySelectorAll('tr.lnk').forEach(t=>t.classList.toggle('hl',t.dataset.rows.split(' ').includes(id)));
 const r=document.querySelector('.row[data-rows="'+id+'"]'); if(r) r.scrollIntoView({{block:'center'}});}}));
</script></body></html>'''


def index(entries) -> str:
    """entries: [(html_name, record)]"""
    tr = ''.join(
        f"<tr><td><a href='{html.escape(n)}'>{html.escape(' + '.join(r['files']))}"
        f"{' #' + str(r['segment'] + 1) if r.get('segments', 1) > 1 else ''}</a></td>"
        f"<td>{html.escape(str((r['primary'].get('trace') or {}).get('chain') or r['primary'].get('chain')))}</td>"
        f"<td>{r['primary']['receipt'].get('total')}</td><td>{len(r['primary']['receipt'].get('lines') or [])}</td>"
        f"<td>{' '.join(c['check'] for c in r['primary']['validation']['checks'] if c['status'] == 'fail') or '-'}</td>"
        f"<td class='decision-{r['decision']}'>{r['decision']}</td></tr>" for n, r in entries)
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Extraction debug</title><style>'
            'body{font:13px system-ui;margin:16px} td,th{padding:3px 8px;border-bottom:1px solid #eee;text-align:left}'
            '.decision-accept{color:#059669}.decision-review{color:#dc2626}</style></head><body><h1>Extraction debug</h1>'
            '<table><tr><th>files</th><th>store</th><th>total</th><th>lines</th><th>failed checks</th><th>decision</th></tr>'
            + tr + '</table></body></html>')
