"""The audit record and its checks: geo_data.py and validate_audit_data.py."""

import contextlib
import datetime
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "skill", "scripts"))
FIXTURES = os.path.join(HERE, "fixtures")
BAD = os.path.join(FIXTURES, "bad")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import geo_data  # noqa: E402
import validate_audit_data  # noqa: E402


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


def run(main, argv):
    """Run a command in this process: (exit code, everything it printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as exc:      # argparse
            code = exc.code
    return code, out.getvalue()


# One broken file per rule. Each must be refused for its OWN reason, so the
# value is a phrase from that rule's message and the file gives one problem only.
BAD_FILES = {
    "wrong-total": ["overall", "55", "should be 41"],
    "wrong-total-half": ["overall", "should be 42"],
    "finding-label-missing": ["Finding SCHEMA-NONE", "evidence_label", "missing"],
    "finding-label-invalid": ["Finding SCHEMA-NONE", "evidence_label", "probably"],
    "crawler-label-missing": ["Crawler GPTBot", "evidence_label", "missing"],
    "crawler-label-invalid": ["Crawler GPTBot", "evidence_label", "seen"],
    "crawler-status-disallowed": ["Crawler Google-Extended", "Disallowed", "Blocked"],
    "crawler-unverified-allowed": ["Crawler GPTBot", "could-not-verify", "Could not verify"],
    "unverified-pass": ["Finding CUSTOM-TECH-HTTPS-OK", "could-not-verify", "never a pass"],
    "unverified-low": ["Finding TECH-SITEMAP-MISSING", "could-not-verify", "medium or higher"],
    "duplicate-id": ["Finding SCHEMA-NONE", "used by 2 findings"],
    "id-bad-pattern": ["CUSTOM_opening hours", "capitals, digits and hyphens"],
    "id-not-in-catalogue": ["SCHEMA-NOTHING", "not in the list", "CUSTOM-"],
    "platform-missing": ["platforms", "gemini"],
}


class GoodFiles(unittest.TestCase):

    def test_sound_fixtures_have_no_problems(self):
        for name in ("sample-audit-data.json", "realistic-audit-data.json"):
            self.assertEqual(geo_data.validate(load(name)), [], name)

    def test_the_list_fills_in_title_and_reason(self):
        finding = {"id": "SCHEMA-NONE", "severity": "high", "description": "x"}
        full = geo_data.resolve_finding(finding)
        self.assertEqual(full["title"], geo_data.catalog_entries()["SCHEMA-NONE"]["default_title"])
        self.assertTrue(full["why_it_matters"])
        self.assertNotIn("title", finding, "the caller's data must not be changed")


class BadFiles(unittest.TestCase):

    def test_every_bad_file_is_listed_and_the_reverse(self):
        on_disk = {n[:-5] for n in os.listdir(BAD) if n.endswith(".json")}
        self.assertEqual(on_disk, set(BAD_FILES))
        self.assertGreater(len(on_disk), 0)

    def test_each_bad_file_is_refused_for_its_own_reason_only(self):
        for name, phrases in sorted(BAD_FILES.items()):
            with self.subTest(name):
                problems = geo_data.validate(load(os.path.join("bad", name + ".json")))
                self.assertEqual(len(problems), 1, problems)
                for phrase in phrases:
                    self.assertIn(phrase, problems[0])

    def test_other_values_are_refused_with_the_place_named(self):
        def finding(i, key, value):
            return lambda d: d["findings"][i].__setitem__(key, value)

        def audit(key, value):
            return lambda d: d["audit"].__setitem__(key, value)

        cases = [
            (lambda d: d.__setitem__("schema_version", "2"), "schema_version"),
            (lambda d: d.__setitem__("medium_terms", ["x"]), "medium_terms"),
            (audit("date", "15 January 2026"), "date"),
            (audit("date", "2026-02-30"), "date"),
            (audit("date", "2026-1-5"), "date"),
            (audit("url", "https://x.example/;rm -rf ~"), "url"),
            (audit("url", "ftp://x.example"), "url"),
            (audit("brand_name", "Bread <b>"), "brand_name"),
            (audit("brand_name", "  "), "brand_name"),
            (audit("pages_analyzed", 0), "pages_analyzed"),
            (audit("pages_analyzed", True), "pages_analyzed"),
            (audit("measurement_mode", "browser"), "measurement_mode"),
            (audit("site_platform", {"name": "joomla", "evidence": "x"}), "site_platform"),
            (lambda d: d["scores"]["categories"].__setitem__("schema", 101), "schema"),
            (lambda d: d["scores"]["categories"].__setitem__("schema", "20"), "schema"),
            (lambda d: d["scores"]["categories"].pop("schema"), "schema"),
            (lambda d: d["scores"]["platforms"].__setitem__("copilot", 3), "copilot"),
            (lambda d: d.__setitem__("findings", []), "findings"),
            (finding(1, "severity", "urgent"), "severity"),
            (finding(1, "category", "seo"), "category"),
            (finding(1, "pages", "https://x"), "pages"),
            (finding(1, "evidence", ""), "evidence"),
            (finding(1, "description", None), "description"),
            (finding(1, "id", "SCHEMA-NONE\n"), "capitals, digits and hyphens"),
            (finding(1, "id", ["SCHEMA-NONE"]), "capitals, digits and hyphens"),
            (lambda d: d.__setitem__("not_measured", "speed"), "not_measured"),
            (lambda d: d["scores"].__setitem__("overall", 41.0), "overall"),
        ]
        for i, (change, phrase) in enumerate(cases):
            data = load("sample-audit-data.json")
            change(data)
            with self.subTest(i, phrase=phrase):
                problems = geo_data.validate(data)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(phrase, problems[0])

    def test_a_local_copy_recorded_under_its_public_address_is_refused(self):
        data = load("sample-audit-data.json")
        for finding in data["findings"]:
            finding["pages"] = ["http://127.0.0.1:4173/about"] if finding["pages"] else []
        problems = geo_data.validate(data)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("the address you read", problems[0])
        self.assertIn("http://127.0.0.1:4173/about", problems[0])
        data["audit"]["url"] = "http://127.0.0.1:4173"
        self.assertEqual(geo_data.validate(data), [])

    def test_pages_written_as_paths_are_not_taken_for_a_local_copy(self):
        data = load("sample-audit-data.json")
        for finding in data["findings"]:
            finding["pages"] = ["/about", "the homepage", "https://www.example.com/x"]
        self.assertEqual(geo_data.validate(data), [])

    def test_unknown_id_suggests_the_nearest_known_one(self):
        data = load("sample-audit-data.json")
        data["findings"][0]["id"] = "TECH-SITE-MAP-MISSING"
        self.assertIn("TECH-SITEMAP-MISSING", geo_data.validate(data)[0])


class Arithmetic(unittest.TestCase):

    def total(self, *scores):
        keys = ("ai_citability", "brand_authority", "content_eeat",
                "technical", "schema", "platform_optimization")
        return geo_data.weighted_total(dict(zip(keys, scores)))

    def test_weights(self):
        self.assertEqual(self.total(100, 0, 0, 0, 0, 0), 25)
        self.assertEqual(self.total(0, 100, 0, 0, 0, 0), 20)
        self.assertEqual(self.total(0, 0, 100, 0, 0, 0), 20)
        self.assertEqual(self.total(0, 0, 0, 100, 0, 0), 15)
        self.assertEqual(self.total(0, 0, 0, 0, 100, 0), 10)
        self.assertEqual(self.total(0, 0, 0, 0, 0, 100), 10)
        self.assertEqual(self.total(100, 100, 100, 100, 100, 100), 100)

    def test_a_half_always_rounds_up(self):
        self.assertEqual(self.total(0, 0, 0, 0, 5, 0), 1)       # 0.5
        self.assertEqual(self.total(0, 0, 0, 0, 25, 0), 3)      # 2.5, not 2
        self.assertEqual(self.total(0, 0, 0, 0, 24, 0), 2)      # 2.4


class Sentences(unittest.TestCase):

    def findings(self, **counts):
        out = []
        for label, n in counts.items():
            out += [{"evidence_label": label.replace("_", "-")}] * n
        return out

    def test_all_measured(self):
        self.assertEqual(
            geo_data.evidence_statement(self.findings(measured=5), "2026-01-15"),
            "All 5 findings in this report were measured directly on the live site "
            "on January 15, 2026.")

    def test_mixed(self):
        text = geo_data.evidence_statement(
            self.findings(measured=9, search_based=2, assumed=3, could_not_verify=4), "2026-01-15")
        self.assertEqual(
            text,
            "This report contains 18 findings. 9 were measured directly on the live site on "
            "January 15, 2026. 2 are based on search results, which can miss things. 3 are "
            "assumptions that were not checked. 4 could not be verified; none of them is "
            "counted as a pass.")
        numbers = [int(n) for n in re.findall(r"(?:^|\. )(\d+) ", text)]
        self.assertEqual(sum(numbers), 18)

    def test_clauses_with_no_findings_are_left_out(self):
        text = geo_data.evidence_statement(self.findings(measured=3, assumed=1), "2026-01-15")
        self.assertIn("1 is an assumption that was not checked.", text)
        self.assertNotIn("search", text)
        self.assertNotIn("verified", text)
        self.assertNotRegex(text, r"\b0\b")

    def test_nothing_measured_never_says_measured(self):
        text = geo_data.evidence_statement(self.findings(search_based=2), "2026-01-15")
        self.assertNotIn("measured", text)

    def test_one_finding(self):
        text = geo_data.evidence_statement(self.findings(measured=1), "2026-01-15")
        self.assertIn("The one finding in this report was measured directly", text)

    def test_a_local_copy_is_not_called_the_live_site(self):
        for url in ("http://127.0.0.1:4173", "http://localhost:3000/", "http://site.test",
                    "http://192.168.1.20:8080", "http://10.0.0.5", "http://[::1]:4173"):
            text = geo_data.evidence_statement(self.findings(measured=2), "2026-01-15", url)
            self.assertNotIn("the live site", text)
            self.assertIn("a local copy of the site", text)

    def test_a_public_address_is_the_live_site(self):
        for url in ("https://example.com", "http://8.8.8.8", "https://10.example.com"):
            self.assertFalse(geo_data.is_local(url), url)

    def scope(self, mode, not_measured=("Core Web Vitals", "press"), **extra):
        audit = dict(load("sample-audit-data.json")["audit"], measurement_mode=mode, **extra)
        return geo_data.scope_statement(audit, list(not_measured))

    def test_scope_for_each_mode(self):
        said = {m: self.scope(m) for m in ("raw-html", "rendered", "both")}
        self.assertEqual(len(set(said.values())), 3)
        self.assertIn("no browser rendering", said["raw-html"])
        self.assertIn("not checked separately", said["rendered"])
        self.assertIn("both", said["both"])
        for text in said.values():
            self.assertIn("6 pages were read", text)
            self.assertIn("Core Web Vitals; press", text)
            self.assertIn("a normal browser user-agent", text)

    def test_scope_with_nothing_left_out_does_not_print_an_empty_list(self):
        self.assertNotIn("Not measured", self.scope("both", not_measured=()))


class Text(unittest.TestCase):

    def test_every_kind_of_line_break_is_a_line_break(self):
        for sep in ("\n", "\r", "\r\n", "\v", "\f", "\x1c", "\x85", "\u2028", "\u2029"):
            self.assertEqual(geo_data.clean_lines("a%sb" % sep), ["a", "b"], repr(sep))
            self.assertEqual(geo_data.one_line("a%sb" % sep), "a b", repr(sep))

    def test_characters_that_hide_text_or_break_files_are_taken_out(self):
        self.assertEqual(geo_data.one_line("a\x00\x1b[31m\u202eb\U000e0041"), "a[31mb")
        self.assertEqual(geo_data.one_line("x\ud800y"), "x\ufffdy")


class Command(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="geo data test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name, content):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def test_exit_codes(self):
        good = os.path.join(FIXTURES, "sample-audit-data.json")
        code, said = run(validate_audit_data.main, [good])
        self.assertEqual(code, 0, said)
        self.assertIn("5 findings", said)
        code, said = run(validate_audit_data.main, [os.path.join(BAD, "wrong-total.json")])
        self.assertEqual(code, 1)
        self.assertIn("should be 41", said)
        code, said = run(validate_audit_data.main, [])
        self.assertEqual(code, 2)

    def test_a_date_after_today_is_refused_where_the_file_is_made(self):
        data, today = load("sample-audit-data.json"), datetime.date.today()
        for days, expected in ((-40, 0), (0, 0), (1, 1)):
            data["audit"]["date"] = (today + datetime.timedelta(days)).isoformat()
            code, said = run(validate_audit_data.main,
                             [self.write("dated.json", json.dumps(data))])
            self.assertEqual(code, expected, said)
        self.assertIn("this computer's clock", said)
        for shape in ("[]", "7", '{"audit": []}'):       # still a list of problems, not a crash
            code, said = run(validate_audit_data.main, [self.write("shape.json", shape)])
            self.assertIn(code, (1, 2), said)
            self.assertNotIn("Traceback", said)

    def test_unreadable_files_get_one_plain_line(self):
        cases = {
            "missing.json": None,
            "broken.json": '{"schema_version": "1",',
            "empty.json": "",
            "utf16.json": '{"a": 1}'.encode("utf-16"),
            "nan.json": '{"scores": NaN}',
            "twice.json": '{"findings": [], "findings": []}',
            "deep.json": "[" * 200000,
        }
        for name, content in cases.items():
            path = os.path.join(self.tmp, name)
            if content is not None:
                self.write(name, content)
            with self.subTest(name):
                code, said = run(validate_audit_data.main, [path])
                self.assertEqual(code, 2, said)
                self.assertNotIn("Traceback", said)
                self.assertIn(name, said)
        code, said = run(validate_audit_data.main, [self.tmp])
        self.assertEqual(code, 2, said)

    def test_a_byte_order_mark_is_fine(self):
        with open(os.path.join(FIXTURES, "sample-audit-data.json"), "rb") as fh:
            path = self.write("bom.json", b"\xef\xbb\xbf" + fh.read())
        self.assertEqual(run(validate_audit_data.main, [path])[0], 0)


class WrongTypesEverywhere(unittest.TestCase):

    VALUES = [None, True, 3.5, -1, "", "x", "<b>", [], ["x"], [None], [{}], {}, {"a": 1}]

    @classmethod
    def places(cls, node, path=()):
        yield path
        items = node.items() if isinstance(node, dict) else \
            enumerate(node) if isinstance(node, list) else ()
        for key, child in items:
            yield from cls.places(child, path + (key,))

    def test_validate_never_raises(self):
        base = load("sample-audit-data.json")
        self.assertEqual(geo_data.validate(base), [])
        tried = refused = 0
        for path in list(self.places(base)):
            for value in self.VALUES:
                data = copy.deepcopy(base)
                if not path:
                    data = value
                else:
                    node = data
                    for key in path[:-1]:
                        node = node[key]
                    node[path[-1]] = value
                problems = geo_data.validate(data)      # must not raise
                self.assertTrue(all(isinstance(p, str) and "\n" not in p for p in problems))
                tried += 1
                refused += bool(problems)
        self.assertGreater(tried, 1000)
        self.assertGreater(refused, tried // 2)


if __name__ == "__main__":
    unittest.main()
