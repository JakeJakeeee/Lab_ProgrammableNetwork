#!/usr/bin/env python3
"""Week 8 assignment: generate your YANG schema & validation gate page.

Run it from your netlab folder:
    python3 make_page8.py
    # or: python3 make_page8.py week8/intent.yaml

Writes docs/week8/index.html with the validation-gate Mermaid diagram,
YANG schema rules, wic2005-intent.yang, desired state from week8/intent.yaml,
evidence logs from week8/evidence/, and your G5 answers from page8.yaml.
"""
import datetime
import html
import json
import os
import sys

import yaml

YANG_PATH = "week8/wic2005-intent.yang"

EVIDENCE = [
    ("tests", "week8/evidence/tests.txt", "G3 — Validation test suite (good.yaml + 8 bad-*.yaml cases)"),
    ("gate", "week8/evidence/gate.txt", "G3 — sync.py stopped at YANG gate (with and without API credentials)"),
    ("update", "week8/evidence/update.txt", "G4 — Backward-compatible rev 2 vs breaking mandatory change"),
]

SCHEMA_RULES = [
    ("VLAN IDs", "range \"2..4094\"; key \"id\"; min-elements 6;", "Unique IDs 2–4094; at least 6 VLANs"),
    ("VLAN names", "length \"1..32\"; pattern '[A-Za-z0-9_-]+';", "1–32 letters, digits, '-' or '_'"),
    ("ACL entries", "key \"description\"; min-elements 4;", "At least 4 ACL entries, each with a unique description"),
    ("Address block", "type inet:ipv4-prefix; pattern '10\\.8\\..*';", "Prefix notation required; restricted to 10.8.0.0/16"),
    ("Action & port counts", "must with XPath count()", "At least 1 permit, 1 deny, and 1 entry with a port"),
    ("Protocol & port", "enumeration (tcp/udp/icmp/any); when; inet:port-number", "Default protocol 'any'; port (1–65535) allowed only on tcp/udp"),
    ("Revision 2 extension", "leaf log { type boolean; default false; }", "Optional ACL logging flag (backward compatible with rev 1)"),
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


def rules_section():
    rows = "".join(
        f"<tr><td>{esc(rule)}</td>"
        f"<td><code>{esc(stmt)}</code></td>"
        f"<td>{esc(desc)}</td></tr>"
        for rule, stmt, desc in SCHEMA_RULES
    )
    return (
        "<table><thead><tr>"
        "<th>Rule</th><th>YANG Enforcement</th><th>Requirement</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def yang_section(path):
    if os.path.exists(path):
        content = open(path, encoding="utf-8").read().strip()
        if content:
            return (
                f'<p class="file">{esc(path)}</p>\n'
                f'<pre id="yang-module">{esc(content)}</pre>'
            )
    print(f"WARNING: {path} is missing or empty")
    return (
        f'<p class="file">{esc(path)}</p>\n'
        f'<pre id="yang-module" class="missing">Missing: {esc(path)}</pre>'
    )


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
        log_val = a.get("log", "false (default)")
        rows.append(
            f"<tr><td><code>{esc(a.get('action', ''))}</code></td>"
            f"<td><code>{esc(src)}</code></td>"
            f"<td><code>{esc(dst)}</code></td>"
            f"<td><code>{esc(proto)}</code></td>"
            f"<td><code>{esc(port)}</code></td>"
            f"<td><code>{esc(log_val)}</code></td>"
            f"<td>{esc(a.get('description', ''))}</td></tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>Action</th><th>Source</th><th>Destination</th><th>Protocol</th><th>Port</th><th>Log</th><th>Description</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def mermaid_diagram(n_vlans, n_acls):
    return "\n".join([
        "graph LR",
        f'  intent["intent.yaml<br>{n_vlans} VLANs · {n_acls} ACLs"] --> val["validate.py<br>to_json() + yanglint"]',
        '  yang["wic2005-intent.yang<br>rev 2 + ietf-inet-types"] -.-> val',
        '  val -->|INVALID| stop["Exit 1: Blocked at gate<br>(no plan, no login, no API call)"]',
        '  val -->|VALID| sync["sync.py<br>plan &amp; apply"]',
        '  sync -->|REST API| api(("labapi.py<br>http://api:8000"))',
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
            print(f"WARNING: page8.yaml has no answer for '{key}'")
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
<title>Network {last4}: YANG Schema &amp; Validation Gate</title>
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
<h1>YANG Schema &amp; Validation Gate</h1>
<p class="meta">Student ID ending {last4} · generated from <code>{source}</code> by <code>make_page8.py</code> on {today}</p>
<p id="summary">YANG model <code>wic2005-intent.yang</code> (revision 2) governing {n_vlans} VLANs and {n_acls} ACL entries on <code>{v4_block}</code>.
Placed in front of <code>sync.py</code> via <code>validate.py</code> and <code>yanglint</code> so invalid intent is rejected before any plan or API request is sent.</p>
<p>Repository: <a id="repository" href="{repo}">{repo}</a></p>

<h2>Validation gate pipeline</h2>
<pre class="mermaid" id="diagram">{diagram}</pre>

<h2>Schema rules (<code>wic2005-intent.yang</code>)</h2>
<section id="schema-rules">{rules_table}</section>

<h3>YANG module source</h3>
<section id="yang-source">{yang_model}</section>

<h2>Validated intent (<code>{source}</code>)</h2>
<h3>VLANs</h3>
<section id="vlans">{vlans_table}</section>
<h3>ACL entries</h3>
<section id="acls">{acls_table}</section>

<h2>Evidence from tests &amp; schema checks</h2>
<section id="evidence">{evidence}</section>

<h2>What I learned (G5)</h2>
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
    source = sys.argv[1] if len(sys.argv) == 2 else "week8/intent.yaml"
    with open(source, encoding="utf-8") as f:
        intent = yaml.safe_load(f) or {}

    page_path = "page8.yaml" if os.path.exists("page8.yaml") else "week8/page8.yaml"
    with open(page_path, encoding="utf-8") as f:
        page = yaml.safe_load(f) or {}

    last4 = str(intent.get("student_id_last4", "9808"))
    nn = int(last4[2:])
    n_vlans = len(get_vlans(intent))
    n_acls = len(get_acls(intent))
    repo_url = str(page.get("repository") or "").strip()

    os.makedirs("docs/week8", exist_ok=True)
    with open("docs/week8/index.html", "w", encoding="utf-8") as f:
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
                rules_table=rules_section(),
                yang_model=yang_section(YANG_PATH),
                vlans_table=vlans_section(intent),
                acls_table=acls_section(intent),
                evidence="\n".join(evidence_section(*e) for e in EVIDENCE),
                answers=answers_section(page),
                data=json.dumps(intent, indent=2).replace("</", "<\\/"),
            )
        )
    print("Wrote docs/week8/index.html")


if __name__ == "__main__":
    main()