# JUnitTrail

Turn a stack of JUnit XML files into one searchable history of test failures. Start with the newest regressions, see which tests recovered after a gap, and distinguish skipped tests from tests that disappeared.

Runs locally with Python 3.11+ and the standard library. No server, account, build ID or CI integration required.

## Open the demo

```sh
python junittrail.py --demo
python junittrail.py --demo --html history.html
```

Open the new file in a browser. Pick a category or type a test name to filter the heatmap. Hover over a cell to see how many entries were merged. The report is a single self-contained file. Use a new filename for each export so an earlier report stays intact.


## Compare real builds

Pass one UTF-8 JUnit report per build, **oldest first**. File timestamps and lexical order are ignored. Use a consistent suite, branch and platform. Merge shards of the same run before comparison.

```sh
python junittrail.py previous.xml current.xml --fail-on regression
python junittrail.py a.xml b.xml c.xml --json > history.json
python junittrail.py a.xml b.xml c.xml --html review.html
```

### Read the signals

Each character represents one run. P means passed, F failed, E error, R mixed outcomes or a retry marker, S skipped and a dash means absent. The last column is the current run.

| History | Category | Interpretation |
| --- | --- | --- |
| PPF | regression | Failed after the most recent observed pass |
| -SF | new failure | No prior executed result to compare |
| FSE | recurring | Previously failed or mixed, still failing |
| PPR | retry | Conflicting results or a retry marker in this run |
| E-P | recovered | Passed after a failed or mixed observation |
| FPP | intermittent | Passing twice after an earlier adverse result |
| FPS | unobserved | Skipped or absent in the latest run |
| PPP | passing | No observed failures |

These categories describe observations. A transition can reflect a code change, configuration or infrastructure problem. Investigate it before labelling a test flaky.

### CI behavior

Exit 0 by default after a successful report. Exit 2 for input or output errors. With a gate, exit 1 after writing the report when the gate triggers.

- `--fail-on regression` catches regressions and new failures.
- `--fail-on failure` also catches recurring failures and mixed results.

JSON includes ordered run basenames, category totals, and a row per test with group, name, category, states and counts. Only observed categories appear in the totals.

### Identity and boundaries

A test is identified by classname and name. A missing classname falls back to the nested suite path. Duplicate entries in one run are merged. An error takes priority over a failure, a pass plus failure or error becomes mixed, and a skip alone is unobserved. Surefire flaky and rerun tags count as mixed unless a final failure, error or skip is present. Duplicate names can conflate different inputs. Include unique parameter values in names where appropriate.

Use ordinary trusted UTF-8 XML up to 32 MiB per file. DTDs and NUL bytes are rejected. Empty suites without any test cases are rejected. Logs, stack traces and assertion messages are omitted from reports. Test names and filenames remain visible, so review them before sharing.

## Contributing

Run `python -B -m unittest -v`. A new reporter dialect should include a small synthetic XML example with the expected timeline. Please strip customer names and private build details from issue reports.

[MIT license](LICENSE) · Built with AI assistance.
