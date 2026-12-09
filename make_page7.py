#!/usr/bin/env python3
"""Week 7 assignment: generate your declarative API client page from week7/intent.yaml and page7.yaml.

Run it from your netlab folder:
    python3 make_page7.py
    # or: python3 make_page7.py week7/intent.yaml

Writes docs/week7/index.html with the architecture Mermaid diagram, desired state
tables (VLANs and ACLs read from week7/intent.yaml), retry safety summary,
evidence logs from week7/evidence/, and your E4 answers from page7.yaml.
"""
import datetime
import html
import json
import os
import sys

import yaml

EVIDENCE = [
    ("dry-run", "week7/evidence/dry-run.txt", "Dry run (--dry-run) and zero-write audit"),
    ("apply", "week7/evidence/apply.txt", "Applying intent under chaos (lose_responses=0.3, errors_503=0.2)"),
    ("second-run", "week7/evidence/second-run.txt", "Idempotent second run under chaos (empty plan, no new writes)"),
    ("expiry", "week7/evidence/expiry.txt", "Token expiry (--token-ttl 3) and rate-limit (--rate 2) recovery"),
]

RETRY_MATRIX = [
    ("GET", "/api/v1/vlans, /api/v1/acl/entries", "Yes", "Read-only; repeating changes nothing"),
    ("PUT", "/api/v1/vlans/{id}", "Yes", "Idempotent by VLAN ID; repeating produces the same state"),
    ("DELETE", "/api/v1/vlans/{id}, /api/v1/acl/entries/{id}", "Yes", "404 on retry is treated as already deleted"),
    ("POST (login)", "/api/v1/auth/login", "Yes", "Re-authenticates on 401 and keeps bearer token in memory"),
    ("POST (ACL)", "/api/v1/acl/entries", "Only with Idempotency-Key", "Random key generated once per planned entry and reused across retries; aborted if missing"),
]


def esc(text):
    return html.escape(str(text))


def get_vlans(intent):
    raw = intent.get("vlans") or []
    if isinstance(raw, dict):
        return [{"id": k, "name": v} for k, v in sorted(raw.items(), key=lambda x: int(x[0]))]
    return sorted(raw, key=lambda v: int(v.get("id", 0)))


def get_acls(intent):
    for key in ("acl", "acls", "acl_entries", "entries"):
        if key in intent and intent[key]:
            return intent[key]
    return []


def vlans_section(intent):
    vlans = get_vlans(intent)
    rows = "".join(
        f"<tr><td><code>{esc(v.get('id', ''))}</code></td>"
        f"<td>{esc(v.get('name', ''))}</td></tr>"
        for v in vlans
    )
    return (
        "<table><thead><tr><th>VLAN ID</th><th>Name</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def acls_section(intent):
    acls = get_acls(intent)
    rows = []
    for a in acls:
        src = a.get("src", a.get("source", ""))
        dst = a.get("dst", a.get("destination", ""))
        proto = a.get("protocol", a.get("proto", "any"))
        port = a.get("port", a.get("dst_port", "—"))
        if port is None or port == "":
            port = "—"
        rows.append(
            f"<tr><td><code>{esc(a.get('action', ''))}</code></td>"
            f"<td><code>{esc(src)}</code></td>"
            f"<td><code>{esc(dst)}</code></td>"
            f"<td><code>{esc(proto)}</code></td>"
            f"<td><code>{esc(port)}</code></td>"
            f"<td>{esc(a.get('description', ''))}</td></tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>Action</th><th>Source</th><th>Destination</th><th>Protocol</th><th>Port</th><th>Description</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def retry_section():
    rows = "".join(
        f"<tr><td><code>{esc(method)}</code></td>"
        f"<td><code>{esc(endpoint)}</code></td>"
        f"<td>{esc(safe)}</td>"
        f"<td>{esc(reason)}</td></tr>"
        for method, endpoint, safe, reason in RETRY_MATRIX
    )
    return (
        "<table><thead><tr>"
        "<th>Method</th><th>Endpoint</th><th>Retried?</th><th>Why</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def mermaid_diagram(n_vlans, n_acls):
    return "\n".join([
        "graph LR",
        f'  intent["intent.yaml<br>{n_vlans} VLANs · {n_acls} ACLs"] --> sync["sync.py<br>client container"]',
        '  env["Env vars<br>LAB_USERNAME / LAB_PASSWORD"] -.-> sync',
        '  sync -->|1. GET state + plan| api(("labapi.py<br>http://api:8000"))',
        '  sync -->|2. PUT / DELETE / POST + Idempotency-Key| api',
        '  api -->|401 re-login · 429 Retry-After · 503/drop backoff| sync',
        '  sync -->|3. GET verify empty plan| api',
    ])


def evidence_section(ev_id, path, title):
    if os.path.exists(path):
        content = open(path, encoding="utf-8").read().strip()
        if content:
            body = f'<pre id="evidence-{esc(ev_id)}">{esc(content)}</pre>'
        else:
            print(f"WARNING: {path} is empty")
            body = f'<pre id="evidence-{esc(ev_id)}" class="missing">Empty: {esc(path)}</pre>'
    else:
        print(f"WARNING: {path} is missing")
        body = f'<pre id="evidence-{esc(ev_id)}" class="missing">Missing: {esc(path)}</pre>'
    return f'<h3>{esc(title)}</h3>\n<p class="file">{esc(path)}</p>\n{body}'


def answers_section(page):
    parts = []
    for key, qa in (page.get("answers") or {}).items():
        answer = str(qa.get("answer") or "").strip()
        if not answer:
            print(f"WARNING: page7.yaml has no answer for '{key}'")
            answer = "(Not answered yet.)"
        paragraphs = "".join(
            f"<p>{esc(p.strip())}</p>" for p in answer.split("\n\n") if p.strip()
        )
        parts.append(
            f'<section id="answer-{esc(key)}"><h3>{esc(qa.get("question", key))}</h3>{paragraphs}</section>'
        )
    return "\n".join(parts)


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Network {last4}: Declarative API Client</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 52rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.55; color: #1f2937; }}
  h1 {{ font-size: 1.6rem; margin-bottom: .2rem; }} h2 {{ margin-top: 2.2rem; border-bottom: 1px solid #e5e7eb; }}
  table {{ border-collapse: collapse; width: 100%; font-size: .92rem; margin-bottom: 1rem; }} th, td {{ border-bottom: 1px solid #e5e7eb; padding: .35rem .5rem; text-align: left; }}
  pre {{ background: #111827; color: #f3f4f6; padding: .8rem; border-radius: .4rem; overflow-x: auto; font-size: .82rem; }}
  pre.mermaid {{ background: none; color: inherit; }} pre.missing {{ background: #fef2f2; color: #991b1b; }}
  .meta, .file {{ color: #6b7280; font-size: .85rem; }} code {{ font-size: .88em; }}
</style>
</head>
<body>
<p class="meta"><a href="../portfolio/index.html">All Labs</a> · <a href="../index.html">Week 2</a> · <a href="../week3/index.html">Week 3</a> · <a href="../week4/index.html">Week 4</a> · <a href="../week5/index.html">Week 5</a> · <a href="../week6/index.html">Week 6</a> · <a href="../week7/index.html">Week 7</a> · <a href="../week8/index.html">Week 8</a></p>
<h1>Declarative API Client (<code>sync.py</code>)</h1>
<p class="meta">Student ID ending {last4} · generated from <code>{source}</code> by <code>make_page7.py</code> on {today}</p>
<p id="summary">{n_vlans} VLANs and {n_acls} ACL entries defined in <code>{source}</code> on <code>{v4_block}</code>.
<code>sync.py</code> reads current state, builds a plan (with <code>--dry-run</code>), applies safe idempotent writes under chaos and token expiry, and verifies final convergence.</p>
<p>Repository: <a id="repository" href="{repo}">{repo}</a></p>

<h2>Architecture &amp; sync loop</h2>
<pre class="mermaid" id="diagram">{diagram}</pre>

<h2>Desired state (<code>{source}</code>)</h2>
<h3>VLANs</h3>
<section id="vlans">{vlans_table}</section>
<h3>ACL entries</h3>
<section id="acls">{acls_table}</section>

<h2>Retry &amp; idempotency rules</h2>
<section id="retry-rules">{retry_table}</section>

<h2>Evidence from the running API</h2>
<section id="evidence">{evidence}</section>

<h2>What I learned</h2>
<section id="answers">{answers}</section>

<script type="application/json" id="network-data">{data}</script>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
  mermaid.initialize({{ startOnLoad: true }});
</script>
</body>
</html>
"""


def main():
    source = sys.argv[1] if len(sys.argv) == 2 else "week7/intent.yaml"
    with open(source, encoding="utf-8") as f:
        intent = yaml.safe_load(f) or {}

    page_path = "page7.yaml" if os.path.exists("page7.yaml") else "week7/page7.yaml"
    with open(page_path, encoding="utf-8") as f:
        page = yaml.safe_load(f) or {}

    last4 = str(intent.get("student_id_last4", "9808"))
    nn = int(last4[2:])
    n_vlans = len(get_vlans(intent))
    n_acls = len(get_acls(intent))
    repo_url = str(page.get("repository") or "").strip()

    os.makedirs("docs/week7", exist_ok=True)
    with open("docs/week7/index.html", "w", encoding="utf-8") as f:
        f.write(
            PAGE.format(
                last4=esc(last4),
                source=esc(source),
                today=datetime.date.today().isoformat(),
                n_vlans=n_vlans,
                n_acls=n_acls,
                v4_block=f"10.{nn}.0.0/16",
                repo=esc(repo_url),
                diagram=esc(mermaid_diagram(n_vlans, n_acls)),
                vlans_table=vlans_section(intent),
                acls_table=acls_section(intent),
                retry_table=retry_section(),
                evidence="\n".join(evidence_section(*e) for e in EVIDENCE),
                answers=answers_section(page),
                data=json.dumps(intent, indent=2).replace("</", "<\\/"),
            )
        )
    print("Wrote docs/week7/index.html")


if __name__ == "__main__":
    main()