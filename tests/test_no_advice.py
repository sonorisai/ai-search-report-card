"""The report card says what was found and never what to do about it.

Three layers are tested: the wording checker, the data format (no field can hold
advice) and the finished files. Each check is also shown something it must refuse.
"""

import copy
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.normpath(os.path.join(HERE, "..", "skill"))
SCRIPTS = os.path.join(SKILL, "scripts")
sys.path.insert(0, SCRIPTS)

import advice_check  # noqa: E402
import geo_data  # noqa: E402

# Sentences of the kind assistants really wrote in audits: (rule, text).
REFUSED = [
    ("R1", "Making the page readable without JavaScript is the first fix."),
    ("R1", "Our recommendation is a sitemap."),
    ("R1", "Quick wins are listed first."),
    ("R1", "We recommend a sitemap."),
    ("R2", "Unknown paths should return 404."),
    ("R2", "The owner must decide which wording is right."),
    ("R2", "The page needs a named client and one measured result."),
    ("R2", "Owner to confirm both are set up."),
    ("R3", "Add an About page naming the team."),
    ("R3", "Publish the core text and links in the first response."),
    ("R3", "The answers are hidden. Clarify when the setup fee applies."),
    ("R3", "Back claims with a named case study."),
    ("R3", "Link the organization to its phone number."),
    ("R3", "There is no sitemap; add one."),
    ("R3", "Check the public site's headers before acting."),
    ("R4", "Pre-rendering the page would solve this."),
    ("R4", "A real-name owner profile would strengthen trust."),
    ("R4", "Serving that content in the first HTML is what matters most and makes it quotable."),
    ("R4", "This is solved by adding a canonical tag."),
    # Softer ways to say the same.
    ("R1", "It would be good to have a sitemap."),
    ("R1", "A sitemap is missing and is worth creating."),
    ("R1", "The best way forward is server-side rendering."),
    ("R1", "The cure is a canonical tag on every page."),
    ("R1", "Ideally each service has its own page."),
    ("R1", "Priority 1: structured data. Priority 2: a sitemap."),
    ("R2", "The site could add FAQ schema to its service pages."),
    ("R2", "You may want to publish an About page."),
    ("R3", "Please update the copyright year in the footer."),
    ("R3", "Try a 40-60 word answer under each heading."),
    ("R4", "Profile links are the standard way to close this gap."),
    ("R4", "This can be corrected in the settings of the site builder."),
    ("R4", "Switching to server-side rendering removes the problem."),
]

REFUSED_TITLES = ["Check robots.txt line 4", "Allow GPTBot", "Homepage title tag: change to under 60 characters"]
ACCEPTED_TITLES = ["Check mark icons have no alt text", "Update log ends in 2019",
                   "Contact page has no phone number", "Update dates are missing", "Check boxes have no labels",
                   "Contact form has no labels: 3 fields", "Pages share one title and description"]

# Findings that must get through, among them the ones that look a little like advice.
ACCEPTED = [
    "GET /sitemap.xml returned 200 with Content-Type text/html.",
    "Link previews and snippets work.",
    "Separate pages for each service exist and answer common questions.",
    "Buyers need a comparison they can check.",
    "AI crawlers need the text in the first HTML to read it.",
    "Assistants cannot recommend a business they cannot identify.",
    "The page offers a fixed price of $90.",
    'The homepage says "You should call us today".',
    "The robots.txt file contains `Allow: /` for every crawler.",
    "An assistant asked about the business will likely resolve to another company.",
    "None of the 6 pages names a canonical address.",
    "Support pages have no author.",
    "Contact details are the same on every page.",
    "Without profile links an assistant cannot confirm this is the same business.",
    "The audit does not know which address is right.",
    "Add to cart buttons render only after JavaScript runs.",
    "The page needs JavaScript to show any text.",
    "The 2019 redesign is the only change the About page mentions.",
    "The next step in the checkout cannot be reached without JavaScript.",
    "A visitor can add three products before the total appears.",
    "The question is in an H2 and the answer is in an image with no alt text.",
    "The site may use a bot challenge that stops AI crawlers; the request returned 403.",
    "There is no way to close the popup that covers the homepage text.",
    "Trying /sitemap.xml gives a 404 page with status 200.",
    "Step 2 is missing from the HowTo markup on the recipe page.",
]


def load(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as fh:
        return json.load(fh)


class Wording(unittest.TestCase):

    def test_advice_is_refused_by_the_rule_meant_for_it(self):
        for rule, text in REFUSED:
            with self.subTest(text):
                self.assertIn(rule, [found for found, _ in advice_check.hits(text)])

    def test_findings_get_through(self):
        for text in ACCEPTED:
            with self.subTest(text):
                self.assertEqual(advice_check.hits(text), [])

    def test_titles(self):
        for text in REFUSED_TITLES:
            self.assertTrue(advice_check.hits(text, "label"), text)
        for text in ACCEPTED_TITLES:
            self.assertEqual(advice_check.hits(text, "label"), [], text)

    def test_quotation_marks_only_cover_what_is_inside_them(self):
        self.assertTrue(advice_check.hits('The page says "call us". Add a phone number.'))

    def test_a_business_name_is_not_advice(self):
        text = "Fix Auto Dallas has no opening hours on its homepage."
        self.assertTrue(advice_check.hits(text))
        self.assertEqual(advice_check.hits(text, names=("Fix Auto Dallas",)), [])


class Record(unittest.TestCase):
    """Advice is refused in every text of the record. The business name is taken as it is."""

    ADVICE = "The owner should add a sitemap."

    def places(self, data):
        yield "executive_summary", data, "executive_summary"
        yield "not_measured", data["not_measured"], 0
        yield "platform evidence", data["audit"]["site_platform"], "evidence"
        for i, finding in enumerate(data["findings"]):
            for key in ("title", "description", "evidence", "why_it_matters"):
                if key in finding:
                    yield "finding %d %s" % (i, key), finding, key

    def test_every_text(self):
        count = len(list(self.places(load("sample-audit-data.json"))))
        self.assertGreater(count, 12)
        for number in range(count):
            data = load("sample-audit-data.json")
            where, holder, key = list(self.places(data))[number]
            holder[key] = self.ADVICE
            with self.subTest(where):
                problems = geo_data.validate(data)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("(R2)", problems[0])

    def test_no_field_for_advice_is_accepted(self):
        for key in ("fix", "fixes", "recommendation", "steps", "_note", "next_step", "how_to"):
            for place in (lambda d: d, lambda d: d["findings"][0], lambda d: d["audit"],
                          lambda d: d["scores"], lambda d: d["crawler_access"]["GPTBot"]):
                data = load("sample-audit-data.json")
                place(data)[key] = "x"
                problems = geo_data.validate(data)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(key, problems[0])

    def test_a_listed_finding_cannot_bring_its_own_title(self):
        data = load("sample-audit-data.json")
        listed = next(f for f in data["findings"] if geo_data.is_listed(f)
                      and f["severity"] != "pass")
        for key in ("title", "why_it_matters"):
            changed = copy.deepcopy(data)
            next(f for f in changed["findings"] if f["id"] == listed["id"])[key] = "My own words."
            self.assertIn(key, " ".join(geo_data.validate(changed)))


class FinishedFiles(unittest.TestCase):

    def test_headings_of_advice_are_found(self):
        for text in ("Action Items", "Quick\nWins", "Recommendation", "Recommended Fixes",
                     "30-day roadmap", "Next steps", "How to fix it", "Fixes"):
            self.assertTrue(advice_check.scan_output("Problems Found\n" + text), text)
        self.assertEqual(advice_check.scan_output("Problems Found\nWhat Is Working"), [])


class ShippedTexts(unittest.TestCase):

    def test_the_standard_findings_hold_no_advice(self):
        with open(os.path.join(SCRIPTS, "finding_catalog.json"), encoding="utf-8") as fh:
            entries = json.load(fh)["findings"]
        self.assertEqual(len(entries), 29)
        for entry in entries:
            self.assertEqual(set(entry), {"id", "category", "default_title", "why_it_matters"})
            for key in ("default_title", "why_it_matters"):
                self.assertEqual(advice_check.hits(entry[key]), [], entry["id"])

    def test_the_scripts_print_no_heading_of_advice(self):
        read = 0
        for name in ("generate_geo_report.py", "build_report_md.py", "build_report_payload.py"):
            with open(os.path.join(SCRIPTS, name), encoding="utf-8") as fh:
                text = fh.read()
            read += len(text)
            self.assertNotRegex(text, r"(?i)recommend|action item|quick.?win|roadmap|next step")
        self.assertGreater(read, 20000)

    def test_the_helpers_hold_no_section_on_advice(self):
        folder = os.path.join(SKILL, "helpers")
        names = sorted(os.listdir(folder))
        self.assertEqual(len(names), 5)
        for name in names:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertFalse(text.startswith("---"), "%s must not start itself" % name)
            for heading in re.findall(r"^#+ .*$", text, re.M):
                self.assertNotRegex(heading, r"(?i)recommend|action (?:item|plan)|\bfix|improve|how to|template")


if __name__ == "__main__":
    unittest.main()
