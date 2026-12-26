#!/usr/bin/env python3
"""
Make the whole report card from an audit record, in one step.

    python3 make_report.py REPORT-CARD-DATA.json     check it, then make both reports
    python3 make_report.py --put-aside               move earlier report cards out of the way

It checks the record, makes the PDF and REPORT-CARD.md in a temporary folder, and reads
both: a report that tells the reader what to do is not delivered. Only then do the two
move into the record's folder, both or neither.
Exit code: 0 done, 1 something has to be corrected first, 2 a file could not be used.
"""

import argparse
import glob
import os
import sys
import tempfile

import advice_check
import build_report_md
import build_report_payload
import geo_data
import validate_audit_data

HISTORY = "report-card-history"
WORK = ".report-card-"


def _free_name(folder, name):
    stem, ending = os.path.splitext(name)
    path, number = os.path.join(folder, name), 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s-%d%s" % (stem, number, ending))
        number += 1
    return path


def put_aside(folder):
    """Move an earlier report card's files into the history folder, never over another file."""
    found = [os.path.join(folder, name) for name in (
        geo_data.DATA_FILE, build_report_md.REPORT_FILE, geo_data.INPUT_FILE)]
    found = [path for path in found if os.path.isfile(path)]
    found += sorted(glob.glob(os.path.join(glob.escape(folder), "AI-Search-Report-Card-*.pdf")))
    if not found:
        print("No earlier report card here.")
        return 0
    date = "earlier"
    try:
        written = geo_data.load_data(os.path.join(folder, geo_data.DATA_FILE))["audit"]["date"]
        date = written if geo_data.is_date(written) else date
    except (geo_data.DataFileError, KeyError, TypeError):
        pass
    history = os.path.join(folder, HISTORY)
    was_there = os.path.isdir(history)
    os.makedirs(history, exist_ok=True)
    moves = []
    for path in found:
        name = os.path.basename(path)
        if not name.endswith(".pdf"):
            stem, ending = os.path.splitext(name)
            name = "%s-%s%s" % (stem, date, ending)
        moves.append((path, _free_name(history, name)))
    try:
        _move_all(moves)
    except FileInUse:
        if not was_there:
            os.rmdir(history)
        raise
    for old, new in moves:
        print("Moved %s to %s/%s" % (os.path.basename(old), HISTORY, os.path.basename(new)))
    return 0


class FileInUse(Exception):
    pass


def _move_all(moves):
    """Move every file, or none: a file that is open in another program undoes the rest."""
    done = []
    for old, new in moves:
        try:
            os.replace(old, new)
        except OSError:
            for back, front in reversed(done):
                os.replace(front, back)
            raise FileInUse("%s is open in another program or write-protected. Close it, then "
                            "run this again. Nothing was changed." % os.path.basename(old))
        done.append((old, new))


def pdf_text(path):
    """The text of the PDF, each block on one line, so that a quotation stays whole."""
    import pymupdf
    with pymupdf.open(path) as document:
        blocks = [" ".join(block[4].split()) for page in document
                  for block in page.get_text("blocks") if block[6] == 0]
        pages = document.page_count
    # A quotation can run over a page break: join the pieces until its marks pair up.
    lines = []
    while blocks:
        for count in range(1, min(7, len(blocks)) + 1):
            joined = " ".join(blocks[:count])
            if joined.count('"') % 2 == 0 and joined.count("\u201c") == joined.count("\u201d"):
                break
        else:
            count, joined = 1, blocks[0]
        lines.append(joined)
        blocks = blocks[count:]
    return "\n".join(lines), pages


def make(data_path):
    folder = os.path.dirname(os.path.abspath(data_path))
    status = validate_audit_data.main([data_path])
    if status:
        print("No report was made.", file=sys.stderr)
        return status
    data = geo_data.load_data(data_path)
    names = geo_data.own_words(data)
    pdf_name = build_report_payload.report_name(data["audit"])
    md_name = build_report_md.REPORT_FILE

    import generate_geo_report
    for left in glob.glob(os.path.join(glob.escape(folder), WORK + "*")):
        try:
            os.rmdir(left)      # an empty one, from a run that was stopped halfway
        except OSError:
            pass
    with tempfile.TemporaryDirectory(prefix=WORK, dir=folder) as work:
        pdf, written = os.path.join(work, pdf_name), os.path.join(work, md_name)
        payload = geo_data.stamp_payload(build_report_payload.build_payload(data), data,
                                         os.path.basename(data_path))
        geo_data.write_text(written, build_report_md.build_report(data))
        try:
            generate_geo_report.generate_report(payload, pdf)
        except Exception as exc:
            if os.environ.get(generate_geo_report.DEBUG_ENV_VAR, "").strip() not in ("", "0"):
                raise
            print("ERROR: the PDF could not be drawn (%s). No report was made."
                  % geo_data.one_line(exc)[:300], file=sys.stderr)
            return 2

        text, pages = pdf_text(pdf)
        in_text = geo_data.read_text(written)
        refused = False
        for name, found in ((pdf_name, advice_check.scan_output(text, names)),
                            (md_name, advice_check.scan_output(in_text.replace("\\", ""), names))):
            if found:
                refused = True
                print("ERROR: %s would hold advice: %s." % (name, ", ".join(found)),
                      file=sys.stderr)
        if len(text) < 500 or len(in_text) < 500:
            refused = True
            print("ERROR: a report came out almost empty.", file=sys.stderr)
        if refused:
            print("No report was made. Correct %s and run this again."
                  % os.path.basename(data_path), file=sys.stderr)
            return 1

        # An earlier pair steps aside first, so that a locked file changes nothing.
        targets = [(name, os.path.join(folder, name)) for name in (pdf_name, md_name)]
        _move_all([(path, os.path.join(work, "earlier-" + name)) for name, path in targets
                   if os.path.exists(path)]
                  + [(os.path.join(work, name), path) for name, path in targets])

    print("\nThe report card is ready (%d pages):\n  %s\n  %s" % (
        pages, os.path.join(folder, pdf_name), os.path.join(folder, md_name)))
    lost = build_report_payload.lost_letters(data)
    if lost:
        print("\nNOTE for the user: the PDF cannot print these letters: %s. It shows the nearest "
              "plain letter, or a question mark. %s has them as written." % (" ".join(lost), md_name))
    return 0


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Make the report card.")
    parser.add_argument("data", nargs="?", help="the audit record")
    parser.add_argument("--put-aside", action="store_true",
                        help="move earlier report cards in this folder out of the way")
    args = parser.parse_args(argv)
    if not args.put_aside and not args.data:
        parser.error("name the audit record, or use --put-aside")
    try:
        if args.put_aside:
            return put_aside(os.path.dirname(os.path.abspath(args.data)) if args.data
                             else os.getcwd())
        return make(args.data)
    except geo_data.DataFileError as exc:       # its text starts with "ERROR:" already
        print(exc, file=sys.stderr)
        return 2
    except (FileInUse, OSError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
