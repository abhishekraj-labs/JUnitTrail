"""Compare JUnit XML reports from oldest to newest with no third-party packages."""

import argparse
from collections import Counter, defaultdict
from html import escape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

FAIL = {"failed", "error", "mixed"}
SYMBOL = {"passed": "P", "failed": "F", "error": "E", "mixed": "R",
          "skipped": "S", "missing": "-"}
RANK = ["regression", "new failure", "recurring", "retry", "recovered",
        "intermittent", "unobserved", "passing"]
LIMIT = 32 * 1024 * 1024


def local(tag):
    return tag.rsplit("}", 1)[-1]


def read_report(path):
    with path.open("rb") as f:
        data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(f"{path.name} exceeds 32 MiB")
    if b"\0" in data or re.search(br"<!\s*(DOCTYPE|ENTITY)\b", data, re.I):
        raise ValueError(f"{path.name} must omit DTDs, entities and NUL bytes")
    root = ET.fromstring(data.decode("utf-8-sig"))
    if local(root.tag) not in {"testsuite", "testsuites"}:
        raise ValueError(f"{path.name} is not a JUnit testsuite")
    observations = defaultdict(list)
    stack = [(root, ())]
    while stack:
        el, suites = stack.pop()
        kind = local(el.tag)
        if kind in {"testsuites", "testsuite"}:
            if kind == "testsuite" and el.get("name"):
                suites += (el.get("name"),)
            stack.extend((child, suites) for child in reversed(el))
        elif kind == "testcase":
            name = el.get("name")
            if not name:
                raise ValueError(f"Unnamed testcase in {path.name}")
            key = (el.get("classname") or " / ".join(suites), name)
            tags = {local(child.tag) for child in el}
            if "error" in tags:
                status = "error"
            elif "failure" in tags:
                status = "failed"
            elif "skipped" in tags:
                status = "skipped"
            elif tags & {"flakyFailure", "flakyError", "rerunFailure", "rerunError"}:
                status = "mixed"
            else:
                status = "passed"
            observations[key].append(status)
    if not observations:
        raise ValueError(f"No testcases in {path.name}")
    return observations


def combine(values):
    statuses = set(values)
    if "mixed" in statuses or ("passed" in statuses and statuses & FAIL):
        return "mixed"
    for kind in ("error", "failed", "passed", "skipped"):
        if kind in statuses:
            return kind
    return "missing"


def classify(states):
    current = states[-1]
    prior = [s for s in states[:-1] if s not in ("missing", "skipped")]
    if current in ("missing", "skipped"):
        return "unobserved"
    if current == "mixed":
        return "retry"
    if current in FAIL:
        if not prior:
            return "new failure"
        return "regression" if prior[-1] == "passed" else "recurring"
    if prior and prior[-1] in FAIL:
        return "recovered"
    return "intermittent" if any(s in FAIL for s in prior) else "passing"


def analyze(paths):
    runs = [read_report(p) for p in paths]
    rows = []
    for group, name in sorted(set().union(*runs)):
        attempts = [r.get((group, name), []) for r in runs]
        states = [combine(a) for a in attempts]
        rows.append(dict(group=group, name=name, category=classify(states),
                         states=states, counts=list(map(len, attempts))))
    rows.sort(key=lambda row: RANK.index(row["category"]))
    return {"runs": [p.name for p in paths],
            "summary": dict(Counter(row["category"] for row in rows)), "tests": rows}


def history(row):
    return "".join(SYMBOL[state] for state in row["states"])


def text_report(report):
    print("Oldest first   " + "  ->  ".join(report["runs"]))
    print("P pass   F fail   E error   R mixed   S skip   - missing\n")
    for row in report["tests"]:
        label = f"{row['group']} / {row['name']}"
        print(f"{history(row)}  {row['category']:14s}  {label}")


def html_report(report):
    headers = "".join(f'<th scope="col" title="{escape(name)}">{i}</th>'
                      for i, name in enumerate(report["runs"], 1))
    lines = []
    for row in report["tests"]:
        cells = "".join(
            f'<td><b class="{s}" title="{s} • {n} entries">{SYMBOL[s]}</b></td>'
            for s, n in zip(row["states"], row["counts"]))
        lines.append(f'<tr data-kind="{row["category"]}"><th scope="row">'
                     f'<small>{escape(row["group"])}</small>{escape(row["name"])}</th>'
                     f'<td>{row["category"]}</td>{cells}</tr>')
    options = "".join(f'<option value="{k}">{k} ({v})</option>'
                      for k, v in report["summary"].items())
    runs = "".join(f"<li>{escape(n)}</li>" for n in report["runs"])
    legend = "".join(f'<span><b class="{s}">{v}</b> {s}</span>' for s, v in SYMBOL.items())
    return """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>JUnitTrail • Test history</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui;color:#18283d;background:#f4f6fc;margin:5vw auto;
padding:0 5vw;max-width:1400px}h1{font-size:clamp(30px,5vw,54px);letter-spacing:-.05em;margin:0}
header{font-weight:750;color:#5745b5;letter-spacing:.13em}section{display:flex;gap:14px;align-items:center;
flex-wrap:wrap;margin:22px 0}input,select{font:inherit;border:1px solid #8694ad;padding:9px 12px;
border-radius:8px;max-width:100%;background:white;color:inherit}div{overflow:auto;background:white;
border-radius:12px;border:1px solid #d5dcec}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:13px 10px;border-bottom:1px solid #e5e9f2;text-align:center}tr:last-child>*{border:0}
th:first-child,td:nth-child(2){text-align:left;padding-left:18px}thead{background:#e8edf8}
b{display:inline-block;border-radius:7px;padding:5px;min-width:31px;text-align:center;background:#eef0f4}
small{display:block;font-weight:500;color:#546883}.passed{background:#c3f4e4;color:#084d3d}
.error,.failed{color:#85132b;background:#ffdce1}.mixed{background:#ffecac;color:#594506}
li{overflow-wrap:anywhere}summary{cursor:pointer}output{font-variant-numeric:tabular-nums}
</style><header>JUNITTRAIL</header><h1>Test history</h1>
<details><summary>Run order · oldest first</summary><ol>""" + runs + """</ol></details>
<section>""" + legend + """</section>
<section><input type="search" aria-label="Find a test" placeholder="Find a test">
<select aria-label="Category"><option value="">All categories</option>""" + options + """</select>
<output aria-live="polite"></output></section>
<div tabindex="0" role="region" aria-label="Test results"><table><thead><tr>
<th scope="col">Test</th><th scope="col">Latest signal</th>""" + headers + """</tr></thead>
<tbody>""" + "".join(lines) + """</tbody></table></div>
<script>
const find = document.querySelector('input'), kind = document.querySelector('select');
const rows = [...document.querySelectorAll('tbody tr')];
function filter() {
  let count = 0;
  for (const row of rows) {
    row.hidden = !!((kind.value && kind.value !== row.dataset.kind) ||
      !row.cells[0].innerText.toLowerCase().includes(find.value.toLowerCase()));
    if (!row.hidden) count++;
  }
  document.querySelector('output').textContent = count + ' of ' + rows.length + ' tests';
}
find.oninput = kind.onchange = filter;
filter();
</script></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="*", type=Path, help="JUnit XML files, oldest first")
    parser.add_argument("--demo", action="store_true", help="use the bundled reports")
    out = parser.add_mutually_exclusive_group()
    out.add_argument("--json", action="store_true")
    out.add_argument("--html", type=Path, help="write a new standalone report")
    parser.add_argument("--fail-on", choices=["regression", "failure"])
    args = parser.parse_args(argv)
    if args.demo and args.runs:
        parser.error("use --demo or provide files")
    if args.demo:
        args.runs = [Path(__file__).with_name(f"run{i}.xml") for i in range(1, 4)]
    if len(args.runs) < 2:
        parser.error("provide at least two runs in chronological order")
    try:
        report = analyze(args.runs)
        if args.html:
            with args.html.open("x", encoding="utf-8") as dest:
                dest.write(html_report(report))
        elif args.json:
            print(json.dumps(report, indent=2))
        else:
            text_report(report)
    except (ValueError, OSError, ET.ParseError, LookupError) as exc:
        parser.error(str(exc))
    blocking = {"regression", "new failure"}
    if args.fail_on == "failure":
        blocking.update({"recurring", "retry"})
    return int(bool(args.fail_on and blocking.intersection(report["summary"])))


if __name__ == "__main__":
    sys.exit(main())
