"""Append a new album to albums.csv from a GitHub issue-form body.

Reads the issue body from the ISSUE_BODY environment variable, writes the
result to GITHUB_OUTPUT (added=true/false, message=...), and never crashes on
bad input so the workflow can always reply on the issue.
"""
import csv
import os
import re
import sys

CSV_PATH = "albums.csv"
FIELDS = {"artist": "Artist", "album name": "Album Name", "band member": "Band Member"}


def parse_issue_body(body: str) -> dict:
    values, current = {}, None
    for line in body.replace("\r\n", "\n").split("\n"):
        heading = re.match(r"^###\s+(.*)$", line)
        if heading:
            current = heading.group(1).strip().lower()
            values[current] = []
        elif current is not None:
            values[current].append(line)
    out = {}
    for key, column in FIELDS.items():
        text = "\n".join(values.get(key, [])).strip()
        out[column] = "" if text == "_No response_" else " ".join(text.split())
    return out


def write_output(added: bool, message: str, title: str = "") -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    lines = (f"added={'true' if added else 'false'}\n"
             f"message<<EOF\n{message}\nEOF\n"
             f"title<<EOF\n{title}\nEOF\n")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(lines)
    print(message)


def main() -> int:
    entry = parse_issue_body(os.environ.get("ISSUE_BODY", ""))
    title = " – ".join(v for v in (entry["Artist"], entry["Album Name"]) if v)
    missing = [col for col, val in entry.items() if not val]
    if missing:
        write_output(False, "Couldn't add this one — missing: " + ", ".join(missing) + ".", title)
        return 0

    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    # Reuse the existing spelling of a band member's name ("ben" -> "Ben")
    # so the dashboard counts don't split one person into two.
    known = {r["Band Member"].strip().lower(): r["Band Member"].strip() for r in rows}
    entry["Band Member"] = known.get(entry["Band Member"].lower(), entry["Band Member"])

    for r in rows:
        if (r["Artist"].strip().lower() == entry["Artist"].lower()
                and r["Album Name"].strip().lower() == entry["Album Name"].lower()):
            write_output(False, f"**{entry['Album Name']}** by {entry['Artist']} is already on the list "
                                f"(suggested by {r['Band Member']}), so nothing was added.", title)
            return 0

    with open(CSV_PATH, "a", encoding="utf-8", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerow(
            [entry["Artist"], entry["Album Name"], entry["Band Member"]])

    new_member = entry["Band Member"].lower() not in known
    note = " (new band member!)" if new_member else ""
    write_output(True, f"Added **{entry['Album Name']}** by {entry['Artist']}, "
                       f"suggested by {entry['Band Member']}{note}. Album #{len(rows) + 1}.", title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
