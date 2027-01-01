#!/usr/bin/env python3
"""Check tracked text files for invisible characters and personal home paths.

Two checks, chosen with --check (repeatable; both run by default):

  unicode  Invisible or direction-changing code points that hide text from a reader but not from
           an agent ("ASCII smuggling"): zero-width and word-joiner characters, a byte order mark
           anywhere but at the start of a file, the soft hyphen, bidirectional controls and the
           Tag block. Variation selectors are fine. A zero-width joiner or non-joiner between
           two visible non-ASCII characters (emoji sequences, Indic and Persian text) is fine.
  paths    Personal home paths: /Users/<name>/..., /home/<name>/... and C:\\Users\\<name>\\...
           with a concrete name. Placeholders such as <name>, {user} or $USER are fine.

Check the files git tracks under --root, or every file below it when it is not a git repository.
Skip binary files (a file with a NUL byte), symlinks, and --exclude path prefixes. A text file
that is not valid UTF-8 is still read, with a replacement character for each bad byte, so one
stray byte never hides the rest of the file. Report each finding as "path:line: message" and exit 1; a
message names the code point as U+XXXX and the column, never the character itself.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ("unicode", "paths")

# Code points the unicode check flags: (first, last, what it is). U+200C and U+200D are in the
# U+200B..U+200F range; JOINERS marks the two that a neighbouring visible pair may excuse.
INVISIBLE = (
    (0x00AD, 0x00AD, "soft hyphen"),
    (0x061C, 0x061C, "bidirectional control"),
    (0x200B, 0x200D, "zero-width character"),
    (0x200E, 0x200F, "bidirectional control"),
    (0x202A, 0x202E, "bidirectional control"),
    (0x2060, 0x2064, "invisible character"),
    (0x2066, 0x2069, "bidirectional control"),
    (0xFEFF, 0xFEFF, "zero-width no-break space or byte order mark"),
    (0xE0000, 0xE007F, "tag character (ASCII smuggling)"),
)
JOINERS = (0x200C, 0x200D)
INVISIBLE_RE = re.compile(
    "[" + "".join(f"\\U{first:08x}-\\U{last:08x}" for first, last, _ in INVISIBLE) + "]"
)

# Names after /Users/, /home/ or C:\Users\ that are not a person (compared in lower case).
# A name that does not start with a letter, digit or underscore (<name>, {user}, $USER, %USERNAME%,
# *) never matches the pattern below, so it needs no entry here.
PLACEHOLDER_NAMES = frozenset({"you", "user", "username", "name", "me", "shared", "public", "default"})
# The lookbehind keeps relative paths and URLs (./home/x, ~/Users/x, example.com/home/x) out.
HOME_RE = re.compile(
    r"(?<![\w.~])(?:/(?:Users|home)|[A-Za-z]:[\\/]+(?i:Users))[\\/]+(?P<name>\w[\w.-]*)"
)


def label(code: int) -> str:
    for first, last, what in INVISIBLE:
        if first <= code <= last:
            return what
    return "invisible character"


def iter_matches(text: str, pattern: "re.Pattern[str]"):
    """Yield (line, column, match) for each match, both counted from 1 in characters."""
    line, seen = 1, 0
    for match in pattern.finditer(text):
        line += text.count("\n", seen, match.start())
        seen = match.start()
        column = match.start() - (text.rfind("\n", 0, match.start()) + 1) + 1
        yield line, column, match


def excused_joiner(text: str, index: int) -> bool:
    """A joiner between two visible non-ASCII characters (not spaces, not other flagged ones)."""
    if index == 0 or index + 1 >= len(text):
        return False
    return all(
        ord(char) > 127 and not char.isspace() and not INVISIBLE_RE.match(char)
        for char in (text[index - 1], text[index + 1])
    )


def unicode_findings(text: str):
    """Return (line, column, message) for each invisible code point; a BOM as the first character is fine."""
    found = []
    for line, column, match in iter_matches(text, INVISIBLE_RE):
        code = ord(match.group(0))
        if code == 0xFEFF and match.start() == 0:
            continue
        if code in JOINERS and excused_joiner(text, match.start()):
            continue
        found.append((line, column, f"U+{code:04X} {label(code)} at column {column}"))
    return found


def path_findings(text: str):
    """Return (line, column, message) for each personal home path."""
    found = []
    for line, column, match in iter_matches(text, HOME_RE):
        name = match.group("name").rstrip(".-")
        if name.lower() not in PLACEHOLDER_NAMES:
            shown = text[match.start():match.start("name") + len(name)]
            found.append((line, column, f"personal home path '{shown}' at column {column}"))
    return found


FINDERS = {"unicode": unicode_findings, "paths": path_findings}


def list_files(root: Path):
    """Return the files below root as relative POSIX paths: tracked ones in a git root, else all."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, check=True,
        ).stdout.rstrip(b"\r\n")
        if Path(os.fsdecode(top)).resolve() == root:
            out = subprocess.run(
                ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True,
            ).stdout
            return sorted(os.fsdecode(name) for name in out.split(b"\0") if name)
    except (OSError, subprocess.CalledProcessError):
        pass  # git is missing or root is no git repository: walk the directory instead
    names = []
    for current, dirs, files in os.walk(root):  # followlinks=False: a symlinked directory is not entered
        dirs[:] = [name for name in dirs if name != ".git"]
        for name in files:
            if name != ".git":
                names.append((Path(current) / name).relative_to(root).as_posix())
    return sorted(names)


def check_file(root: Path, rel: str, checks):
    """Return (problems, readable) for one file; a file with a NUL byte is binary and not readable."""
    path = root / rel
    if path.is_symlink() or not path.is_file():
        return [], False
    try:
        data = path.read_bytes()
    except OSError as error:
        return [f"{rel}: cannot read file ({error.strerror or error})"], False
    if b"\0" in data:
        return [], False
    text = data.decode("utf-8", errors="replace")
    found = sorted(item for name in checks for item in FINDERS[name](text))
    return [f"{rel}:{line}: {message}" for line, _, message in found], True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, metavar="DIR")
    parser.add_argument("--check", action="append", choices=CHECKS, metavar="NAME",
                        help="check to run: unicode or paths (repeatable; default: both)")
    parser.add_argument("--exclude", action="append", default=[], metavar="PREFIX",
                        help="path prefix to skip, relative to --root (repeatable)")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")  # a file name that is not UTF-8 must not stop the report
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"--root is not a directory: {args.root}")
    checks = [name for name in CHECKS if name in (args.check or CHECKS)]
    exclude = tuple(prefix.removeprefix("./") for prefix in args.exclude if prefix)

    problems, scanned = [], 0
    for rel in list_files(root):
        if rel.startswith(exclude):
            continue
        found, readable = check_file(root, rel, checks)
        problems += found
        scanned += readable
    for problem in problems:
        print(problem)
    if problems:
        print(f"check_hygiene: {len(problems)} finding(s) ({', '.join(checks)})", file=sys.stderr)
        return 1
    print(f"check_hygiene: OK ({scanned} text files, {', '.join(checks)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
