#!/usr/bin/env python3
"""
Make REPORT-CARD.md, the written report card, from an audit record.

    python3 build_report_md.py REPORT-CARD-DATA.json -o REPORT-CARD.md

It holds the same findings in the same order as the PDF, with the evidence and the
page addresses. The record is checked first; nothing is written if it has problems.
Exit code: 0 done, 1 the record has problems, 2 a file could not be read or written.
"""

import argparse
import os
import re
import sys

import build_report_payload
import geo_data

REPORT_FILE = "REPORT-CARD.md"
CREDIT = "Made with AI Search Report Card by Sonoris AI."
_KEPT_TAG = re.compile(r"</?(?:b|i|u)\s*>|<br\s*/?>", re.I)


def plain(text):
    """One line of text that Markdown shows as it is written."""
    text = _KEPT_TAG.sub(" ", geo_data.one_line(text))
    text = re.sub(r"([\\`*_\[\]<>|])", r"\\\1", " ".join(text.split()))
    return re.sub(r"^([#+-]|\d+[.)])", r"\\\1", text)


def address(url):
    """A page address, shown as text so that nothing in it can turn into a link."""
    return "`%s`" % geo_data.one_line(url).replace("`", "%60")


def _table(head, rows):
    return (["| %s |" % " | ".join(head), "|%s" % ("---|" * len(head))]
            + ["| %s |" % " | ".join(row) for row in rows])


def build_report(data):
    """The text of the report for data that has already been checked."""
    audit, scores = data["audit"], data["scores"]
    findings = build_report_payload.ordered_findings(data)
    problems = [finding for finding in findings if finding["severity"] != "pass"]
    passes = [finding for finding in findings if finding["severity"] == "pass"]
    evidence_words = build_report_payload.EVIDENCE_WORDS

    lines = [
        "# AI Search Report Card: %s" % plain(audit["brand_name"]), "",
        "**Website:** %s  " % address(audit["url"]),
        "**Date:** %s  " % geo_data.long_date(audit["date"]),
        "**Type of business:** %s  " % plain(audit["business_type"]),
        "**Pages read:** %d" % audit["pages_analyzed"], "",
        "## GEO Score: %d/100" % scores["overall"], "",
        plain(data["executive_summary"]), "",
    ]
    lines += _table(("Category", "Score", "Share of the total"), [
        (geo_data.CATEGORY_NAMES[key], "%d/100" % scores["categories"][key], "%d%%" % weight)
        for key, weight in geo_data.CATEGORY_WEIGHTS.items()])
    lines += ["", "## Problems found", ""]
    if not problems:
        lines += ["No problems were found in what was checked.", ""]
    for finding in problems:
        lines += _finding(finding, evidence_words)
    if passes:
        lines += ["## What is working", ""]
        for finding in passes:
            lines += _finding(finding, evidence_words)
    lines += ["## AI platforms", "", build_report_payload.PLATFORMS_STATEMENT, ""]
    lines += _table(("Platform", "Score"), [
        (name, "%d/100" % scores["platforms"][key])
        for key, name in geo_data.PLATFORM_NAMES.items()])
    lines += ["", "## AI crawlers", "", build_report_payload.CRAWLERS_STATEMENT, ""]
    lines += _table(("Crawler", "Platform", "Status", "Evidence"), [
        (plain(name), plain(row["platform"]), row["status"], evidence_words[row["evidence_label"]])
        for name, row in data["crawler_access"].items()])
    lines += ["", "## How this was made", "",
              plain(geo_data.evidence_statement(findings, audit["date"], audit["url"])), "",
              plain(geo_data.scope_statement(audit, data["not_measured"])), "",
              "The six category scores are %s." % build_report_payload.METHOD_STATEMENT.replace(
                  "each scored 0-100", "each given from 0 to 100"), "",
              "---", "", CREDIT, ""]
    return "\n".join(lines)


def _finding(finding, evidence_words):
    word = build_report_payload.SEVERITY_WORDS[finding["severity"]]
    lines = ["### %s: %s" % (word, plain(finding["title"])), "",
             plain(finding["description"]), "",
             "**Why it matters:** %s" % plain(finding["why_it_matters"]), "",
             "**Evidence (%s):** %s" % (evidence_words[finding["evidence_label"]].lower(),
                                        plain(finding["evidence"])), ""]
    if finding["pages"]:
        lines += ["**Seen at:** %s" % ", ".join(address(page) for page in finding["pages"]), ""]
    return lines


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Make the written report card.")
    parser.add_argument("data", help="the audit record")
    parser.add_argument("-o", "--output", metavar="FILE",
                        help="where to write (default: %s beside the record)" % REPORT_FILE)
    args = parser.parse_args(argv)
    output = args.output or os.path.join(os.path.dirname(os.path.abspath(args.data)), REPORT_FILE)
    if geo_data.same_file(output, args.data):
        print("ERROR: %s is the audit record. Choose another name for the output." % output,
              file=sys.stderr)
        return 2
    try:
        data = geo_data.load_data(args.data)
        problems = geo_data.validate(data)
        if problems:
            geo_data.print_problems(args.data, problems)
            print("Nothing was written.", file=sys.stderr)
            return 1
        geo_data.write_text(output, build_report(data))
    except geo_data.DataFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    print("Wrote %s" % output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
