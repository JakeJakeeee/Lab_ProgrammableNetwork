#!/usr/bin/env python3
"""Week 4 lab: generate your OpenFlow / SDN page using page4.yaml.

Run it from your netlab folder:
    python3 make_page4.py
    # or: python3 make_page4.py page4.yaml

Writes docs/week4/index.html with the Week 4 topology, Mermaid diagram,
OpenFlow flow tables (Steps 0-6), and your answers from page4.yaml.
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
    "network": f"10.{NN}.0.0/24",
    "controller": {
        "name": "c0",
        "label": "ovs-testcontroller",
        "address": "127.0.0.1:6653",
    },
    "switch": {
        "name": "s1",
        "type": "Open vSwitch",
    },
    "hosts": [
        {"name": "h1", "ip": f"10.{NN}.0.1", "mac": "00:00:00:00:00:01", "port": 1, "intf": "s1-eth1"},
        {"name": "h2", "ip": f"10.{NN}.0.2", "mac": "00:00:00:00:00:02", "port": 2, "intf": "s1-eth2"},
        {"name": "h3", "ip": f"10.{NN}.0.3", "mac": "00:00:00:00:00:03", "port": 3, "intf": "s1-eth3"},
    ],
    "stages": [
        {
            "title": "Step 0 — Empty switch (fail-mode: secure)",
            "note": "With --controller none and an empty flow table, every ping is dropped.",
            "flows": [],
        },
        {
            "title": "Step 1 — Hub",
            "note": "One wildcard rule floods every packet out all ports; h3 overhears h1 to h2 pings.",
            "flows": [
                {"priority": 32768, "match": "(any)", "action": "flood"},
            ],
        },
        {
            "title": "Step 2 — Manual learning switch",
            "note": "ARP still floods, while unicast frames go only to the port for their destination MAC.",
            "flows": [
                {"priority": 32768, "match": "arp", "action": "flood"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:01", "action": "output:1"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:02", "action": "output:2"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:03", "action": "output:3"},
            ],
        },
        {
            "title": "Step 3 — Firewall with priority",
            "note": "Raising the ICMP drop rule to priority 40000 ensures it overrides the default 32768 forwarding rule.",
            "flows": [
                {"priority": 40000, "match": f"icmp,nw_src=10.{NN}.0.1,nw_dst=10.{NN}.0.3", "action": "drop"},
                {"priority": 32768, "match": "arp", "action": "flood"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:01", "action": "output:1"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:02", "action": "output:2"},
                {"priority": 32768, "match": "dl_dst=00:00:00:00:00:03", "action": "output:3"},
            ],
        },
        {
            "title": "Steps 4–6 — Reactive controller & fail-mode",
            "note": "ovs-testcontroller installs a priority 0 table-miss rule plus per-conversation flows (idle_timeout=60). Killing the controller breaks new flows in secure mode; standalone falls back to a learning switch.",
            "flows": [
                {"priority": 32768, "match": "reactive host-to-host flows (idle_timeout=60)", "action": "output:<port>"},
                {"priority": 0, "match": "(table-miss / anything)", "action": "CONTROLLER"},
            ],
        },
    ],
}


def esc(text):
    return html.escape(str(text))


def hosts_section(spec):
    sw = spec["switch"]["name"]
    rows = "".join(
        f"<tr><td>{esc(h['name'])}</td>"
        f"<td><code>{esc(h['ip'])}</code></td>"
        f"<td><code>{esc(h['mac'])}</code></td>"
        f"<td>{esc(sw)} port {esc(h['port'])} (<code>{esc(h['intf'])}</code>)</td></tr>"
        for h in spec["hosts"]
    )
    return (
        "<table><thead><tr>"
        "<th>Host</th><th>IPv4</th><th>MAC</th><th>Switch Port</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def mermaid_diagram(spec):
    sw = spec["switch"]
    ctrl = spec["controller"]
    lines = ["graph LR"]
    lines.append(
        f'  {ctrl["name"]}["{ctrl["label"]}<br>{ctrl["address"]}"] '
        f'-.->|OpenFlow · Step 4| {sw["name"]}(("{sw["name"]}<br>{sw["type"]}"))'
    )
    for h in spec["hosts"]:
        lines.append(
            f'  {sw["name"]} ---|port {h["port"]}| '
            f'{h["name"]}["{h["name"]}<br>{h["ip"]}<br>{h["mac"]}"]'
        )
    return "\n".join(lines)


def flow_tables_section(spec):
    out = []
    for stage in spec["stages"]:
        out.append(f"<h3>{esc(stage['title'])}</h3>")
        out.append(f"<p>{esc(stage['note'])}</p>")
        flows = sorted(stage["flows"], key=lambda f: f["priority"], reverse=True)
        if not flows:
            out.append('<p class="meta">Flow table is empty (unmatched packets are dropped).</p>')
        else:
            rows = "".join(
                f"<tr><td><code>{esc(f['priority'])}</code></td>"
                f"<td><code>{esc(f['match'])}</code></td>"
                f"<td><code>{esc(f['action'])}</code></td></tr>"
                for f in flows
            )
            out.append(
                "<table><thead><tr>"
                "<th>Priority</th><th>Match</th><th>Action</th>"
                f"</tr></thead><tbody>{rows}</tbody></table>"
            )
    return "".join(out)


def answers_section(page):
    parts = []
    for key, qa in (page.get("answers") or {}).items():
        answer = str(qa.get("answer") or "").strip()
        if not answer:
            print(f"WARNING: page4.yaml has no answer for '{key}'")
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
<title>Network {last4}: OpenFlow &amp; SDN</title>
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
<h1>OpenFlow &amp; Software-Defined Networking</h1>
<p class="meta">Student ID ending {last4} · generated from <code>{source}</code> by <code>make_page4.py</code> on {today}</p>
<p id="summary">1 Open vSwitch (<code>{switch_name}</code>), {n_hosts} hosts, and <code>ovs-testcontroller</code> on <code>{v4_block}</code>.
Built from an empty flow table into a hub, manual learning switch, priority-based ICMP firewall, and reactive controller setup with fail-mode testing.</p>
<p>Repository: <a id="repository" href="{repo}">{repo}</a></p>

<h2>The network</h2>
<h3>Hosts and switch ports</h3>
<section id="hosts">{hosts_table}</section>
<h3>Diagram</h3>
<pre class="mermaid" id="diagram">{diagram}</pre>

<h2>OpenFlow tables (Steps 0–6)</h2>
<section id="flow-tables">{flow_tables}</section>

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
    source = sys.argv[1] if len(sys.argv) == 2 else "page4.yaml"
    with open(source, encoding="utf-8") as f:
        page = yaml.safe_load(f) or {}

    repo_url = str(page.get("repository") or "").strip()
    os.makedirs("docs/week4", exist_ok=True)
    with open("docs/week4/index.html", "w", encoding="utf-8") as f:
        f.write(
            PAGE.format(
                last4=esc(TOPOLOGY["student_id_last4"]),
                source=esc(source),
                today=datetime.date.today().isoformat(),
                switch_name=esc(TOPOLOGY["switch"]["name"]),
                n_hosts=len(TOPOLOGY["hosts"]),
                v4_block=esc(TOPOLOGY["network"]),
                repo=esc(repo_url),
                hosts_table=hosts_section(TOPOLOGY),
                diagram=esc(mermaid_diagram(TOPOLOGY)),
                flow_tables=flow_tables_section(TOPOLOGY),
                answers=answers_section(page),
                data=json.dumps(TOPOLOGY, indent=2).replace("</", "<\\/"),
            )
        )
    print("Wrote docs/week4/index.html")


if __name__ == "__main__":
    main()