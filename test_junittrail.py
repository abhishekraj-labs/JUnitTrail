import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

import junittrail as jt


class TrailTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.xml = Path(temp.name) / "first.xml"
        self.out = self.xml.with_suffix(".html")

    def write(self, content):
        self.xml.write_text(content, encoding="utf-8")
        return self.xml

    def command(self, *args):
        return subprocess.run([sys.executable, jt.__file__, *args], capture_output=True)

    def test_skips_and_missing(self):
        self.assertEqual(jt.classify(["failed", "skipped", "missing", "passed"]), "recovered")
        self.assertEqual(jt.classify(["passed", "missing", "failed"]), "regression")
        self.assertEqual(jt.classify(["failed", "skipped"]), "unobserved")

    def test_duplicate_statuses(self):
        for statuses, outcome in [(["passed", "error"], "mixed"), (["passed", "passed"], "passed"),
                                  (["skipped", "failed"], "failed"), ([], "missing")]:
            self.assertEqual(jt.combine(statuses), outcome)
            self.assertEqual(jt.combine(reversed(statuses)), outcome)

    def test_namespace_and_nesting(self):
        obs = jt.read_report(self.write('<testsuites xmlns="urn:test"><testsuite name="A">'
                                        '<testsuite name="B"><testcase name="ok"/></testsuite>'
                                        '</testsuite></testsuites>'))
        self.assertEqual(obs, {("A / B", "ok"): ["passed"]})

    def test_mixed_result(self):
        self.write('<testsuite><testcase name="a"/><testcase name="a"><error/></testcase></testsuite>')
        row = jt.analyze([self.xml, self.xml])["tests"][0]
        self.assertEqual(row["counts"], [2, 2])
        self.assertEqual(row["category"], "retry")

    def test_class_separation(self):
        obs = jt.read_report(self.write('<testsuite><testcase name="x" classname="one"/>'
                                        '<testcase name="x" classname="two"/></testsuite>'))
        self.assertEqual(len(obs), 2)

    def test_retry_tags(self):
        obs = jt.read_report(self.write('<testsuite><testcase name="x"><flakyError/></testcase>'
                                        '<testcase name="z"><failure/><rerunFailure/></testcase></testsuite>'))
        self.assertEqual(obs[("", "x")], ["mixed"])
        self.assertEqual(obs[("", "z")], ["failed"])

    def test_reject_invalid(self):
        for payload in ["<testsuites/>", "<other/>", "<testsuite><testcase/></testsuite>",
                        '<!DOCTYPE testsuite><testsuite><testcase name="x"/></testsuite>', "\0"]:
            with self.subTest(data=payload), self.assertRaises(ValueError):
                jt.read_report(self.write(payload))

    def test_bad_xml(self):
        with self.assertRaises(ET.ParseError):
            jt.read_report(self.write("<testsuite>"))
        self.assertEqual(self.command(self.xml, self.xml).returncode, 2)

    def test_escaped_text_and_logs(self):
        self.write('<testsuite><testcase name="&lt;script&gt;"><failure>omit me</failure>'
                   '<system-out>omit me</system-out></testcase></testsuite>')
        report = jt.analyze([self.xml, self.xml])
        self.assertNotIn("omit me", json.dumps(report))
        page = jt.html_report(report)
        self.assertEqual(page.count("<script>"), 1)
        self.assertIn("&lt;script&gt;", page)

    def test_all_signals(self):
        t = self.command("--demo", "--json")
        self.assertEqual(t.returncode, 0)
        self.assertEqual(json.loads(t.stdout)["summary"], dict.fromkeys(jt.RANK, 1))

    def test_gates(self):
        self.write('<testsuite><testcase name="x"><failure/></testcase></testsuite>')
        for gate, status in [("regression", 0), ("failure", 1)]:
            self.assertEqual(self.command(self.xml, self.xml, "--fail-on", gate).returncode, status)
        self.assertEqual(self.command("--demo", "--fail-on", "regression").returncode, 1)

    def test_create_only(self):
        self.assertEqual(self.command("--demo", "--html", self.out).returncode, 0)
        self.out.write_text("keep")
        self.assertEqual(self.command("--demo", "--html", self.out).returncode, 2)
        self.assertEqual(self.out.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
