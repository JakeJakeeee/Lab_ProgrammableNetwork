#!/usr/bin/env python3
"""Week 5 assignment: generate your P4 tunnel & hop-limit page using page5.yaml.

Run it from your netlab folder:
    python3 make_page5.py
    # or: python3 make_page5.py page5.yaml

Writes docs/week5/index.html with the Week 5 P4 topology, Mermaid diagram,
myTunnel header comparison, switch forwarding tables, a link to the separate
Week 5 repository/PR for raw evidence logs, and your report from page5.yaml.
"""
import datetime
import html
import json
import os
import sys

import yaml

LAST4 = "9808"
NN = int(LAST4[2:])  # 8

TOPOLOGY = {
    "student_id_last4": LAST4,
    "network": f"10.{NN}.0.0/16",
    "ethertype": "0x1212",
    "default_hops": 8,
    "switches": [
        {"name": "s1", "program": "tunnel.p4", "thrift": 9090},
        {"name": "s2", "program": "tunnel.p4 (or tunnel_v1.p4 in C5)", "thrift": 9091},
    ],
    "hosts": [
        {"name": "h1", "ip": f"10.{NN}.0.1", "tunnel_exit": 1, "switch": "s1", "port": 1},
        {"name": "h2", "ip": f"10.{NN}.0.2", "tunnel_exit": 2, "switch": "s2", "port": 2},
        {"name": "h3", "ip": f"10.{NN}.0.3", "tunnel_exit": 3, "switch": "s2", "port": 3},
    ],
    "header_fields": [
        {"field": "proto_id", "size": "16 bits (2 bytes)", "v1": "Offset 0", "v2": "Offset 0 (unchanged)", "role": "Inner protocol type (0x0800 = IPv4)"},
        {"field": "dst_id", "size": "16 bits (2 bytes)", "v1": "Offset 2", "v2": "Offset 2 (unchanged)", "role": "Tunnel exit ID looked up in myTunnel_exact"},
        {"field": "hop_limit", "size": "8 bits (1 byte)", "v1": "Not present (4B total)", "v2": "Offset 4 (5B total)", "role": "Checked for 0 then decremented in ingress (starts at 8)"},
    ],
    "tables": {
        "s1": [
            {"table": "myTunnel_exact", "match": "dst_id = 1", "action": "myTunnel_forward(port=1)", "note": "Local host h1"},
            {"table": "myTunnel_exact", "match": "dst_id = 2", "action": "myTunnel_forward(port=2)", "note": "Forward to s2"},
            {"table": "myTunnel_exact", "match": "dst_id = 3", "action": "myTunnel_forward(port=2)", "note": "Forward to s2"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.1/32", "action": "ipv4_forward(port=1)", "note": "Decrements IPv4 TTL"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.2/32", "action": "ipv4_forward(port=2)", "note": "Decrements IPv4 TTL"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.3/32", "action": "ipv4_forward(port=2)", "note": "Decrements IPv4 TTL"},
        ],
        "s2": [
            {"table": "myTunnel_exact", "match": "dst_id = 1", "action": "myTunnel_forward(port=1)", "note": "Forward to s1"},
            {"table": "myTunnel_exact", "match": "dst_id = 2", "action": "myTunnel_forward(port=2)", "note": "Local host h2"},
            {"table": "myTunnel_exact", "match": "dst_id = 3", "action": "myTunnel_forward(port=3)", "note": "Changed to port 1 (handle 2) to trigger loop in C1/C4/C5"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.1/32", "action": "ipv4_forward(port=1)", "note": "Decrements IPv4 TTL"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.2/32", "action": "ipv4_forward(port=2)", "note": "Decrements IPv4 TTL"},
            {"table": "ipv4_lpm", "match": f"10.{NN}.0.3/32", "action": "ipv4_forward(port=3)", "note": "Decrements IPv4 TTL"},
        ],
    },
    "results": [
        {"test": "C1 — Loop (before hop limit)", "file": "assignment/evidence/loop-before.txt", "outcome": "Infinite loop: s1 1242 -> 1561, s2 1242 -> 1562 in 5s"},
        {"test": "C4 — Normal delivery & IPv4", "file": "assignment/evidence/delivery.txt", "outcome": "Tunnel arrives with hop_limit=6 (start 8, IP TTL 64); plain ping 0% loss (TTL 62)"},
        {"test": "C4 — Loop (with hop limit)", "file": "assignment/evidence/loop-after.txt", "outcome": "Stopped after 9 passes (s1: +5, s2: +4): forwarded 8 times, dropped on 9th pass"},
        {"test": "C5 — Mixed rollout (s1 new, s2 old)", "file": "assignment/evidence/mixed.txt", "outcome": "s2 misread 5B header as 4B (IPv4 shifted 1B, proto 0x11 -> 0x0d); loop ended after 17 passes"},
    ],
}


def esc(text):
    return html.escape(str(text))


def hosts_section(spec):
    rows = "".join(
        f"<tr><td>{esc(h['name'])}</td>"
        f"<td><code>{esc(h['ip'])}</code></td>"
        f"<td><code>{esc(h['tunnel_exit'])}</code></td>"
        f"<td>{esc(h['switch'])} port {esc(h['port'])}</td></tr>"
        for h in spec["hosts"]
    )
    return (
        "<table><thead><tr>"
        "<th>Host</th><th>IPv4</th><th>Tunnel Exit ID</th><th>Connected Switch Port</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def header_section(spec):
    rows = "".join(
        f"<tr><td><code>{esc(f['field'])}</code></td>"
        f"<td>{esc(f['size'])}</td>"
        f"<td>{esc(f['v1'])}</td>"
        f"<td>{esc(f['v2'])}</td>"
        f"<td>{esc(f['role'])}</td></tr>"
        for f in spec["header_fields"]
    )
    return (
        "<table><thead><tr>"
        "<th>Field</th><th>Size</th><th>v1 (Lab)</th><th>v2 (Hop Limit)</th><th>Purpose</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def tables_section(spec):
    out = []
    for sw, entries in spec["tables"].items():
        out.append(f"<h3>{esc(sw)}</h3>")
        rows = "".join(
            f"<tr><td><code>{esc(e['table'])}</code></td>"
            f"<td><code>{esc(e['match'])}</code></td>"
            f"<td><code>{esc(e['action'])}</code></td>"
            f"<td>{esc(e['note'])}</td></tr>"
            for e in entries
        )
        out.append(
            "<table><thead><tr>"
            "<th>Table</th><th>Match Key</th><th>Action</th><th>Notes</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )
    return "".join(out)


def results_section(spec):
    rows = "".join(
        f"<tr><td>{esc(r['test'])}</td>"
        f"<td><code>{esc(r['file'])}</code></td>"
        f"<td>{esc(r['outcome'])}</td></tr>"
        for r in spec["results"]
    )
    return (
        "<table><thead><tr>"
        "<th>Experiment</th><th>Evidence File</th><th>Observed Outcome</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def mermaid_diagram(spec):
    h1, h2, h3 = spec["hosts"]
    return "\n".join([
        "graph LR",
        f'  h1["h1<br>{h1["ip"]}<br>tunnel exit 1"] ---|port 1| s1(("s1<br>BMv2 · tunnel.p4<br>thrift 9090"))',
        '  s1 ---|port 2 - port 1| s2(("s2<br>BMv2 · tunnel.p4<br>thrift 9091"))',
        f'  s2 ---|port 2| h2["h2<br>{h2["ip"]}<br>tunnel exit 2"]',
        f'  s2 ---|port 3| h3["h3<br>{h3["ip"]}<br>tunnel exit 3"]',
    ])


def evidence_section(repo_url):
    link = f'<a href="{esc(repo_url)}">{esc(repo_url)}</a>' if repo_url else "(repository link not set in page5.yaml)"
    return (
        "<h2>Evidence logs</h2>\n"
        '<section id="evidence">\n'
        "<p>The Week 5 P4 lab and assignment live in a separate GitHub Codespaces repository. "
        "All raw evidence files (<code>assignment/evidence/loop-before.txt</code>, "
        "<code>delivery.txt</code>, <code>loop-after.txt</code>, and <code>mixed.txt</code>) "
        f"and the P4 code changes can be viewed in the pull request: {link}</p>\n"
        "</section>"
    )


def answers_section(page):
    parts = []
    for key, qa in (page.get("answers") or {}).items():
        answer = str(qa.get("answer") or "").strip()
        if not answer:
            print(f"WARNING: page5.yaml has no answer for '{key}'")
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
<title>Network {last4}: P4 Tunnel Hop Limit</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 52rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.55; color: #1f2937; }}
  h1 {{ font-size: 1.6rem; margin-bottom: .2rem; }} h2 {{ margin-top: 2.2rem; border-bottom: 1px solid #e5e7eb; }}
  table {{ border-collapse: collapse; width: 100%; font-size: .92rem; margin-bottom: 1rem; }} th, td {{ border-bottom: 1px solid #e5e7eb; padding: .35rem .5rem; text-align: left; }}
  pre {{ background: #111827; color: #f3f4f6; padding: .8rem; border-radius: .4rem; overflow-x: auto; font-size: .82rem; }}
  pre.mermaid {{ background: none; color: inherit; }}
  .meta, .file {{ color: #6b7280; font-size: .85rem; }} code {{ font-size: .88em; }}
</style>
</head>
<body>
<p class="meta"><a href="../portfolio/index.html">All Labs</a> · <a href="../index.html">Week 2</a> · <a href="../week3/index.html">Week 3</a> · <a href="../week4/index.html">Week 4</a> · <a href="../week5/index.html">Week 5</a> · <a href="../week6/index.html">Week 6</a> · <a href="../week7/index.html">Week 7</a> · <a href="../week8/index.html">Week 8</a></p>
<h1>P4 Tunnel &amp; Hop Limit</h1>
<p class="meta">Student ID ending {last4} · generated from <code>{source}</code> by <code>make_page5.py</code> on {today}</p>
<p id="summary">2 BMv2 P4 switches (<code>s1</code>, <code>s2</code>) and 3 hosts on <code>{v4_block}</code> carrying a custom tunnel (EtherType <code>{ethertype}</code>).
Extended <code>myTunnel_t</code> with an 8-bit <code>hop_limit</code> (default <code>{default_hops}</code>) and check-before-decrement ingress logic to stop data-plane forwarding loops.</p>
<p>Pull Request / Repository: <a id="repository" href="{repo}">{repo}</a></p>

<h2>The network</h2>
<h3>Hosts and tunnel exits</h3>
<section id="hosts">{hosts_table}</section>
<h3>Diagram</h3>
<pre class="mermaid" id="diagram">{diagram}</pre>

<h2>Custom tunnel header (EtherType <code>{ethertype}</code>)</h2>
<section id="header-layout">{header_table}</section>

<h2>Switch forwarding tables</h2>
<section id="p4-tables">{p4_tables}</section>

<h2>Experiment summary</h2>
<section id="results">{results_table}</section>

{evidence}

<h2>Assignment report</h2>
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
    source = sys.argv[1] if len(sys.argv) == 2 else "page5.yaml"
    with open(source, encoding="utf-8") as f:
        page = yaml.safe_load(f) or {}

    repo_url = str(page.get("pull_request") or "").strip()
    os.makedirs("docs/week5", exist_ok=True)
    with open("docs/week5/index.html", "w", encoding="utf-8") as f:
        f.write(
            PAGE.format(
                last4=esc(TOPOLOGY["student_id_last4"]),
                source=esc(source),
                today=datetime.date.today().isoformat(),
                v4_block=esc(TOPOLOGY["network"]),
                ethertype=esc(TOPOLOGY["ethertype"]),
                default_hops=esc(TOPOLOGY["default_hops"]),
                repo=esc(repo_url),
                hosts_table=hosts_section(TOPOLOGY),
                diagram=esc(mermaid_diagram(TOPOLOGY)),
                header_table=header_section(TOPOLOGY),
                p4_tables=tables_section(TOPOLOGY),
                results_table=results_section(TOPOLOGY),
                evidence=evidence_section(repo_url),
                answers=answers_section(page),
                data=json.dumps(TOPOLOGY, indent=2).replace("</", "<\\/"),
            )
        )
    print("Wrote docs/week5/index.html")


if __name__ == "__main__":
    main()