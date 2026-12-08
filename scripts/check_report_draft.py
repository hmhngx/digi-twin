"""Check the report drafts under report/ against the lines they cite.

A small helper for the drafting work; it is not part of the report's evidence.

For every .md file under the report folder it checks:
  1. every paragraph, list item and table body row ends with a source tag
     <!-- src: KEY:n; KEY:n-m,k --> or a calc tag
     <!-- calc: 100 x 3 = 300; src: KEY:n -->
     (headings, the header and separator rows of a table, a table whose first header cell is "Key",
     and units made only of placeholders are exempt; a unit holding [NEEDS SOURCE] and no tag is
     reported as a note, and any number in it is a failure);
  2. every number in the unit appears in at least one cited line (0.50 = 0.5; section numbers,
     list numbers, ids such as pi_0, QI-1, E10, B-C11 and names such as "Pi 3" are ignored;
     spelled-out numbers two to twenty and zero are checked like digits); a calc tag adds its
     result, its inputs must be in the cited lines and its arithmetic must hold;
  3. no causal word or phrase of rule 5;
  4. no upper-case label outside the registered set (code spans and URLs are skipped; listed
     acronyms such as CPU or HTTP and the skeleton's keys such as MAP are allowed);
  5. no bracketed placeholder other than the exact registered ones.
A pointer range longer than 25 lines is printed as a NOTE (not a failure).

Cited lines are read from the file at HEAD (git show HEAD:path). KEY is a key of the Keys table of
the skeleton at HEAD, or a repository path. A key the skeleton marks "(untracked)" is read from the
working tree and a note says so. notes/_pi_runs/ is never read.

Exit 0 when nothing failed, 1 on any failure, 2 on a usage error.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

SKELETON = "notes/REPORT_SKELETON_2026-12-08.md"
FORBIDDEN_PREFIX = "notes/_pi_runs/"

PLACEHOLDERS = (
    "[ROOM LINE: STUDENT TO FILL IN]",
    "[E10 PROBLEM: STUDENT TO SPECIFY]",
    "[FIGURE 1: architecture diagram, rendered from notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd, pending]",
    "[CITATION STYLE: pending]",
)
NEEDS_SOURCE = "[NEEDS SOURCE]"

BANNED = ("because", "due to", "caused by", "explains", "the reason is", "leads to", "results in")

LABELS = {
    "CONSISTENT WITH", "INCONSISTENT WITH", "NOT DECIDABLE", "NOT EVALUABLE", "NOT TESTABLE", "NOT SCORED",
    "EXISTS", "PARTIAL", "MISSING", "UNKNOWN", "VERIFIED", "VERIFIED-DOC", "UNVERIFIED",
}
ACRONYMS = {
    "CPU", "MAE", "NTP", "HTTP", "HTTPS", "JSON", "JSONL", "TLS", "PATCH", "GET", "POST", "API", "UTC", "OS",
    "URL", "DOI", "PDF", "README", "ISCA", "IEEE", "ACM", "IFAC", "MQTT", "SBC", "AI", "ID", "SSH", "RAM",
    "USB", "ERTIS", "Q-INTERVAL", "Q-WHY",
}

WORD_NUMBERS = {
    "zero": "0", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
}

TAG_RE = re.compile(r"<!--\s*(src|calc):(.*?)-->", re.S)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
WORDNUM_RE = re.compile(r"\b(" + "|".join(WORD_NUMBERS) + r")\b", re.I)
SECTION_RE = re.compile(r"(?:\bSections?|§)\s*\d+(?:\.\d+)?(?:\s*(?:,|and|to|-)\s*\d+(?:\.\d+)?)*")
PI_NAME_RE = re.compile(r"\bPi \d\b")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
CODE_RE = re.compile(r"`[^`]*`")
URL_RE = re.compile(r"https?://\S+")
CAPS_RE = re.compile(r"(?<![\w-])[A-Z][A-Z0-9_-]*[A-Z0-9](?:\s+[A-Z][A-Z0-9_-]*[A-Z0-9])*(?![\w-])")
BRACKET_RE = re.compile(r"\[[A-Z][A-Z0-9 ]{2,}(?::[^\]]*)?\]")
POINTER_RE = re.compile(r"^\s*([A-Za-z0-9_./-]+):([0-9,\s-]+)\s*$")

Failure = Tuple[str, int, str]


def norm(num: str) -> str:
    """'0.50' -> '0.5', '3.0' -> '3', '04' -> '4'."""
    whole, _, frac = num.partition(".")
    whole = whole.lstrip("0") or "0"
    frac = frac.rstrip("0")
    return whole + ("." + frac if frac else "")


def source_numbers(text: str) -> Set[str]:
    """Every number of a cited line, with no name filtering (digits and spelled-out words)."""
    found = {norm(m.group()) for m in NUM_RE.finditer(text)}
    found |= {WORD_NUMBERS[m.group(1).lower()] for m in WORDNUM_RE.finditer(text)}
    return found


def prose_numbers(text: str) -> List[str]:
    """Numbers of a report unit that must be sourced (tags, placeholders, names, section and list numbers removed)."""
    text = COMMENT_RE.sub(" ", text)
    for p in PLACEHOLDERS + (NEEDS_SOURCE,):
        text = text.replace(p, " ")
    text = LIST_RE.sub(" ", text)
    text = SECTION_RE.sub(" ", text)
    text = PI_NAME_RE.sub(" ", text)
    out: List[str] = []
    for m in NUM_RE.finditer(text):
        s, e = m.start(), m.end()
        before = text[s - 1] if s else ""
        before2 = text[s - 2] if s > 1 else ""
        after = text[e] if e < len(text) else ""
        if before.isalpha() or before == "_" or after == "_":
            continue  # pi_0, E10, v0, BP5
        if before == "-" and before2.isalpha():
            continue  # QI-1, FW-13, B-C11
        out.append(norm(m.group()))
    out += [WORD_NUMBERS[m.group(1).lower()] for m in WORDNUM_RE.finditer(text)]
    return out


def parse_pointers(spec: str) -> Tuple[List[Tuple[str, List[int]]], List[str]]:
    """'SYN:96; BRM:44-46,50' -> [('SYN', [96]), ('BRM', [44, 45, 46, 50])]."""
    refs, errors = [], []
    for item in spec.split(";"):
        if not item.strip():
            continue
        m = POINTER_RE.match(item)
        if not m:
            errors.append("bad pointer %r" % item.strip())
            continue
        lines: List[int] = []
        for part in m.group(2).split(","):
            part = part.strip()
            if not part:
                continue
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b) if b else int(a)
            except ValueError:
                errors.append("bad line range %r" % part)
                continue
            lines.extend(range(lo, hi + 1))
        refs.append((m.group(1), lines))
    return refs, errors


LONG_RANGE = 25


def long_ranges(spec: str) -> List[str]:
    """Ranges of more than LONG_RANGE lines in a pointer list: 'SES:298-336' -> ['SES:298-336 (39 lines)']."""
    out = []
    for item in spec.split(";"):
        m = POINTER_RE.match(item)
        if not m:
            continue
        for part in m.group(2).split(","):
            a, _, b = part.strip().partition("-")
            if a.isdigit() and b.isdigit() and int(b) - int(a) + 1 > LONG_RANGE:
                out.append("%s:%s-%s (%d lines)" % (m.group(1), a, b, int(b) - int(a) + 1))
    return out


def eval_calc(expr: str) -> Tuple[List[str], Optional[float], Optional[str], Optional[str]]:
    """'100 readings x 3 s = 300 s' -> (inputs, value of left side, result as written, error)."""
    if "=" not in expr:
        return [], None, None, "calc has no '='"
    lhs, rhs = expr.split("=", 1)
    inputs = [norm(n) for n in NUM_RE.findall(lhs)]
    res = NUM_RE.search(rhs)
    if not res:
        return inputs, None, None, "calc has no result"
    tokens = re.findall(r"\d+(?:\.\d+)?|[()+\-*/]|(?<![A-Za-z])[x×](?![A-Za-z])", lhs)
    code = "".join("*" if t in ("x", "×") else t for t in tokens)
    try:
        value = float(eval(code, {"__builtins__": {}}, {}))  # tokens are digits and operators only
    except Exception as exc:  # noqa: BLE001
        return inputs, None, res.group(), "calc does not evaluate (%s)" % exc
    return inputs, value, res.group(), None


class Sources:
    """Reads cited lines: tracked files from HEAD, skeleton-marked untracked keys from the working tree."""

    def __init__(self, repo: Path, skeleton: str = SKELETON,
                 show: Optional[Callable[[str], Optional[str]]] = None):
        self.repo = repo
        self.show = show or self._git_show
        self.cache: Dict[str, Optional[List[str]]] = {}
        self.notes: Set[str] = set()
        self.keys: Dict[str, str] = {}
        self.untracked: Set[str] = set()
        text = self.show(skeleton)
        if text is None:
            raise SystemExit("skeleton %s not found at HEAD" % skeleton)
        for line in text.splitlines():
            m = re.match(r"^\|\s*([A-Z]+)\s*\|\s*`([^`]+)`(.*)\|\s*$", line)
            if m:
                self.keys[m.group(1)] = m.group(2)
                if "untracked" in m.group(3):
                    self.untracked.add(m.group(2))

    def _git_show(self, path: str) -> Optional[str]:
        r = subprocess.run(["git", "-C", str(self.repo), "show", "HEAD:" + path], capture_output=True)
        if r.returncode != 0:
            return None
        return r.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")

    def resolve(self, ref: str) -> Optional[str]:
        if ref in self.keys:
            return self.keys[ref]
        if "/" in ref or "." in ref:
            return ref
        return None

    def lines(self, path: str) -> Optional[List[str]]:
        if path not in self.cache:
            text = self.show(path)
            if text is None and path in self.untracked:
                f = self.repo / path
                if f.is_file():
                    text = f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
                    self.notes.add("NOTE: %s is untracked; its lines were read from the working tree" % path)
            self.cache[path] = text.split("\n") if text is not None else None
        return self.cache[path]


def units(text: str) -> List[Tuple[int, str, str]]:
    """Split a file into (first line number, kind, text): kind is heading, para, item, row or skip."""
    out: List[Tuple[int, str, str]] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.lstrip().startswith("#"):
            out.append((i + 1, "heading", line))
            i += 1
            continue
        if line.lstrip().startswith("|"):
            start = i
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            first_cell = block[0].strip().strip("|").split("|")[0].strip()
            kind = "skip" if first_cell == "Key" else "row"
            for k, row in enumerate(block):
                out.append((start + k + 1, "skip" if k < 2 else kind, row))
            continue
        if LIST_RE.match(line):
            start = i
            item = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not LIST_RE.match(lines[i]) \
                    and not lines[i].lstrip().startswith(("#", "|")):
                item.append(lines[i])
                i += 1
            out.append((start + 1, "item", "\n".join(item)))
            continue
        start = i
        para = []
        while i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith(("#", "|")) \
                and not (para and LIST_RE.match(lines[i])):
            para.append(lines[i])
            i += 1
        out.append((start + 1, "para", "\n".join(para)))
    return out


def only_placeholders(text: str) -> bool:
    rest = text
    for p in PLACEHOLDERS:
        rest = rest.replace(p, "")
    return not rest.strip(" \t\n|.*_")


def check_unit(fname: str, lineno: int, kind: str, text: str, src: Sources) -> List[Failure]:
    fails: List[Failure] = []
    tags = TAG_RE.findall(text)
    if not tags:
        if only_placeholders(text):
            return fails
        if NEEDS_SOURCE in text:
            src.notes.add("NOTE: %s:%d holds %s and no tag" % (fname, lineno, NEEDS_SOURCE))
            for n in prose_numbers(text):
                fails.append((fname, lineno, "number %s in a unit with no source" % n))
            return fails
        fails.append((fname, lineno, "no src or calc tag"))
        return fails
    body = text.rstrip()
    if kind == "row":
        body = body.rstrip("|").rstrip()
    if not body.endswith("-->"):
        fails.append((fname, lineno, "the tag is not at the end of the %s" % ("row" if kind == "row" else "paragraph")))
    cited: Set[str] = set()
    calc_results: Set[str] = set()
    calc_inputs: List[str] = []
    for tag_kind, spec in tags:
        if tag_kind == "calc":
            if ";" not in spec or "src:" not in spec:
                fails.append((fname, lineno, "calc tag names no sources (expected 'calc: ...; src: KEY:n')"))
                continue
            expr, _, ptrs = spec.partition("src:")
            expr = expr.rstrip().rstrip(";")
            inputs, value, result, err = eval_calc(expr)
            if err:
                fails.append((fname, lineno, err))
            elif value is not None and result is not None:
                decimals = len(result.split(".")[1]) if "." in result else 0
                if abs(value - float(result)) > 0.5 * 10 ** (-decimals) + 1e-9:
                    fails.append((fname, lineno, "calc %s gives %s, not %s" % (expr.strip(), value, result)))
                calc_results.add(norm(result))
            calc_inputs += inputs
            spec = ptrs
        refs, errors = parse_pointers(spec)
        for r in long_ranges(spec):
            src.notes.add("NOTE: %s:%d: pointer range %s is longer than %d lines" % (fname, lineno, r, LONG_RANGE))
        for e in errors:
            fails.append((fname, lineno, e))
        if not refs:
            fails.append((fname, lineno, "tag cites no line"))
        for ref, nums in refs:
            path = src.resolve(ref)
            if path is None:
                fails.append((fname, lineno, "unknown key %r" % ref))
                continue
            if path.replace("\\", "/").startswith(FORBIDDEN_PREFIX):
                fails.append((fname, lineno, "cites %s, which is never opened" % path))
                continue
            lines = src.lines(path)
            if lines is None:
                fails.append((fname, lineno, "%s (%s) not found at HEAD" % (ref, path)))
                continue
            for n in nums:
                if n < 1 or n > len(lines):
                    fails.append((fname, lineno, "%s:%d is outside the file (%d lines)" % (ref, n, len(lines))))
                    continue
                cited |= source_numbers(lines[n - 1])
    for n in calc_inputs:
        if n not in cited:
            fails.append((fname, lineno, "calc input %s is in no cited line" % n))
    for n in prose_numbers(text):
        if n not in cited and n not in calc_results:
            fails.append((fname, lineno, "number %s is in no cited line" % n))
    return fails


def check_text(fname: str, text: str, src: Sources) -> List[Failure]:
    text = text.replace("\r\n", "\n")
    fails: List[Failure] = []
    for lineno, kind, unit in units(text):
        if kind in ("para", "item", "row"):
            fails += check_unit(fname, lineno, kind, unit, src)
    plain_lines = COMMENT_RE.sub(lambda m: "\n" * m.group().count("\n"), text).split("\n")
    for i, line in enumerate(plain_lines, 1):
        low = line.lower()
        for word in BANNED:
            if re.search(r"\b" + re.escape(word) + r"\b", low):
                fails.append((fname, i, "causal wording %r" % word))
        stripped = line
        for p in PLACEHOLDERS + (NEEDS_SOURCE,):
            stripped = stripped.replace(p, " ")
        for m in BRACKET_RE.finditer(stripped):
            fails.append((fname, i, "placeholder %r is not one of the registered ones" % m.group()))
        stripped = URL_RE.sub(" ", CODE_RE.sub(" ", stripped))
        if stripped.lstrip().startswith("#"):
            stripped = re.sub(r"^\s*#+\s*", "", stripped)
        for m in CAPS_RE.finditer(stripped):
            run = m.group()
            if run in LABELS:
                continue
            if all(w in ACRONYMS or w in src.keys or re.search(r"\d", w) for w in run.split()):
                continue
            fails.append((fname, i, "label %r is outside the registered set" % run))
    return fails


def check_dir(report_dir: Path, src: Sources) -> Tuple[List[Path], List[Failure]]:
    files = sorted(report_dir.rglob("*.md"))
    fails: List[Failure] = []
    for f in files:
        name = f.relative_to(report_dir.parent).as_posix() if report_dir.parent in f.parents else f.as_posix()
        fails += check_text(name, f.read_text(encoding="utf-8"), src)
    return files, fails


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report_dir", nargs="?", default="report")
    ap.add_argument("--repo", default=".", help="repository root (default: current folder)")
    ap.add_argument("--skeleton", default=SKELETON)
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    report_dir = Path(args.report_dir)
    if not report_dir.is_absolute():
        report_dir = repo / report_dir
    if not report_dir.is_dir():
        print("usage error: %s is not a folder" % report_dir)
        return 2
    src = Sources(repo, args.skeleton)
    files, fails = check_dir(report_dir, src)
    if not files:
        print("usage error: no .md file under %s" % report_dir)
        return 2
    for note in sorted(src.notes):
        print(note)
    for fname, lineno, msg in fails:
        print("FAIL %s:%d: %s" % (fname, lineno, msg))
    print("%d file(s) checked, %d failure(s)" % (len(files), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
