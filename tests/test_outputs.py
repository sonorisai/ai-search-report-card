"""From one record to the PDF and REPORT-CARD.md: make_report.py and what it uses."""

import contextlib
import copy
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pymupdf  # noqa: E402

import build_report_md  # noqa: E402
import build_report_payload  # noqa: E402
import generate_geo_report  # noqa: E402
import geo_data  # noqa: E402
import make_report  # noqa: E402

SAMPLE = "sample-audit-data.json"
REALISTIC = "realistic-audit-data.json"


def load(name):
    return json.loads((HERE / "fixtures" / name).read_text(encoding="utf-8"))


def flat(text):
    return " ".join(text.split())


class Base(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="report card test ")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.record = self.folder / "REPORT-CARD-DATA.json"

    def run_main(self, main, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main([str(a) for a in argv])
        return code, out.getvalue()

    def make(self, data):
        self.record.write_text(json.dumps(data), encoding="utf-8")
        return self.run_main(make_report.main, self.record)

    def pdf(self):
        found = list(self.folder.glob("*.pdf"))
        self.assertEqual(len(found), 1, found)
        with pymupdf.open(found[0]) as document:
            return [flat(page.get_text()) for page in document]

    def md(self):
        return (self.folder / "REPORT-CARD.md").read_text(encoding="utf-8")

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())


class WholeReport(Base):

    def test_both_reports_hold_every_finding_in_the_same_order(self):
        for name in (SAMPLE, REALISTIC):
            data = load(name)
            code, said = self.make(data)
            self.assertEqual(code, 0, said)
            text, md = flat(" ".join(self.pdf())), flat(self.md().replace("\\", ""))
            whole, text = text, text[text.index("Problems Found"):]    # the summary page lists some titles too
            md = md[md.index("## Problems found"):]
            findings = build_report_payload.ordered_findings(data)
            self.assertGreaterEqual(len(findings), 5)
            for report in (text, md):
                at = [report.index(flat(f["title"])) for f in findings]
                self.assertEqual(at, sorted(at))
                for f in findings:
                    for key in ("description", "why_it_matters"):
                        self.assertIn(flat(f[key]).replace("`", ""), report.replace("`", ""))
            for f in findings:
                word = build_report_payload.SEVERITY_WORDS[f["severity"]]
                self.assertIn("### %s: %s" % (word, flat(f["title"])), md)
                self.assertIn("%s \u00b7 %s %s" % (
                    word, build_report_payload.EVIDENCE_WORDS[f["evidence_label"]],
                    flat(f["title"])), text)
            for score in list(data["scores"]["categories"].values()) + [data["scores"]["overall"]]:
                self.assertIn(" %d" % score, whole)
            for path in self.folder.glob("*.pdf"):
                path.unlink()

    def test_pages_and_credit(self):
        self.assertEqual(self.make(load(SAMPLE))[0], 0)
        pages = self.pdf()
        self.assertIn("AI Search Report Card", pages[0])
        for number, title in enumerate(("Executive Summary", "Overall GEO Score", "Problems Found",
                                        "AI Platform Readiness", "AI Crawler Access Status",
                                        "How This Was Made"), 1):
            self.assertTrue(any("0%d %s" % (number, title) in page for page in pages), title)
        for page in pages:
            self.assertIn("AI Search Report Card by Sonoris AI", page)
        for text in (" ".join(pages), self.md()):
            self.assertNotRegex(text, r"(?i)prepared by|recommend|action item")

    def test_what_was_not_confirmed_is_said_so(self):
        data = load(SAMPLE)
        finding = next(f for f in data["findings"] if f["id"] == "SCHEMA-NONE")
        finding["evidence_label"] = "could-not-verify"
        self.assertEqual(self.make(data)[0], 0)
        for report in (flat(" ".join(self.pdf())), self.md()):
            self.assertIn("Not confirmed: No structured data on any page", report)
            self.assertIn("1 could not be verified", flat(report))

    def test_a_record_with_only_passes(self):
        data = load(SAMPLE)
        data["findings"] = [f for f in data["findings"] if f["severity"] == "pass"]
        code, said = self.make(data)
        self.assertEqual(code, 0, said)
        for report in (" ".join(self.pdf()), self.md()):
            self.assertIn("No problems were found in what was checked.", report)

    def test_names_with_marks_print_as_typed(self):
        data = load(SAMPLE)
        data["audit"]["brand_name"] = "R&D Caf\u00e9"
        data["audit"]["url"] = "https://www.example.com/?a=1&b=2"
        finding = next(f for f in data["findings"] if f["id"].startswith("CUSTOM-CONTENT"))
        finding["title"] = "No <title> tag"
        code, said = self.make(data)
        self.assertEqual(code, 0, said)
        text = flat(" ".join(self.pdf()))
        self.assertIn("places R&D Caf\u00e9 in", text)
        self.assertIn("https://www.example.com/?a=1&b=2", text)
        self.assertIn("No <title> tag", text)

    def test_a_long_report_and_a_long_name(self):
        data = load(REALISTIC)
        data["audit"]["brand_name"] = "The Very Long and Winding Family Name Bakery of North Dallas " * 2
        for number in range(40):
            data["findings"].append({
                "id": "CUSTOM-TECH-NUMBER-%d" % number, "title": "Finding number %d is here" % number,
                "severity": "medium", "category": "technical", "evidence_label": "measured",
                "description": "Words on one page. " * 12, "evidence": "Counted on one page.",
                "pages": [], "why_it_matters": "Readers see it."})
        code, said = self.make(data)
        self.assertEqual(code, 0, said)
        text = " ".join(self.pdf())
        for number in range(40):
            self.assertIn("Finding number %d is here" % number, text)


    def test_a_long_quotation_from_the_site_is_not_taken_for_advice(self):
        data = load(SAMPLE)
        finding = next(f for f in data["findings"] if f["id"].startswith("CUSTOM-CONTENT"))
        finding["evidence"] = (
            'The product page says "Recommended by 9 out of 10 dentists in our 2023 customer survey '
            'of more than 400 clinics across the region". A link is named \'Next steps for new patients '
            'and their families who visit the clinic for the first time and want to know more\'.')
        code, said = self.make(data)
        self.assertEqual(code, 0, said)

    def test_a_quotation_that_runs_over_a_page_break(self):
        crossed = 0
        for words in range(560, 760, 25):
            data = load(SAMPLE)
            data["executive_summary"] = "word " * words + (
                'ends here. The page says "Recommended by 9 out of 10 dentists in our 2023 customer '
                'survey of more than 400 clinics across the region, with many more to follow from the '
                'clinics that answered late and from those that were visited in person".')
            code, said = self.make(data)
            self.assertEqual(code, 0, said)
            pages = self.pdf()
            crossed += any("says" in a and "in person" not in a and "in person" in b
                           for a, b in zip(pages, pages[1:]))
        self.assertGreater(crossed, 0, "no quotation crossed a page")

    def test_long_crawler_names(self):
        data = load(SAMPLE)
        row = data["crawler_access"]["GPTBot"]
        names = ("cohere-training-data-crawler", "Perplexity-User (on demand)", "x" * 60,
                 "Meta-ExternalAgent / FacebookBot")
        data["crawler_access"] = {name: dict(row) for name in names}
        code, said = self.make(data)
        self.assertEqual(code, 0, said)
        text = "".join(" ".join(self.pdf()).split())
        for name in names:
            self.assertIn("".join(name.split()), text)

    def test_letters_the_pdf_cannot_print(self):
        for name, shown in (("\u017babka Krak\u00f3w", "Zabka Krak\u00f3w"), ("\u015ei\u015fli \u0130\u0131", "Sisli Ii"),
                            ("\u5bff\u53f8\u5c4b", "example.com"), ("Caf\u00e9", "Caf\u00e9")):
            data = load(SAMPLE)
            data["audit"]["brand_name"] = name
            code, said = self.make(data)
            self.assertEqual(code, 0, said)
            self.assertIn("places %s in" % shown, flat(" ".join(self.pdf())))
            self.assertIn("Report Card: %s\n" % name, self.md())
            self.assertEqual("NOTE for the user" in said, name != "Caf\u00e9", said)
            next(self.folder.glob("*.pdf")).unlink()

    def test_no_page_with_a_line_or_two(self):
        for extra in range(0, 12):
            data = load(SAMPLE)
            data["not_measured"] = ["one more thing that was not looked at, number %d" % n
                                    for n in range(extra)]
            self.assertEqual(self.make(data)[0], 0)
            self.assertGreater(len(self.pdf()[-1]), 500, extra)


class Refusals(Base):

    def test_a_record_with_problems_makes_nothing(self):
        data = load(SAMPLE)
        data["executive_summary"] = "The owner should add a sitemap."
        code, said = self.make(data)
        self.assertEqual(code, 1)
        self.assertIn('"should" reads as an obligation', said)
        self.assertEqual(self.names(), ["REPORT-CARD-DATA.json"])

    def test_a_report_with_advice_in_it_is_deleted(self):
        # The checker is switched off here to show that the last look works by itself.
        data = load(SAMPLE)
        data["executive_summary"] = "Recommended fixes and quick wins follow in the roadmap. " * 3
        keep, geo_data._Checker.wording = geo_data._Checker.wording, lambda self, data: 0
        try:
            code, said = self.make(data)
        finally:
            geo_data._Checker.wording = keep
        self.assertEqual(code, 1, said)
        self.assertIn("would hold advice", said)
        self.assertEqual(self.names(), ["REPORT-CARD-DATA.json"])

    def render(self, payload):
        path = self.folder / "report-card-input.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return self.run_main(generate_geo_report.main, path, self.folder / "x.pdf")

    def payload(self):
        self.record.write_text(json.dumps(load(SAMPLE)), encoding="utf-8")
        self.assertEqual(self.run_main(build_report_payload.main, self.record)[0], 0)
        return json.loads((self.folder / "report-card-input.json").read_text(encoding="utf-8"))

    def test_the_pdf_is_only_drawn_from_a_checked_record(self):
        good = self.payload()
        self.assertEqual(self.render(good)[0], 0)
        (self.folder / "x.pdf").unlink()
        changed = copy.deepcopy(good)
        changed["findings"][0]["description"] = "Add a sitemap."
        unstamped = {k: v for k, v in good.items() if k != "built_from"}
        self.assertLess(len(unstamped), len(good), "no stamp was found to take away")
        for name, payload in (("changed", changed), ("unstamped", unstamped), ("list", [1])):
            with self.subTest(name):
                code, said = self.render(payload)
                self.assertEqual(code, 2, said)
                self.assertEqual(said.count("ERROR"), 1, said)
                self.assertFalse((self.folder / "x.pdf").exists())

    def test_a_record_changed_afterwards_is_noticed(self):
        good = self.payload()
        data = load(SAMPLE)
        data["findings"][0]["description"] = "Something else was found."
        self.record.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.render(good)[0], 2)

    def test_unreadable_files(self):
        for content in ("", "{", "[1]"):
            self.record.write_text(content, encoding="utf-8")
            code, said = self.run_main(make_report.main, self.record)
            self.assertIn(code, (1, 2))
            self.assertNotIn("Traceback", said)
        self.assertEqual(self.run_main(make_report.main, self.folder / "none.json")[0], 2)

    def test_the_record_is_never_overwritten(self):
        self.record.write_text(json.dumps(load(SAMPLE)), encoding="utf-8")
        before = self.record.read_bytes()
        for main in (build_report_payload.main, build_report_md.main):
            self.assertEqual(self.run_main(main, self.record, "-o", self.record)[0], 2)
        self.assertEqual(self.record.read_bytes(), before)


class FilesInUse(Base):
    """A PDF that is open in another program must not lead to half a report."""

    def lock(self, name):
        """Make one file refuse to move, as Windows does while a viewer holds it."""
        real = make_report.os.replace

        def replace(old, new):
            here = [Path(p).name for p in (old, new) if Path(p).parent == self.folder]
            if name in here and not self.unlocked:
                raise PermissionError(32, "in use", str(old))
            return real(old, new)
        self.unlocked = False
        patch = mock.patch.object(make_report.os, "replace", replace)
        patch.start()
        self.addCleanup(patch.stop)

    def contents(self):
        return {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}

    def test_either_report_locked(self):
        for name in ("AI-Search-Report-Card-Harbor-Lane-Bakery-2026-01-15.pdf", "REPORT-CARD.md"):
            self.assertEqual(self.make(load(SAMPLE))[0], 0)
            data = load(SAMPLE)
            data["executive_summary"] = "A different summary of the same site."
            self.record.write_text(json.dumps(data), encoding="utf-8")
            before = self.contents()
            self.lock(name)
            code, said = self.run_main(make_report.main, self.record)
            self.assertEqual(code, 2, said)
            self.assertIn("%s is open in another program" % name, said)
            self.assertEqual(self.contents(), before)
            code, said = self.run_main(make_report.main, "--put-aside", self.record)
            self.assertEqual(code, 2, said)
            self.assertEqual(self.contents(), before)
            self.unlocked = True
            code, said = self.run_main(make_report.main, self.record)
            self.assertEqual(code, 0, said)
            self.assertIn("A different summary", self.md())
            mock.patch.stopall()


class PutAside(Base):

    def test_earlier_files_move_and_nothing_is_overwritten(self):
        history = self.folder / "report-card-history"
        (self.folder / "my-notes.md").write_text("mine", encoding="utf-8")
        for run in (1, 2):
            self.assertEqual(self.make(load(SAMPLE))[0], 0)
            code, said = self.run_main(make_report.main, "--put-aside", self.record)
            self.assertEqual(code, 0, said)
            self.assertEqual(self.names(), ["my-notes.md", "report-card-history"])
            self.assertEqual(len(list(history.iterdir())), 3 * run)
        self.assertTrue((history / "REPORT-CARD-DATA-2026-01-15.json").is_file())
        self.assertTrue((history / "REPORT-CARD-DATA-2026-01-15-2.json").is_file())

    def test_an_empty_folder(self):
        code, said = self.run_main(make_report.main, "--put-aside", self.record)
        self.assertEqual((code, said.strip()), (0, "No earlier report card here."))
        self.assertEqual(self.names(), [])


class WebsiteText(Base):

    def test_text_from_a_page_cannot_make_headings_links_or_code(self):
        nasty = ['"# Big"', '"[x](http://evil.example)"', '"<img src=x>"', '"```"', '"| a | b |"']
        data = load(SAMPLE)
        finding = next(f for f in data["findings"] if f["id"].startswith("CUSTOM-CONTENT"))
        finding["description"] = "The page says %s." % " and ".join(nasty)
        finding["pages"] = ["https://www.example.com/`](http://evil.example)"]
        code, said = self.make(data)
        self.assertEqual(code, 0, said)
        md = self.md()
        self.assertNotRegex(md, r"(?<!\\)\[x")
        self.assertNotRegex(md, r"(?<!\\)<img")
        self.assertNotIn("```", md)
        headings = re.findall(r"^#+ .*$", md, re.M)
        self.assertEqual(len([h for h in headings if h.startswith("### ")]), len(data["findings"]))

    def test_a_line_that_starts_with_a_mark(self):
        for text in ("# x", "- x", "1. x", "+ x"):
            self.assertRegex(build_report_md.plain(text), r"^(\\|1\\?)")


class Names(unittest.TestCase):

    def test_the_pdf_name_works_on_every_computer(self):
        for brand, expected in (("\u017babka", "Zabka"), ("Caf\u00e9 / Bar", "Cafe-Bar"),
                                ("\u5bff\u53f8\u5c4b", "www-example-com"), ("!!!", "www-example-com"),
                                ("..\\..\\evil", "evil"), ("x" * 300, "x" * 60)):
            name = build_report_payload.report_name(
                {"brand_name": brand, "url": "https://www.example.com/", "date": "2026-01-15"})
            self.assertEqual(name, "AI-Search-Report-Card-%s-2026-01-15.pdf" % expected)

    def test_text_that_looks_like_code_prints_as_text(self):
        p = build_report_payload.printable
        self.assertEqual(p("no <title> tag"), "no &lt;title> tag")
        self.assertEqual(p("AT&T"), "AT&amp;T")
        self.assertEqual(p("<b>Bold</b> and<br/>more"), "<b>Bold</b> and<br/>more")
        self.assertEqual(p("a <b> tag"), "a &lt;b> tag")


class RealCommand(Base):

    def test_from_a_shell(self):
        self.record.write_text(json.dumps(load(SAMPLE)), encoding="utf-8")
        done = subprocess.run([sys.executable, str(SCRIPTS / "make_report.py"), "REPORT-CARD-DATA.json"],
                              cwd=self.folder, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The report card is ready", done.stdout)
        self.assertEqual(self.names(), [
            "AI-Search-Report-Card-Harbor-Lane-Bakery-2026-01-15.pdf", "REPORT-CARD-DATA.json",
            "REPORT-CARD.md"])


if __name__ == "__main__":
    unittest.main()
