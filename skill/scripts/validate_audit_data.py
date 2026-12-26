#!/usr/bin/env python3
"""
Check an audit record before anything is made from it.

    python3 validate_audit_data.py REPORT-CARD-DATA.json

Prints every problem in plain words, with the finding it belongs to.
Exit code: 0 the file is sound, 1 it has problems, 2 it could not be read.
"""

import argparse
import datetime
import sys

import geo_data


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Check an audit record.")
    parser.add_argument("data", help="the audit record")
    args = parser.parse_args(argv)
    try:
        data = geo_data.load_data(args.data)
        problems = geo_data.validate(data)
        # Checked here only, where the file is made: elsewhere it may already be tomorrow.
        today = datetime.date.today().isoformat()
        audit = data.get("audit") if isinstance(data, dict) else None
        date = audit.get("date") if isinstance(audit, dict) else None
        if geo_data.is_date(date) and date > today:
            problems.append("audit: date is %s, but this computer's clock says %s. Use the "
                            "computer's date." % (date, today))
    except geo_data.DataFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    if problems:
        geo_data.print_problems(args.data, problems)
        return 1
    count = len(data["findings"])
    print("%s is sound: %d finding%s, no problems." % (args.data, count,
                                                       "" if count == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
