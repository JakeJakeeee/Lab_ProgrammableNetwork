#!/usr/bin/env python3
"""Generate a central portfolio hub page at docs/portfolio/index.html linking Weeks 2-8.

Run from your netlab folder:
    python3 make_portfolio.py
"""
import datetime
import html
import os

import yaml

LAST4 = "9808"
REPO = "https://github.com/jakejakeeee/Lab_ProgrammableNetwork"


def get_week5_repo():
    if os.path.exists("page5.yaml"):
        with open("page5.yaml", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            url = data.get("pull_request")
            if url:
                return str(url).strip()
    return REPO


WEEKS = [
    (
        "Week 2",
        "My network, built from data",
        "docs/index.html",
        "../index.html",
        f"{REPO}",
        "YAML-driven Linux bridge LANs on 10.8.0.0/16 and fd00:9808::/32.",
    ),
    (
        "Week 3",
        "Routed network, from data",
        "docs/week3/index.html",
        "../week3/index.html",
        f"{REPO}/tree/main/week3",
        "4-router diamond topology, summary route (10.8.32.0/23), and check_paths() loop checks.",
    ),
    (
        "Week 4",
        "OpenFlow & SDN",
        "docs/week4/index.html",
        "../week4/index.html",
        f"{REPO}",
        "Manual Open vSwitch flow rules, priority firewall, reactive controller, and fail-modes.",
    ),
    (
        "Week 5",
        "P4 Tunnel & Hop Limit",
        "docs/week5/index.html",
        "../week5/index.html",
        get_week5_repo(),
        "Custom 5-byte P4 tunnel header (0x1212) with 8-bit hop_limit to stop data-plane loops.",
    ),
    (
        "Week 6",
        "Multi-Tenant VXLAN Overlay",
        "docs/week6/index.html",
        "../week6/index.html",
        f"{REPO}",
        "Overlapping tenant subnets over VXLAN, tenant isolation, and check_mtu() validation.",
    ),
    (
        "Week 7",
        "Declarative API Client (sync.py)",
        "docs/week7/index.html",
        "../week7/index.html",
        f"{REPO}/tree/main/week7",
        "Idempotent REST client with --dry-run, Idempotency-Key retries, chaos & token expiry handling.",
    ),
    (
        "Week 8",
        "YANG Schema & Validation Gate",
        "docs/week8/index.html",
        "../week8/index.html",
        f"{REPO}/tree/main/week8",
        "wic2005-intent.yang (rev 2) gating sync.py via validate.py and yanglint with 9 test cases.",
    ),
]

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Programmable Networks Portfolio ({last4})</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 56rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.55; color: #1f2937; }}
  h1 {{ font-size: 1.7rem; margin-bottom: .2rem; }}
  h2 {{ margin-top: 2rem; border-bottom: 1px solid #e5e7eb; }}
  table {{ border-collapse: collapse; width: 100%; font-size: .94rem; margin-top: 1rem; }}
  th, td {{ border-bottom: 1px solid #e5e7eb; padding: .6rem .5rem; text-align: left; vertical-align: top; }}
  a {{ color: #2563eb; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .meta {{ color: #6b7280; font-size: .88rem; }}
  .badge-ok {{ display: inline-block; padding: .1rem .45rem; border-radius: .3rem; background: #ecfdf5; color: #065f46; font-size: .8rem; font-weight: 600; }}
  .badge-miss {{ display: inline-block; padding: .1rem .45rem; border-radius: .3rem; background: #fef2f2; color: #991b1b; font-size: .8rem; font-weight: 600; }}
  code {{ font-size: .88em; }}
</style>
</head>
<body>
<h1>Programmable Networks — Lab Portfolio</h1>
<p class="meta">Student ID ending {last4} · IPv4 <code>10.8.0.0/16</code> · IPv6 <code>fd00:9808::/32</code> · updated {today}</p>
<p>Main repository: <a href="{repo}">{repo}</a></p>

<h2>All Lab Pages (Weeks 2–8)</h2>
<table>
  <thead>
    <tr>
      <th>Week</th>
      <th>Page</th>
      <th>Summary</th>
      <th>Source</th>
    </tr>
  </thead>
  <tbody>
    {rows}
  </tbody>
</table>
</body>
</html>
"""


def esc(text):
    return html.escape(str(text))


def main():
    rows = []
    for week, title, local_path, href, src_url, summary in WEEKS:
        exists = os.path.exists(local_path)
        if exists:
            page_cell = f'<a href="{esc(href)}"><strong>{esc(title)}</strong></a>'
        else:
            print(f"WARNING: {local_path} not found yet")
            page_cell = f'{esc(title)} <span class="badge-miss">not generated</span>'

        rows.append(
            f"<tr>"
            f"<td><strong>{esc(week)}</strong></td>"
            f"<td>{page_cell}</td>"
            f"<td>{esc(summary)}</td>"
            f'<td><a href="{esc(src_url)}">GitHub</a></td>'
            f"</tr>"
        )

    os.makedirs("docs/portfolio", exist_ok=True)
    with open("docs/portfolio/index.html", "w", encoding="utf-8") as f:
        f.write(
            PAGE.format(
                last4=esc(LAST4),
                today=datetime.date.today().isoformat(),
                repo=esc(REPO),
                rows="\n    ".join(rows),
            )
        )
    print("Wrote docs/portfolio/index.html")


if __name__ == "__main__":
    main()