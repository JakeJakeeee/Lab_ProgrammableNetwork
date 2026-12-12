#!/usr/bin/env python3
"""Generate docs/week9/index.html from page9.yaml and Week 9 lab reports.
Run from netlab: python3 make_page9.py [page9.yaml]
Dependencies: pip install pyyaml markdown
"""
import datetime
import html
from pathlib import Path
import shutil
import sys

import markdown
import yaml

OUT = Path('docs/week9')


def esc(value):
    return html.escape(str(value))


def table(headers, rows):
    return ('<div class="table-wrap"><table><thead><tr>' + ''.join(f'<th scope="col">{esc(h)}</th>' for h in headers)
            + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{esc(c)}</td>' for c in row) + '</tr>' for row in rows)
            + '</tbody></table></div>')


def report(path):
    path = Path(path)
    if not path.is_file():
        print(f'WARNING: {path} not found')
        return f'<p class="notice">Report not found: {esc(path)}</p>'
    text = path.read_text(encoding='utf-8')
    # Markdown reports are local, authored by the student.
    return markdown.markdown(text, extensions=['tables', 'fenced_code'])


def evidence(directory):
    items = []
    for name in ('safe-1.txt', 'safe-2.txt', 'safe-3.txt'):
        source = Path(directory) / name
        if source.is_file():
            target = OUT / 'evidence' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            items.append(f'<details><summary>{esc(name)} · view output</summary><p><a href="evidence/{name}">Raw log</a></p><pre>{esc(source.read_text(encoding="utf-8"))}</pre></details>')
        else:
            print(f'WARNING: {source} not found')
            items.append(f'<p>{esc(name)} — not found locally</p>')
    return '\n'.join(items)


PAGE = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Network {last4}: NETCONF, RESTCONF &amp; gNMI</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 56rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.55; color: #1f2937; }}
h1 {{ font-size: 1.7rem; margin-bottom: .2rem; }} h2 {{ margin-top: 2rem; border-bottom: 1px solid #e5e7eb; }}
a {{ color: #2563eb; }} .meta {{ color: #6b7280; font-size: .85rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: .92rem; margin-bottom: 1rem; }} th,td {{ border-bottom: 1px solid #e5e7eb; padding: .45rem .5rem; text-align: left; vertical-align: top; }}
.table-wrap, section {{ overflow-x: auto; }} pre {{ background: #111827; color: #f3f4f6; padding: .8rem; border-radius: .4rem; overflow-x: auto; font-size: .82rem; }}
pre.mermaid {{ background: none; color: inherit; }} code {{ font-size: .88em; overflow-wrap: anywhere; }}
.notice {{ color: #92400e; }} details {{ border: 1px solid #e5e7eb; padding: .6rem; margin: .6rem 0; border-radius: .4rem; }} summary {{ cursor: pointer; }}
.report h1 {{ font-size: 1.35rem; }} .report h2 {{ font-size: 1.15rem; }}
</style></head><body>
<p class="meta"><a href="../portfolio/index.html">All Labs</a> · <a href="../index.html">Week 2</a> · <a href="../week3/index.html">Week 3</a> · <a href="../week4/index.html">Week 4</a> · <a href="../week5/index.html">Week 5</a> · <a href="../week6/index.html">Week 6</a> · <a href="../week7/index.html">Week 7</a> · <a href="../week8/index.html">Week 8</a> · Week 9</p>
<h1>Week 9 — NETCONF, RESTCONF &amp; gNMI</h1>
<p class="meta">Student ID ending {last4} · Generated on {today} by make_page9.py</p>
<p>Configure VLAN 30 (cameras) and eth3 through three protocols using the same YANG model, then explore locking, atomicity, streaming telemetry and multi-switch transactions.</p>
<p>Source: <a href="{repo}">Week 9 GitHub repository</a></p>
<p><a href="#topology">Topology</a> · <a href="#results">Results</a> · <a href="#comparison">Comparison</a> · <a href="#notes">Lab notes</a> · <a href="#evidence">Evidence</a></p>
<h2 id="topology">Lab topology</h2>
<p>Two simulated switches in one Docker container (nlab), using the example-vlans YANG model. Each switch exposes all three management protocols.</p>
{switches}
<pre class="mermaid">flowchart LR
  C["Python clients"] -->|"SSH 830 / HTTPS 443 / gRPC 9339"| A["sw1 · 127.0.0.11"]
  C -->|"SSH 830 / HTTPS 443 / gRPC 9339"| B["sw2 · 127.0.0.12"]
  A ---|"Uplink (logical)"| B
  A --- D["eth3 · camera VLAN 30"]</pre>
<p class="meta">Logical target topology; the lab simulates management operations rather than physical forwarding.</p>
<h2>Protocol interfaces</h2>{protocols}
<h2 id="results">Experiment summary</h2>{results}
<h2>Multi-switch safe workflow</h2>
<pre class="mermaid">flowchart TD
  P["1. Prepare: lock, edit, validate"] --> D{{"2. Decide: all prepared?"}}
  D -->|No| X["Discard and unlock"]
  D -->|Yes| C["3. Confirmed commit: 30 seconds"]
  C --> F["4. Confirm both switches"]
  C -->|No confirmation| R["Automatic rollback"]</pre>
{runs}
<p>Confirmed commits reduce the risk of partial configuration, but a crash between individual confirmations can still leave the network inconsistent.</p>
<h2 id="comparison">Protocol comparison</h2><section class="report">{comparison}</section>
<h2 id="notes">Lab notes and wrap-up</h2><section class="report">{notes}</section>
<h2 id="evidence">Evidence logs</h2>{evidence}
<script type="module">import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs"; mermaid.initialize({{startOnLoad:true}});</script>
</body></html>'''


def main():
    config = Path(sys.argv[1] if len(sys.argv) > 1 else 'page9.yaml')
    page = yaml.safe_load(config.read_text(encoding='utf-8')) or {}
    OUT.mkdir(parents=True, exist_ok=True)
    output = PAGE.format(
        last4=esc(page['student_id_last4']), today=datetime.date.today().isoformat(), repo=esc(page['repository']),
        switches=table(['Switch','Address','Initial VLANs'], [('sw1 (access)','127.0.0.11','1 default, 10 users'),('sw2 (core)','127.0.0.12','1 default, 10 users, 30 legacy-printers')]),
        protocols=table(['Protocol','Transport','Encoding','Client'], [('NETCONF','SSH / 830','XML','ncclient'),('RESTCONF','HTTPS / 443','JSON','requests'),('gNMI','gRPC / 9339','Protobuf / JSON_IETF values','pygnmi')]),
        results=table(['Experiment','Observed outcome'], [('NETCONF confirmed commit','VLAN 30 temporarily present (200), then absent (404)'),('gNMI invalid Set','INVALID_ARGUMENT for VLAN 5000; nothing applied'),('gNMI port subscription','up → down → up via RESTCONF PATCH'),('gNMI VLAN subscription','NETCONF commit created VLAN 30 cameras; member-count = 1')]),
        runs=table(['Run','Result','sw1 VLAN 30','sw2 VLAN 30'], [('Unsafe','Partial application','cameras','legacy-printers'),('safe-1','Preparation failed; discarded','Absent','legacy-printers'),('safe-2','Both rolled back after 30 seconds','Absent','Absent'),('safe-3','Both confirmed','cameras','cameras')]),
        comparison=report(page['comparison']), notes=report(page['notes']), evidence=evidence(page['evidence_dir']))
    (OUT / 'index.html').write_text(output, encoding='utf-8')
    print('Wrote docs/week9/index.html')


if __name__ == '__main__':
    main()