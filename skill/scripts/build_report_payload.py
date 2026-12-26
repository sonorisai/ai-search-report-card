#!/usr/bin/env python3
"""
Make the input for the PDF report card from an audit record.

    python3 build_report_payload.py REPORT-CARD-DATA.json -o report-card-input.json

The record is checked first; nothing is written if it has problems. Without -o the
result is report-card-input.json beside the record.
Exit code: 0 done, 1 the record has problems, 2 a file could not be read or written.
"""

import argparse
import os
import re
import sys
import unicodedata
import urllib.parse

import geo_data

SCORE_STATEMENTS = (
    "As it stands, the site gives AI search engines little they can read, check and quote.",
    "The site gives AI search engines some of what they need to read, check and quote it.",
    "The site gives AI search engines most of what they need to read, check and quote it.",
)
METHOD_STATEMENT = (
    "each scored 0-100 by an AI assistant from what the audit found, so the scores are estimates")
PLATFORMS_STATEMENT = (
    "These scores estimate how ready your site is to be cited by each AI search platform. "
    "They are not a count of real citations. "
    "A score below 40 points to significant barriers on that platform.")
CRAWLERS_STATEMENT = (
    "Blocking AI crawlers prevents AI platforms from citing your content. "
    "The table below shows what your site's rules, and any test requests made, say about each one. "
    "What a firewall does with the real crawlers cannot be seen from outside.")
# How each severity is printed, worst first.
SEVERITY_WORDS = {"critical": "CRITICAL", "high": "WARNING", "medium": "NOTE", "low": "MINOR",
                  "pass": "PASS"}
EVIDENCE_WORDS = {"measured": "Measured", "search-based": "Search-based",
                  "assumed": "Assumed, not checked", "could-not-verify": "Could not verify"}

_TAG = re.compile(r"<(/?)(b|i|u|br)\s*(/?)>", re.I)


# Letters that do not come apart into a plain letter and an accent.
_PLAIN = str.maketrans({
    "\u0142": "l", "\u0141": "L", "\u0131": "i", "\u0111": "d", "\u0110": "D", "\u0127": "h",
    "\u2010": "-", "\u2011": "-", "\u2212": "-", "\u2192": "->", "\u2190": "<-",
    "\u2265": ">=", "\u2264": "<=", "\u2248": "~", "\u202f": " ", "\u2009": " ",
    "\u2713": "yes", "\u2714": "yes", "\u2717": "no"})
_ALWAYS_FINE = set("\u2010\u2011\u2212\u2192\u2190\u2265\u2264\u2248\u202f\u2009")


def _has(letter):
    try:
        letter.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def for_pdf(text):
    """The text in letters the PDF can print: the nearest plain letter, else "?"."""
    out = []
    for letter in unicodedata.normalize("NFC", text):
        if not _has(letter):
            letter = letter.translate(_PLAIN)
            if not all(map(_has, letter)):
                letter = "".join(c for c in unicodedata.normalize("NFKD", letter)
                                 if not unicodedata.combining(c))
                letter = "".join(c if _has(c) else "?" for c in letter.translate(_PLAIN))
        out.append(letter)
    return "".join(out)


def lost_letters(data):
    """The letters in this record that the PDF prints differently, in order, at most 30."""
    seen = {}
    texts = [data["audit"]["brand_name"]] + [text for _, text, _ in geo_data.written_texts(data)]
    for text in texts:
        for letter in unicodedata.normalize("NFC", text):
            if not _has(letter) and letter not in _ALWAYS_FINE and letter.isprintable():
                seen.setdefault(letter)
    return list(seen)[:30]


def _name_for_pdf(audit):
    """The business name, or the site's address when most of its letters would be lost."""
    name = for_pdf(geo_data.one_line(audit["brand_name"]))
    kept = [c for c in name if c.isalnum()]
    return name if len(kept) > name.count("?") else geo_data.site_host(audit["url"]) or audit["url"]


def printable(text):
    """Text the PDF will print as it is written.

    The PDF reads its text as simple markup. A finding that mentions <title>
    would lose the word or stop the report, so such marks are turned into plain
    characters. Well-formed <b>, <i>, <u> and <br/> are kept.
    """
    text = for_pdf("\n".join(geo_data.clean_lines(text)))
    text = re.sub(r"&(?!(?:amp|lt|gt|quot|nbsp|#39);)(?=[A-Za-z#])", "&amp;", text)

    open_tags, well_formed = [], True
    for closing, name, _ in _TAG.findall(text):
        name = name.lower()
        if name == "br":
            continue
        if not closing:
            open_tags.append(name)
        elif not open_tags or open_tags.pop() != name:
            well_formed = False
    keep = well_formed and not open_tags

    def less_than(match):
        tag = _TAG.match(text, match.start())
        if tag and keep:
            is_break = tag.group(2).lower() == "br"
            if is_break == bool(tag.group(3)) and not (is_break and tag.group(1)):
                return "<"
        return "&lt;"
    return re.sub(r"<(?=[A-Za-z/!?])", less_than, text)


def ordered_findings(data):
    """Every finding as both reports print it: worst first, then in the order written."""
    findings = [geo_data.resolve_finding(finding) for finding in data["findings"]]
    for finding in findings:
        # A standard title states the problem as a fact. Say so when nobody could confirm it.
        if geo_data.is_listed(finding) and finding["evidence_label"] == "could-not-verify":
            finding["title"] = "Not confirmed: " + finding["title"]
    return sorted(findings, key=lambda finding: geo_data.SEVERITIES.index(finding["severity"]))


def build_payload(data):
    """The renderer's input for data that has already been checked."""
    audit, scores = data["audit"], data["scores"]
    findings = ordered_findings(data)
    return {
        "brand_name": _name_for_pdf(audit),
        "url": for_pdf(audit["url"]),
        "date": audit["date"],
        "geo_score": scores["overall"],
        "scores": {key: scores["categories"][key] for key in geo_data.CATEGORY_WEIGHTS},
        "platforms": {name: scores["platforms"][key]
                      for key, name in geo_data.PLATFORM_NAMES.items()},
        "crawler_access": {
            printable(geo_data.one_line(name)): {
                "platform": printable(geo_data.one_line(row["platform"])),
                "status": row["status"],
                "evidence": EVIDENCE_WORDS[row["evidence_label"]]}
            for name, row in data["crawler_access"].items()},
        "findings": [{
            "severity": finding["severity"],
            "evidence_label": EVIDENCE_WORDS[finding["evidence_label"]],
            "title": printable(geo_data.one_line(finding["title"])),
            "description": printable(finding["description"]),
            "why_it_matters": printable(finding["why_it_matters"]),
            "evidence": printable(finding["evidence"]),
        } for finding in findings],
        "executive_summary": printable(data["executive_summary"]),
        "evidence_statement": geo_data.evidence_statement(findings, audit["date"], audit["url"]),
        "score_statement": SCORE_STATEMENTS[(scores["overall"] >= 50) + (scores["overall"] >= 70)],
        "platforms_statement": PLATFORMS_STATEMENT,
        "crawlers_statement": CRAWLERS_STATEMENT,
        "method_statement": METHOD_STATEMENT,
        "scope_statement": printable(geo_data.scope_statement(audit, data["not_measured"])),
    }


def report_name(audit):
    """The PDF's file name: the business that was audited, never whoever made the report.
    Plain letters only, so that every computer and terminal can show and use it. A name with none
    of them gives way to the website's address."""
    def plain(text):
        text = unicodedata.normalize("NFKD", text.replace("/", "").replace("'", ""))
        text = text.encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^A-Za-z0-9]+", "-", text)[:60].strip("-")
    host = urllib.parse.urlsplit(audit["url"]).hostname or ""
    name = plain(audit["brand_name"])
    if not re.search("[A-Za-z]", name):
        name = plain(host) or name
    return "AI-Search-Report-Card-%s-%s.pdf" % (name or "site", audit["date"])


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Make the PDF report card's input.")
    parser.add_argument("data", help="the audit record")
    parser.add_argument("-o", "--output", metavar="FILE",
                        help="where to write (default: %s beside the record)" % geo_data.INPUT_FILE)
    args = parser.parse_args(argv)
    output = args.output or os.path.join(os.path.dirname(os.path.abspath(args.data)),
                                         geo_data.INPUT_FILE)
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
        payload = geo_data.stamp_payload(build_payload(data), data, os.path.basename(args.data))
        geo_data.write_text(output, geo_data.to_json(payload))
    except geo_data.DataFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    print("Wrote %s: %d findings, score %d." % (output, len(data["findings"]),
                                                data["scores"]["overall"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
