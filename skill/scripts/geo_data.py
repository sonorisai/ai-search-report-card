#!/usr/bin/env python3
"""
Shared code for the audit data file (REPORT-CARD-DATA.json).

One data file is the record of an audit. The PDF and REPORT-CARD.md are both made
from it by script, so they always agree. This module reads the file, checks it,
takes the wording of known problems from finding_catalog.json, and writes the
sentences that say how the audit was done.

The record holds what was found and nothing else. There is no field for what to do
about it, and advice_check.py refuses such wording in the text fields.

Standard library only. Nothing here goes to the network.
"""

import copy
import datetime
import difflib
import functools
import hashlib
import ipaddress
import json
import os
import re
import sys
import tempfile

import advice_check

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(SCRIPT_DIR, "finding_catalog.json")
SCHEMA_VERSION = "1"
DATA_FILE = "REPORT-CARD-DATA.json"
INPUT_FILE = "report-card-input.json"

# Percent of the overall score. They add up to 100.
CATEGORY_WEIGHTS = {
    "ai_citability": 25,
    "brand_authority": 20,
    "content_eeat": 20,
    "technical": 15,
    "schema": 10,
    "platform_optimization": 10,
}
CATEGORY_NAMES = {
    "ai_citability": "AI citability",
    "brand_authority": "Brand authority",
    "content_eeat": "Content",
    "technical": "Technical",
    "schema": "Structured data",
    "platform_optimization": "Platforms",
}
# Data key -> the name printed in the report, in the report's order.
PLATFORM_NAMES = {
    "google_aio": "Google AI Overviews",
    "chatgpt": "ChatGPT",
    "perplexity": "Perplexity",
    "gemini": "Google Gemini",
    "bing_copilot": "Bing Copilot",
}
SEVERITIES = ("critical", "high", "medium", "low", "pass")
EVIDENCE_LABELS = ("measured", "search-based", "assumed", "could-not-verify")
CRAWLER_STATUSES = ("Allowed", "Partly blocked", "Blocked", "Could not verify")
SITE_PLATFORMS = ("wordpress", "shopify", "wix", "squarespace", "webflow",
                  "site-builder", "custom", "unknown")
MEASUREMENT_MODES = ("raw-html", "rendered", "both")

TOP_KEYS = ("schema_version", "audit", "scores", "crawler_access", "executive_summary",
            "not_measured", "findings")
AUDIT_KEYS = ("url", "brand_name", "date", "business_type", "pages_analyzed",
              "measurement_mode", "fetched_as", "site_platform", "tool")
FINDING_KEYS = ("id", "title", "severity", "category", "evidence_label", "evidence", "pages",
                "why_it_matters", "description")
CRAWLER_KEYS = ("status", "platform", "evidence_label")

ID_PATTERN = re.compile(r"[A-Z][A-Z0-9]*(-[A-Z0-9]+)+")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")


class DataFileError(Exception):
    """The file cannot be read at all. The text is ready to show the user."""


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

_BREAKS = re.compile("\r\n|[\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")
# Characters that are not seen but change or hide what is read: control
# characters, text-direction switches, zero-width marks and tag characters.
_UNSEEN = re.compile("[\x00-\x08\x0e-\x1b\x1f\x7f-\x84\x86-\x9f\u061c\u200b\u200e\u200f"
                     "\u202a-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb"
                     "\U000e0000-\U000e007f\U000e0100-\U000e01ef]")
_HALF_CHARACTER = re.compile("[\ud800-\udfff]")


def clean_lines(text):
    """The text as a list of lines, split at every character that any program
    treats as a line break, with unseen characters taken out."""
    lines = []
    for line in _BREAKS.split(str(text)):
        line = _UNSEEN.sub("", line).replace("\t", "    ")
        lines.append(_HALF_CHARACTER.sub("\ufffd", line))
    return lines


def one_line(text):
    return " ".join(part.strip() for part in clean_lines(text) if part.strip())


def show(value):
    """A value as it is quoted in a message: short, on one line."""
    if isinstance(value, str):
        text = one_line(value)
        return '"%s"' % (text if len(text) <= 80 else text[:77] + "...")
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "a list"
    return one_line(repr(value))[:80]


# ---------------------------------------------------------------------------
# Reading and writing
# ---------------------------------------------------------------------------

def _no_repeated_keys(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise ValueError("the name %s is used twice in the same place" % show(key))
        found[key] = value
    return found


def _no_constants(name):
    raise ValueError("%s is not a number that can be used here" % name)


def read_text(path):
    """The file as text, without a byte order mark. Raises DataFileError."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raise DataFileError("ERROR: %s does not exist." % path)
    except OSError as exc:
        raise DataFileError("ERROR: %s cannot be opened: %s" % (path, exc.strerror or exc))
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DataFileError("ERROR: %s is not saved as UTF-8 text. Save it again as UTF-8." % path)


def load_data(path):
    text = read_text(path)
    try:
        return json.loads(text, object_pairs_hook=_no_repeated_keys,
                          parse_constant=_no_constants)
    except json.JSONDecodeError as exc:
        raise DataFileError("ERROR: %s is not valid JSON: line %d, column %d: %s"
                            % (path, exc.lineno, exc.colno, exc.msg))
    except ValueError as exc:
        raise DataFileError("ERROR: %s cannot be used: %s" % (path, one_line(exc)))
    except RecursionError:
        raise DataFileError("ERROR: %s cannot be used: it is nested too deeply." % path)


def write_text(path, text):
    """Write the whole file or nothing. Raises DataFileError."""
    folder = os.path.dirname(os.path.abspath(path))
    temporary = None
    try:
        handle, temporary = tempfile.mkstemp(prefix=".report-card-", suffix=".tmp", dir=folder)
        with os.fdopen(handle, "wb") as fh:
            fh.write(text.encode("utf-8"))
        if os.path.exists(path):
            os.chmod(temporary, os.stat(path).st_mode & 0o777)
        elif os.name != "nt":
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise DataFileError("ERROR: %s cannot be written: %s" % (path, exc.strerror or exc))
    finally:
        if temporary and os.path.exists(temporary):
            os.remove(temporary)


def to_json(data):
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if _HALF_CHARACTER.search(text):
        text = json.dumps(data, indent=2)
    return text + "\n"


def fingerprint(value):
    text = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def stamp_payload(payload, data, name):
    """Lets the report tell that its input still is what the data file says."""
    payload["built_from"] = {"file": name, "data": fingerprint(data),
                             "content": fingerprint(payload)}
    return payload


def payload_problem(payload, folder):
    """Why this payload must not be drawn, or None."""
    again = "Build it again with build_report_payload.py, then make the report."
    stamp = payload.get("built_from") if isinstance(payload, dict) else None
    if stamp is None:
        return "it was not made by build_report_payload.py from a checked data file. " + again
    if not isinstance(stamp, dict):
        return "its \"built_from\" part was changed by hand. " + again
    rest = {key: value for key, value in payload.items() if key != "built_from"}
    if stamp.get("content") != fingerprint(rest):
        return ("it was changed by hand after it was built. Correct %s instead. %s"
                % (stamp.get("file") or DATA_FILE, again))
    path = os.path.join(folder or "", os.path.basename(str(stamp.get("file") or DATA_FILE)))
    if folder and os.path.exists(path):
        try:
            now = fingerprint(load_data(path))
        except (DataFileError, AttributeError, TypeError):
            return "%s can no longer be read. Correct it. %s" % (path, again)
        if now != stamp.get("data"):
            return "%s has changed since this input was built. %s" % (path, again)
    return None


def same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def safe_output():
    """Printing a name the terminal has no letters for must not stop the work."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def print_problems(path, problems):
    print("%s has %d problem%s:" % (path, len(problems), "" if len(problems) == 1 else "s"),
          file=sys.stderr)
    for problem in problems:
        print("  - " + problem, file=sys.stderr)


# ---------------------------------------------------------------------------
# The list of known findings
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def load_catalog():
    return load_data(CATALOG_PATH)


@functools.lru_cache(maxsize=None)
def catalog_entries():
    """{id: entry} in the order of the file."""
    return {entry["id"]: entry for entry in load_catalog()["findings"]}


def is_listed(finding):
    """A problem from the built-in list. Its title and why_it_matters come from there."""
    return finding.get("id") in catalog_entries() and finding.get("severity") != "pass"


def resolve_finding(finding):
    """A copy of the finding with the standard title and why_it_matters filled in."""
    full = copy.deepcopy(finding)
    if is_listed(full):
        entry = catalog_entries()[full["id"]]
        full["title"] = entry["default_title"]
        full["why_it_matters"] = entry["why_it_matters"]
    return full


# ---------------------------------------------------------------------------
# Small checks
# ---------------------------------------------------------------------------

def is_text(value):
    return isinstance(value, str) and bool(one_line(value))


def is_whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_score(value):
    return is_whole(value) and 0 <= value <= 100


def is_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError:
        return False
    return True


def long_date(date):
    return "%s %d, %s" % (MONTHS[int(date[5:7]) - 1], int(date[8:]), date[:4])


_URL = re.compile(r"(https?://)((?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?)"
                  r"(?:[/?#][^\s\"'`<>\\^{}|;$]*)?")


def site_origin(url):
    """https://www.example.com/a/b -> https://www.example.com"""
    match = _URL.fullmatch(url)
    return match.group(1) + match.group(2)


def site_host(url):
    """The host name alone, without the port and a leading www."""
    host = re.sub(r":[0-9]+$", "", _URL.fullmatch(url).group(2)).lower()
    return host[4:] if host.startswith("www.") else host


def is_local(url):
    host = site_host(url)
    try:
        address = ipaddress.ip_address(host.strip("[]"))
        return address.is_loopback or address.is_private or address.is_link_local
    except ValueError:
        return host == "localhost" or host.endswith((".localhost", ".test", ".local"))


def weighted_total(scores):
    """The overall score for six category scores. A half rounds up.
    Whole-number arithmetic, so no half is lost to a rounding error."""
    hundredths = sum(CATEGORY_WEIGHTS[key] * scores[key] for key in CATEGORY_WEIGHTS)
    return (hundredths + 50) // 100


# ---------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------

class _Checker:

    def __init__(self):
        self.problems = []

    def add(self, text, *values):
        self.problems.append(one_line(text % values if values else text))

    def text(self, where, holder, key, optional=False):
        if optional and holder.get(key) is None:
            return
        if key not in holder:
            self.add("%s: %s is missing.", where, key)
        elif not is_text(holder[key]):
            self.add("%s: %s must be text that is not empty, not %s.", where, key,
                     show(holder[key]))

    def choice(self, where, holder, key, allowed):
        """True when the value is one of the allowed ones."""
        if holder.get(key) is None:
            self.add("%s: %s is missing. Use one of: %s.", where, key, ", ".join(allowed))
        elif not isinstance(holder[key], str) or holder[key] not in allowed:
            self.add("%s: %s is %s. Use one of: %s.", where, key, show(holder[key]),
                     ", ".join(allowed))
        else:
            return True
        return False

    def texts(self, where, value, may_be_empty=True):
        if not isinstance(value, list) or not all(is_text(item) for item in value):
            self.add("%s must be a list of texts, none of them empty.", where)
        elif not value and not may_be_empty:
            self.add("%s is empty.", where)
        else:
            return True
        return False

    def known_keys(self, where, holder, allowed):
        for key in holder:
            if key in allowed:
                continue
            near = difflib.get_close_matches(key, allowed, 1)
            self.add("%s: %s is not a field of this file%s", where, show(key),
                     ". Did you mean %s?" % near[0] if near else ", so nothing would print it.")

    # -- the parts of the file ------------------------------------------------

    def audit(self, audit):
        if not isinstance(audit, dict):
            self.add("audit must be an object with the audit's details.")
            return
        self.known_keys("audit", audit, AUDIT_KEYS)
        for key in ("business_type", "fetched_as", "tool"):
            self.text("audit", audit, key)
        self.text("audit", audit, "brand_name")
        if is_text(audit.get("brand_name")) and re.search("[<>]", audit["brand_name"]):
            self.add("audit: brand_name may not contain < or >.")
        url = audit.get("url")
        if not isinstance(url, str) or not _URL.fullmatch(url):
            self.add("audit: url is %s. It must be a full web address that starts with http:// "
                     "or https://, without spaces, quotes or semicolons.", show(url))
        if not is_date(audit.get("date")):
            self.add("audit: date is %s. It must be a real date written YYYY-MM-DD.",
                     show(audit.get("date")))
        if not is_whole(audit.get("pages_analyzed")) or audit["pages_analyzed"] < 1:
            self.add("audit: pages_analyzed is %s. It must be a whole number, 1 or more.",
                     show(audit.get("pages_analyzed")))
        self.choice("audit", audit, "measurement_mode", MEASUREMENT_MODES)
        platform = audit.get("site_platform")
        if not isinstance(platform, dict):
            self.add('audit: site_platform must be an object with "name" and "evidence".')
        else:
            self.known_keys("audit: site_platform", platform, ("name", "evidence"))
            self.choice("audit: site_platform", platform, "name", SITE_PLATFORMS)
            self.text("audit: site_platform", platform, "evidence")

    def scores(self, scores):
        """The category scores when all six can be used, else None."""
        if not isinstance(scores, dict):
            self.add('scores must be an object with "overall", "categories" and "platforms".')
            return None
        self.known_keys("scores", scores, ("overall", "categories", "platforms"))
        usable = {}
        categories = scores.get("categories")
        if not isinstance(categories, dict):
            self.add("scores: categories must be an object with the six categories.")
        else:
            self.known_keys("scores: categories", categories, tuple(CATEGORY_WEIGHTS))
            for key in CATEGORY_WEIGHTS:
                if key not in categories:
                    self.add("scores: categories has no %s. All six are needed.", key)
                elif not is_score(categories[key]):
                    self.add("scores: %s is %s. It must be a whole number from 0 to 100.", key,
                             show(categories[key]))
                else:
                    usable[key] = categories[key]
        overall = scores.get("overall")
        if not is_score(overall):
            self.add("scores: overall is %s. It must be a whole number from 0 to 100.",
                     show(overall))
        elif len(usable) == len(CATEGORY_WEIGHTS) and overall != weighted_total(usable):
            self.add("scores: overall is %d, but the six category scores give %s: it should be "
                     "%d.", overall, "a weighted average of %d" % weighted_total(usable),
                     weighted_total(usable))
        platforms = scores.get("platforms")
        if not isinstance(platforms, dict):
            self.add("scores: platforms must be an object with the five platforms.")
        else:
            self.known_keys("scores: platforms", platforms, tuple(PLATFORM_NAMES))
            for key, name in PLATFORM_NAMES.items():
                if key not in platforms:
                    self.add("scores: platforms has no %s (%s). All five are needed.", key, name)
                elif not is_score(platforms[key]):
                    self.add("scores: platforms: %s is %s. It must be a whole number from 0 to "
                             "100.", key, show(platforms[key]))
        return usable

    def crawlers(self, crawlers):
        if not isinstance(crawlers, dict) or not crawlers:
            self.add("crawler_access must be an object with at least one crawler.")
            return
        for name, row in crawlers.items():
            where = "Crawler %s" % one_line(name)
            if not one_line(name) or not isinstance(row, dict):
                self.add('%s: must be an object with "status", "platform" and "evidence_label".',
                         where)
                continue
            self.known_keys(where, row, CRAWLER_KEYS)
            self.text(where, row, "platform")
            status_ok = self.choice(where, row, "status", CRAWLER_STATUSES)
            label_ok = self.choice(where, row, "evidence_label", EVIDENCE_LABELS)
            if status_ok and label_ok and row["evidence_label"] == "could-not-verify" \
                    and row["status"] != "Could not verify":
                self.add("%s: the evidence_label is could-not-verify, so its status must be "
                         '"Could not verify".', where)

    def report_parts(self, data):
        self.text("The file", data, "executive_summary")
        if "not_measured" not in data:
            self.add("The file: not_measured is missing. It must be a list of texts.")
        else:
            self.texts("not_measured", data["not_measured"])

    def findings(self, findings):
        if not isinstance(findings, list) or not findings:
            self.add("findings must be a list with at least one finding.")
            return
        known = catalog_entries()
        seen = {}
        for number, finding in enumerate(findings, 1):
            if not isinstance(finding, dict):
                self.add("Finding number %d must be an object, not %s.", number, show(finding))
                continue
            fid = finding.get("id")
            if not isinstance(fid, str) or not ID_PATTERN.fullmatch(fid):
                self.add("Finding number %d: the id is %s. An id is capitals, digits and hyphens "
                         "with no spaces or line breaks, such as SCHEMA-NONE.", number, show(fid))
                continue
            where = "Finding %s" % fid
            seen[fid] = seen.get(fid, 0) + 1
            if fid not in known and not fid.startswith("CUSTOM-"):
                near = difflib.get_close_matches(fid, list(known), 1)
                self.add("%s: this id is not in the list of known findings.%s For a finding "
                         "of your own, start the id with CUSTOM-.", where,
                         " Did you mean %s?" % near[0] if near else "")
                continue
            self.finding(where, finding)
        for fid, count in seen.items():
            if count > 1:
                self.add("Finding %s: this id is used by %d findings. Each id is used once.",
                         fid, count)

    def finding(self, where, written):
        self.known_keys(where, written, FINDING_KEYS)
        if is_listed(written):
            for key in ("title", "why_it_matters"):
                if written.get(key) is not None:
                    self.add("%s: leave %s out. A problem from the list gets its standard text "
                             "for that. Put what you saw in description and evidence.", where, key)
        finding = resolve_finding(written)
        for key in ("title", "evidence", "why_it_matters", "description"):
            self.text(where, finding, key)
        if "pages" not in finding or not isinstance(finding["pages"], list) or not all(
                is_text(page) for page in finding["pages"]):
            self.add("%s: pages must be a list of addresses. Use an empty list if it is not about "
                     "a page.", where)
        severity_ok = self.choice(where, finding, "severity", SEVERITIES)
        self.choice(where, finding, "category", tuple(CATEGORY_WEIGHTS))
        label_ok = self.choice(where, finding, "evidence_label", EVIDENCE_LABELS)
        severity = finding.get("severity")
        if severity_ok and label_ok and finding["evidence_label"] == "could-not-verify":
            if severity == "pass":
                self.add("%s: could-not-verify is never a pass. Give it the severity the problem "
                         "would have if it is there.", where)
            elif severity == "low":
                self.add("%s: could-not-verify cannot have the severity low, because "
                         "nobody has seen how big the problem is. Use medium or higher.", where)
    def wording(self, data):
        """Refuse advice in every text the audit wrote. Returns how many texts were read."""
        read = 0
        for where, text, kind in written_texts(data):
            read += 1
            for problem in advice_check.problems(text, kind, own_words(data)):
                self.add("%s", "%s: %s" % (where, problem))
        return read

    def address_read(self, audit, findings):
        """A local copy recorded under its public address would make the report
        say "the live site" about pages nobody looked at there."""
        url = audit.get("url") if isinstance(audit, dict) else None
        if not isinstance(url, str) or not _URL.fullmatch(url) or is_local(url):
            return
        for finding in findings if isinstance(findings, list) else []:
            pages = finding.get("pages") if isinstance(finding, dict) else None
            for page in pages if isinstance(pages, list) else []:
                if isinstance(page, str) and _URL.fullmatch(page) and is_local(page):
                    self.add("audit: url is %s, but the findings are about a local copy (%s). "
                             "url must be the address you read. Name the public address in "
                             "executive_summary instead.", show(url), show(page))
                    return


def own_words(data):
    """Names that may hold any word, such as a business called Quick Fix Plumbing."""
    audit = data.get("audit")
    name = audit.get("brand_name") if isinstance(audit, dict) else None
    return (name,) if isinstance(name, str) else ()


def written_texts(data):
    """(where, text, kind) for every free text in the data. kind says how it is read:
    "prose" is whole sentences, "label" is short pieces without a verb."""
    found = []

    def take(where, holder, key, kind):
        if isinstance(holder, dict) and is_text(holder.get(key)):
            found.append(("%s: %s" % (where, key), holder[key], kind))

    audit = data.get("audit")
    for key in ("business_type", "fetched_as", "tool"):
        take("audit", audit, key, "label")
    if isinstance(audit, dict):
        take("audit: site_platform", audit.get("site_platform"), "evidence", "label")
    take("The file", data, "executive_summary", "prose")
    items = data.get("not_measured")
    for number, item in enumerate(items if isinstance(items, list) else [], 1):
        if is_text(item):
            found.append(("not_measured item %d" % number, item, "label"))
    crawlers = data.get("crawler_access")
    for name, row in (crawlers.items() if isinstance(crawlers, dict) else ()):
        found.append(("Crawler %s: its name" % one_line(name), name, "label"))
        take("Crawler %s" % one_line(name), row, "platform", "label")
    findings = data.get("findings")
    for number, finding in enumerate(findings if isinstance(findings, list) else [], 1):
        if not isinstance(finding, dict):
            continue
        where = "Finding %s" % one_line(finding.get("id") or "number %d" % number)
        take(where, finding, "title", "label")
        take(where, finding, "why_it_matters", "prose")
        take(where, finding, "description", "prose")
        take(where, finding, "evidence", "label")
        pages = finding.get("pages")
        for page in pages if isinstance(pages, list) else []:
            if is_text(page):
                found.append((where + ": pages", page, "label"))
    return found


def validate(data):
    """Every problem in the data, as plain sentences. An empty list means sound."""
    check = _Checker()
    if not isinstance(data, dict):
        check.add("The file must hold one object ({...}), not %s.", show(data))
        return check.problems
    check.known_keys("The file", data, TOP_KEYS)
    if data.get("schema_version") != SCHEMA_VERSION:
        check.add('schema_version is %s. This version of the tool reads "%s".',
                  show(data.get("schema_version")), SCHEMA_VERSION)
    check.audit(data.get("audit"))
    check.scores(data.get("scores"))
    check.crawlers(data.get("crawler_access"))
    check.report_parts(data)
    check.findings(data.get("findings"))
    check.address_read(data.get("audit"), data.get("findings"))
    check.wording(data)
    return check.problems


# ---------------------------------------------------------------------------
# What the report says about itself
# ---------------------------------------------------------------------------

def evidence_statement(findings, date, url=None):
    """One paragraph that says how many findings rest on what."""
    where = "a local copy of the site" if url and is_local(url) else "the live site"
    count = {label: 0 for label in EVIDENCE_LABELS}
    for finding in findings:
        count[finding["evidence_label"]] += 1
    total = len(findings)
    if count["measured"] == total:
        subject = ("The one finding in this report was" if total == 1
                   else "All %d findings in this report were" % total)
        return "%s measured directly on %s on %s." % (subject, where, long_date(date))
    parts = ["This report contains %d finding%s." % (total, "" if total == 1 else "s")]
    n = count["measured"]
    if n:
        parts.append("%d %s measured directly on %s on %s."
                     % (n, "was" if n == 1 else "were", where, long_date(date)))
    n = count["search-based"]
    if n:
        parts.append("%d %s based on search results, which can miss things."
                     % (n, "is" if n == 1 else "are"))
    n = count["assumed"]
    if n:
        parts.append("1 is an assumption that was not checked." if n == 1
                     else "%d are assumptions that were not checked." % n)
    n = count["could-not-verify"]
    if n:
        parts.append("%d could not be verified; %s counted as a pass."
                     % (n, "it is not" if n == 1 else "none of them is"))
    return " ".join(parts)


def scope_statement(audit, not_measured):
    """One paragraph that says what was read, how, and what was left out."""
    n = audit["pages_analyzed"]
    parts = ["%d page%s read, fetched as %s." % (n, " was" if n == 1 else "s were",
                                                one_line(audit["fetched_as"]).rstrip("."))]
    parts.append({
        "raw-html": "The audit read the HTML as the server sends it; no browser rendering was "
                    "done, so text that appears only after scripts run counts as missing.",
        "rendered": "The audit read the pages as a browser shows them; the HTML as the server "
                    "sends it was not checked separately.",
        "both": "The audit read both the HTML as the server sends it and the page as a browser "
                "shows it.",
    }[audit["measurement_mode"]])
    if not_measured:
        parts.append("Not measured: %s."
                     % "; ".join(one_line(item).rstrip(".") for item in not_measured))
    return " ".join(parts)
