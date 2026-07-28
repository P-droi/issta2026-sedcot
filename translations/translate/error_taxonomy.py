#!/usr/bin/env python3
"""Flat, console-only taxonomy for Vanilla LLM COBOL-to-C failures.

Inputs:
- ``base_trans_eval.csv`` with at least these columns:
  ``base_trans_type,file,model,test_input,expected_output,actual_output``.
- COBOL source directory, normally ``translations/cobol``.
- generated C source root, normally ``translations/llm_c`` with files below
  ``<base_trans_type>/<model>/<file>``.

The script deliberately uses a simple one-row strategy:

1. Read the failing input/output row.
2. Extract a small mismatch signature from ``expected_output`` vs.
   ``actual_output``.
3. Extract explicit COBOL/C source features.
4. Assign exactly one primary category using the first matching category
   function below.

The important design choice is that most categories require both source evidence
and mismatch evidence. For example, a program containing ``ACCEPT`` is not enough
for ``Record/group layout``; the output must also look like a token, field,
spacing, delimiter, or length mismatch. This keeps broad COBOL constructs from
dominating the taxonomy just because they are common in the dataset.

Output:
- compact aligned count tables, printed separately for each
  ``base_trans_type`` (for example ``base``, ``llm_10``, and ``codenet``);
- an aligned description table showing the exact strategy per category.

The count tables report unique program counts only. They intentionally do not
print failure-row/test-row totals, because repeated failing test cases can make a
category look larger than the number of affected programs.

No files are written. Redirect stdout if you want to save the tables.
"""

from __future__ import annotations

import argparse
import ast
import csv
import math
import re
import sys
import textwrap
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set


BASE_COLUMNS = (
    "base_trans_type",
    "file",
    "model",
    "test_input",
    "expected_output",
    "actual_output",
)


def bump_csv_field_limit() -> None:
    """Allow reading CSV rows with long generated outputs or diagnostics."""
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


def normalize_text(value: object) -> str:
    """Turn CSV/source values into comparable text."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def parse_bytes_literal(value: object) -> str:
    """Decode strings such as ``b'42\\n'`` while leaving plain strings alone."""
    text = normalize_text(value).strip()
    if not text:
        return ""
    if text.startswith(("b'", 'b"')):
        try:
            decoded = ast.literal_eval(text)
        except Exception:
            return text
        if isinstance(decoded, (bytes, bytearray)):
            return decoded.decode("utf-8", errors="replace")
    return text


def strip_all_spaces(text: str) -> str:
    """Remove all whitespace for whitespace-only mismatch checks."""
    return re.sub(r"\s+", "", normalize_text(text))


def normalize_leading_zeros_tokenwise(text: str) -> str:
    """Normalize integer tokens so leading-zero-only differences disappear."""

    def repl(match: re.Match[str]) -> str:
        token = match.group(0)
        sign = ""
        if token.startswith(("+", "-")):
            sign = token[0]
            token = token[1:]
        stripped = token.lstrip("0") or "0"
        return sign + stripped

    return re.sub(r"(?<!\w)[+-]?\d+(?!\w)", repl, normalize_text(text))


def int_tokens(text: str) -> List[str]:
    """Return integer-looking tokens from a string."""
    return re.findall(r"(?<!\w)[+-]?\d+(?!\w)", normalize_text(text))


def normalized_int_tokens(text: str) -> List[str]:
    """Return integer tokens with leading zeros removed."""
    return int_tokens(normalize_leading_zeros_tokenwise(text))


def word_tokens(text: str) -> List[str]:
    """Return alphanumeric tokens used for simple order/repetition checks."""
    return re.findall(r"[A-Za-z0-9_]+", normalize_text(text))


def delimiter_counts(text: str) -> Counter[str]:
    """Count visible separators that often reveal split/join mistakes."""
    return Counter(ch for ch in normalize_text(text) if ch in " \t,;:|/")


@dataclass(frozen=True)
class Mismatch:
    """Observable properties of one expected/actual output mismatch."""

    expected: str
    actual: str
    compile_failure: bool
    spacing_only: bool
    leading_zero_only: bool
    token_count_changed: bool
    delimiter_shape_changed: bool
    length_changed: bool
    numeric_token_changed: bool
    numeric_width_changed: bool
    order_changed: bool
    repetition_count_changed: bool
    substring_shift_like: bool


def build_mismatch(row: dict[str, str]) -> Mismatch:
    """Compute the mismatch signature used by every category function."""
    test_input = normalize_text(row.get("test_input", ""))
    expected = parse_bytes_literal(row.get("expected_output", ""))
    actual = parse_bytes_literal(row.get("actual_output", ""))
    compile_failure = not test_input and not expected and not actual

    expected_words = word_tokens(expected)
    actual_words = word_tokens(actual)
    expected_nums = int_tokens(expected)
    actual_nums = int_tokens(actual)
    expected_nums_norm = normalized_int_tokens(expected)
    actual_nums_norm = normalized_int_tokens(actual)

    spacing_only = (
        bool(expected)
        and bool(actual)
        and expected != actual
        and strip_all_spaces(expected) == strip_all_spaces(actual)
    )
    leading_zero_only = (
        bool(expected)
        and bool(actual)
        and expected != actual
        and normalize_leading_zeros_tokenwise(expected) == normalize_leading_zeros_tokenwise(actual)
    )
    token_count_changed = len(expected_words) != len(actual_words)
    delimiter_shape_changed = delimiter_counts(expected) != delimiter_counts(actual)
    length_changed = abs(len(expected) - len(actual)) >= 3
    numeric_token_changed = bool(expected_nums or actual_nums) and expected_nums_norm != actual_nums_norm
    numeric_width_changed = (
        len(expected_nums) == len(actual_nums)
        and any(len(left) != len(right) for left, right in zip(expected_nums, actual_nums))
    )
    order_changed = (
        len(expected_words) == len(actual_words)
        and Counter(expected_words) == Counter(actual_words)
        and expected_words != actual_words
    )
    repetition_count_changed = Counter(expected_words) != Counter(actual_words) and bool(
        set(expected_words) & set(actual_words)
    )
    compact_expected = strip_all_spaces(expected)
    compact_actual = strip_all_spaces(actual)
    substring_shift_like = (
        bool(compact_expected)
        and bool(compact_actual)
        and compact_expected != compact_actual
        and (compact_expected in compact_actual or compact_actual in compact_expected)
    )

    return Mismatch(
        expected=expected,
        actual=actual,
        compile_failure=compile_failure,
        spacing_only=spacing_only,
        leading_zero_only=leading_zero_only,
        token_count_changed=token_count_changed,
        delimiter_shape_changed=delimiter_shape_changed,
        length_changed=length_changed,
        numeric_token_changed=numeric_token_changed,
        numeric_width_changed=numeric_width_changed,
        order_changed=order_changed,
        repetition_count_changed=repetition_count_changed,
        substring_shift_like=substring_shift_like,
    )


COBOL_PATTERNS: Dict[str, str] = {
    "pic_9": r"\bPIC\s+9",
    "pic_z": r"\bPIC\s+Z",
    "unstring": r"\bUNSTRING\b",
    "string": r"\bSTRING\b",
    "trim": r"\bFUNCTION\s+TRIM\b|\bSTORED-CHAR-LENGTH\b",
    "divide_giving": r"\bDIVIDE\b[\s\S]*?\bGIVING\b",
    "divide_remainder": r"\bDIVIDE\b[\s\S]*?\bREMAINDER\b",
    "arithmetic_verb": r"\b(ADD|SUBTRACT|MULTIPLY|DIVIDE|COMPUTE)\b",
    "substring": r"\b[A-Z0-9-]+\s*\(\s*\d+\s*:\s*\d+\s*\)",
    "perform_loop": r"\bPERFORM\b[\s\S]*?\b(VARYING|UNTIL)\b",
    "accept": r"\bACCEPT\b",
    "filler": r"\bFILLER\b",
    "occurs": r"\bOCCURS\b",
    "redefines": r"\bREDEFINES\b",
    "search": r"\bSEARCH\b|\bINDEXED\s+BY\b",
    "depending": r"\bDEPENDING\b",
    "sort_call": r"\b(SORT|CALL)\b",
}

C_PATTERNS: Dict[str, str] = {
    "token_input": r"\b(scanf|sscanf|strtok)\s*\(",
    "line_input": r"\b(fgets|gets)\s*\(",
    "string_ops": r"\b(strlen|strcpy|strncpy|strcmp|strcat|memcpy|memset)\s*\(",
}


def regex_features(text: str, patterns: Dict[str, str], *, upper: bool = False) -> Set[str]:
    """Return the names of all regex features present in the source text."""
    haystack = normalize_text(text).upper() if upper else normalize_text(text)
    return {
        name
        for name, pattern in patterns.items()
        if re.search(pattern, haystack, flags=re.MULTILINE | re.DOTALL)
    }


class SourceIndex:
    """Lazy directory index for resolving COBOL and generated C source files."""

    def __init__(self, root: Optional[Path]):
        self.root = root
        self._texts: Dict[str, str] = {}
        self._ready = False

    def _build(self) -> None:
        self._ready = True
        if not self.root or not self.root.is_dir():
            return
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            rel = path.relative_to(self.root).as_posix()
            self._texts[rel] = text
            self._texts[path.name] = text

    def get(self, name_or_suffix: str) -> str:
        """Find source text by exact key or by shortest path suffix."""
        if not self._ready:
            self._build()
        key = name_or_suffix.replace("\\", "/")
        if key in self._texts:
            return self._texts[key]
        matches = sorted((name for name in self._texts if name.endswith(key)), key=len)
        return self._texts[matches[0]] if matches else ""


@dataclass(frozen=True)
class Sources:
    """Source texts and feature sets for one CSV row."""

    cobol_text: str
    c_text: str
    cobol_features: Set[str]
    c_features: Set[str]


def load_sources(row: dict[str, str], cobol_index: SourceIndex, c_index: SourceIndex) -> Sources:
    """Resolve the COBOL file and generated C file belonging to one row."""
    c_file = normalize_text(row["file"])
    cobol_file = re.sub(r"\.c$", ".cob", c_file)
    c_suffix = "/".join(
        [
            normalize_text(row["base_trans_type"]),
            normalize_text(row["model"]),
            c_file,
        ]
    )

    cobol_text = cobol_index.get(cobol_file)
    c_text = c_index.get(c_suffix)
    return Sources(
        cobol_text=cobol_text,
        c_text=c_text,
        cobol_features=regex_features(cobol_text, COBOL_PATTERNS, upper=True),
        c_features=regex_features(c_text, C_PATTERNS),
    )


@dataclass(frozen=True)
class Detection:
    """Result returned by each category detector."""

    matched: bool
    evidence: List[str]


def yes(*evidence: str) -> Detection:
    """Convenience helper for matched category results."""
    return Detection(True, [item for item in evidence if item])


def no() -> Detection:
    """Convenience helper for non-matching category results."""
    return Detection(False, [])


def detect_compile_code_generation(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Compile/code generation category.

    Strategy: the base evaluator writes a row with empty input, expected output,
    and actual output when the generated C file did not compile. This category
    does not need source-feature evidence because the empty row is the failure
    signal.

    Generic examples:
    - input: ``""``; expected: ``""``; actual: ``""``; COBOL: any program; C:
      ``int main(void) { printf("%d", missing); }`` fails because ``missing`` is
      undeclared.
    - input: ``""``; expected: ``""``; actual: ``""``; COBOL: any program; C:
      ``int main(void) { if (x > 0) { return 0; }`` fails because braces are
      unbalanced.
    """
    if mismatch.compile_failure:
        return yes("empty eval row indicates compile failure")
    return no()


def detect_numeric_picture(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Numeric picture/category-width category.

    Strategy: require COBOL numeric picture evidence (``PIC 9`` or ``PIC Z``)
    and a numeric-looking mismatch: leading zeros, changed numeric token values,
    or changed numeric token widths.

    Generic examples:
    - input: ``"7"``; expected: ``"007"``; actual: ``"7"``; COBOL:
      ``01 N PIC 999.``; C: ``printf("%d", n);`` drops fixed-width rendering.
    - input: ``"27"``; expected: ``"0"``; actual: ``"27"``; COBOL:
      ``01 FLAG PIC 9.``; C: assignment or formatting keeps the wrong numeric
      token and width.
    """
    if not (sources.cobol_features & {"pic_9", "pic_z"}):
        return no()
    evidence = []
    if mismatch.leading_zero_only:
        evidence.append("leading-zero-only mismatch")
    if mismatch.numeric_token_changed:
        evidence.append("numeric token value changed")
    if mismatch.numeric_width_changed:
        evidence.append("numeric token width changed")
    if evidence:
        evidence.append("COBOL PIC 9/Z present")
        return yes(*evidence)
    return no()


def detect_string_field(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """String/field semantics category.

    Strategy: require COBOL string/trim evidence and an output shape compatible
    with string splitting, delimiter handling, trimming, or visible-length
    mistakes.

    Generic examples:
    - input: ``"A B C"``; expected: ``"A|B|C"``; actual: ``"A|BC"``; COBOL:
      ``UNSTRING S DELIMITED BY SPACE``; C: delimiter handling joins two fields.
    - input: ``"ABC   "``; expected: ``"ABC"``; actual: ``"ABC   "``; COBOL:
      ``FUNCTION TRIM(S)``; C: output prints the untrimmed buffer.
    """
    if not (sources.cobol_features & {"unstring", "string", "trim"}):
        return no()
    evidence = []
    if mismatch.token_count_changed:
        evidence.append("token count changed")
    if mismatch.delimiter_shape_changed:
        evidence.append("delimiter/spacing shape changed")
    if mismatch.spacing_only:
        evidence.append("whitespace-only mismatch")
    if mismatch.length_changed:
        evidence.append("visible length changed")
    if evidence:
        evidence.append("COBOL STRING/UNSTRING/TRIM feature present")
        return yes(*evidence)
    return no()


def detect_arithmetic_verbs(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Arithmetic verb semantics category.

    Strategy: require COBOL arithmetic verb evidence and a real numeric value
    change. Leading-zero-only mismatches are left to the numeric picture
    category because those are rendering failures, not arithmetic failures.

    Generic examples:
    - input: ``"10 3"``; expected: ``"3"``; actual: ``"-1"``; COBOL:
      ``DIVIDE B INTO A GIVING Q``; C: operands are reversed.
    - input: ``"17 5"``; expected: ``"3 2"``; actual: ``"3 0"``; COBOL:
      ``DIVIDE ... REMAINDER R``; C: quotient is computed but remainder update
      is wrong.
    """
    if not (sources.cobol_features & {"divide_giving", "divide_remainder", "arithmetic_verb"}):
        return no()
    if mismatch.numeric_token_changed and not mismatch.leading_zero_only:
        return yes("numeric token value changed", "COBOL arithmetic verb present")
    return no()


def detect_indexing_iteration(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Indexing/iteration semantics category.

    Strategy: require COBOL substring or PERFORM-loop evidence and an output
    shape compatible with shifted substrings, missing/extra repeated units, or
    off-by-one-style length/token differences.

    Generic examples:
    - input: ``"abcdefghij"``; expected: ``"abcdefghij"``; actual:
      ``"abcdefghi"``; COBOL: ``PERFORM VARYING I FROM 1 BY 1 UNTIL I > 10``;
      C: loop stops one iteration early.
    - input: ``"ABCDE"``; expected: ``"AB"``; actual: ``"BC"``; COBOL:
      ``S(1:2)``; C: substring indexing uses zero/one-based offsets incorrectly.
    """
    if not (sources.cobol_features & {"substring", "perform_loop"}):
        return no()
    evidence = []
    if mismatch.substring_shift_like:
        evidence.append("one compact output is contained in the other")
    if mismatch.repetition_count_changed:
        evidence.append("repeated token counts changed")
    if mismatch.token_count_changed:
        evidence.append("token count changed")
    if mismatch.length_changed:
        evidence.append("length changed")
    if evidence:
        evidence.append("COBOL substring/PERFORM feature present")
        return yes(*evidence)
    return no()


def detect_record_group_layout(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Record/group layout category.

    Strategy: require COBOL record-input/layout evidence (``ACCEPT`` or
    ``FILLER``), generated-C parser evidence (``scanf``, ``strtok``, ``fgets``,
    etc.), and a mismatch shape that looks like field-boundary, spacing,
    delimiter, or fixed-width layout trouble.

    Generic examples:
    - input: ``"12AB"``; expected: ``"12 AB"``; actual: ``"12AB"``; COBOL:
      ``ACCEPT REC`` where ``REC`` is a fixed-width group; C: ``scanf("%s", rec)``
      treats the whole record as one token.
    - input: ``"A   B"``; expected: ``"A   B"``; actual: ``"A B"``; COBOL:
      ``FILLER PIC X(3)``; C: tokenization collapses filler spacing.
    """
    if not (sources.cobol_features & {"accept", "filler"}):
        return no()
    if not (sources.c_features & {"token_input", "line_input"}):
        return no()
    evidence = []
    if mismatch.token_count_changed:
        evidence.append("token count changed")
    if mismatch.delimiter_shape_changed:
        evidence.append("delimiter/spacing shape changed")
    if mismatch.spacing_only:
        evidence.append("whitespace-only mismatch")
    if mismatch.length_changed:
        evidence.append("field/output length changed")
    if evidence:
        evidence.append("COBOL ACCEPT/FILLER and C input parser present")
        return yes(*evidence)
    return no()


def detect_declarative_data_layout(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Declarative data-layout category.

    Strategy: require table/redefinition/search/dependency/sort/call evidence
    and a structural output shape compatible with order, count, or repetition
    mistakes. A numeric value change alone is deliberately not enough here,
    because that would steal too many rows from ``Numeric picture semantics``.

    Generic examples:
    - input: ``"3 1 2 3"``; expected: ``"1 2 3"``; actual: ``"1 2"``; COBOL:
      ``OCCURS 3 TIMES``; C: array iteration misses an element.
    - input: ``"B A C"``; expected: ``"A B C"``; actual: ``"B A C"``; COBOL:
      ``SORT ... ASCENDING KEY``; C: records are emitted unsorted.
    """
    if not (sources.cobol_features & {"occurs", "redefines", "search", "depending", "sort_call"}):
        return no()
    evidence = []
    if mismatch.order_changed:
        evidence.append("same tokens in different order")
    if mismatch.repetition_count_changed:
        evidence.append("repeated token counts changed")
    if mismatch.token_count_changed:
        evidence.append("token count changed")
    if evidence:
        evidence.append("COBOL OCCURS/REDEFINES/SEARCH/DEPENDING/SORT/CALL feature present")
        return yes(*evidence)
    return no()


def detect_unclassified_mismatch(row: dict[str, str], mismatch: Mismatch, sources: Sources) -> Detection:
    """Fallback category for mismatches without enough category-specific evidence.

    Generic examples:
    - input: ``"case1"``; expected: ``"Yes"``; actual: ``"No"``; COBOL/C
      snippets do not expose a stricter matched feature.
    - input: ``"case2"``; expected: ``"Case #1"``; actual: ``"Case #2"``; the
      mismatch is real but not tied to one of the previous source-pattern rules.
    """
    if mismatch.compile_failure:
        return no()
    return yes("no stricter category matched")


@dataclass(frozen=True)
class Category:
    """A primary category, its explanation, and its detector function."""

    name: str
    description: str
    strategy: str
    examples: str
    detector: Callable[[dict[str, str], Mismatch, Sources], Detection]


CATEGORIES: Sequence[Category] = (
    Category(
        "Compile/code generation",
        "The generated C did not compile or was structurally unusable.",
        "Empty base-eval input/expected/actual row.",
        "input='', expected='', actual='', C='printf(\"%d\", missing);' fails because missing is undeclared",
        detect_compile_code_generation,
    ),
    Category(
        "Numeric picture semantics",
        "COBOL numeric rendering, field width, leading-zero, or PIC 9/Z semantics were not reproduced.",
        "COBOL PIC 9/Z plus leading-zero, numeric-token, or numeric-width mismatch.",
        "input='7', expected='007', actual='7', COBOL='01 N PIC 999.', C='printf(\"%d\", n);'",
        detect_numeric_picture,
    ),
    Category(
        "String/field semantics",
        "COBOL STRING, UNSTRING, TRIM, delimiter, or visible-field-length behavior was not reproduced.",
        "COBOL STRING/UNSTRING/TRIM plus token, delimiter, whitespace, or length mismatch.",
        "input='A B C', expected='A|B|C', actual='A|BC', COBOL='UNSTRING S DELIMITED BY SPACE', C='strtok(...) joins fields'",
        detect_string_field,
    ),
    Category(
        "Arithmetic verb semantics",
        "COBOL arithmetic verbs such as ADD, SUBTRACT, MULTIPLY, DIVIDE, GIVING, or REMAINDER were mapped incorrectly.",
        "COBOL arithmetic verb plus a real numeric value mismatch.",
        "input='10 3', expected='3', actual='-1', COBOL='DIVIDE B INTO A GIVING Q', C='operands are reversed'",
        detect_arithmetic_verbs,
    ),
    Category(
        "Declarative data layout",
        "COBOL OCCURS, REDEFINES, SEARCH, DEPENDING, SORT, or CALL behavior was modeled incompletely.",
        "Declarative COBOL feature plus structural order/count/repetition mismatch; numeric value changes alone do not match.",
        "input='3 1 2 3', expected='1 2 3', actual='1 2', COBOL='OCCURS 3 TIMES', C='loop misses one array element'",
        detect_declarative_data_layout,
    ),
    Category(
        "Indexing/iteration semantics",
        "COBOL substring, 1-based indexing, or PERFORM loop semantics were transferred incorrectly.",
        "COBOL substring/PERFORM plus shifted, repeated, length, or token-count mismatch.",
        "input='ABCDE', expected='AB', actual='BC', COBOL='S(1:2)', C='substring starts at the wrong offset'",
        detect_indexing_iteration,
    ),
    Category(
        "Record/group layout",
        "COBOL record, group-field, ACCEPT, or FILLER layout was parsed or emitted too loosely in C.",
        "COBOL ACCEPT/FILLER plus C input-parser feature plus field-boundary/spacing/token/length mismatch.",
        "input='12AB', expected='12 AB', actual='12AB', COBOL='ACCEPT REC' fixed-width group, C='scanf(\"%s\", rec)'",
        detect_record_group_layout,
    ),
    Category(
        "Unclassified mismatch",
        "The row failed, but the source-plus-mismatch rules did not identify a stronger category.",
        "Non-empty mismatch where no stricter category matched.",
        "input='case1', expected='Yes', actual='No', no stricter source-plus-mismatch rule matched",
        detect_unclassified_mismatch,
    ),
)


def read_rows(path: Path) -> List[dict[str, str]]:
    """Read the base-eval CSV and return dictionaries for all rows."""
    bump_csv_field_limit()
    encodings = ("utf-8", "utf-8-sig", "latin-1")
    last_error: Optional[Exception] = None
    for encoding in encodings:
        try:
            with path.open(newline="", encoding=encoding, errors="replace") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    raise RuntimeError(f"CSV has no header: {path}")
                missing = set(BASE_COLUMNS) - set(reader.fieldnames)
                if missing:
                    raise RuntimeError(f"CSV missing required columns: {sorted(missing)}")
                return [{key: normalize_text(row.get(key, "")) for key in BASE_COLUMNS} for row in reader]
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Could not read CSV {path}: {last_error}")


def classify_row(row: dict[str, str], sources: Sources) -> tuple[Category, Detection]:
    """Return the first matching category and the evidence for one row."""
    mismatch = build_mismatch(row)
    for category in CATEGORIES:
        detection = category.detector(row, mismatch, sources)
        if detection.matched:
            return category, detection
    raise AssertionError("fallback category should always match non-compile mismatches")


def prompt_label(base_trans_type: str) -> str:
    """Return a compact display label for the input translation family."""
    if base_trans_type.startswith("codenet"):
        return "codenet"
    return base_trans_type or "<missing>"


def prompt_sort_key(base_trans_type: str) -> tuple[int, str]:
    """Keep the expected prompt/input families in a stable display order."""
    order = {"base": 0, "llm_10": 1, "codenet": 2, "codenet_sample": 2}
    label = prompt_label(base_trans_type)
    return order.get(base_trans_type, order.get(label, 99)), label


def wrap_cell(value: object, width: int) -> List[str]:
    """Wrap one table cell to a fixed display width."""
    text = normalize_text(value)
    if not text:
        return [""]
    return textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False) or [""]


def print_aligned_table(headers: Sequence[str], rows: Sequence[Sequence[object]], widths: Sequence[int]) -> None:
    """Print a wrapped ASCII table with stable column widths."""
    separator = "+-" + "-+-".join("-" * width for width in widths) + "-+"

    def print_row(values: Sequence[object]) -> None:
        wrapped = [wrap_cell(value, width) for value, width in zip(values, widths)]
        height = max(len(cell_lines) for cell_lines in wrapped)
        for index in range(height):
            parts = [
                (cell_lines[index] if index < len(cell_lines) else "").ljust(width)
                for cell_lines, width in zip(wrapped, widths)
            ]
            print("| " + " | ".join(parts) + " |")

    print(separator)
    print_row(headers)
    print(separator)
    for row in rows:
        print_row(row)
    print(separator)


def print_count_table(
    prompt: str,
    programs_in_prompt: Set[str],
    programs_by_category: Dict[str, Set[str]],
    evidence_by_category: Dict[str, Counter[str]],
) -> None:
    """Print one program-count table for a single ``base_trans_type``."""
    title = f"Error Taxonomy Counts: {prompt_label(prompt)}"
    print(title)
    print("=" * len(title))
    print(f"Programs with failures: {len(programs_in_prompt)}")
    rows = []
    for category in CATEGORIES:
        evidence = ", ".join(
            label for label, _ in evidence_by_category[category.name].most_common(3)
        )
        rows.append((category.name, len(programs_by_category[category.name]), evidence))
    print_aligned_table(
        ("Category", "Programs", "Common evidence"),
        rows,
        (30, 8, 76),
    )
    print()


def print_description_table() -> None:
    """Print category descriptions and the rule strategy for each category."""
    print("Category Descriptions")
    print("=====================")
    rows = [
        (category.name, category.description, category.strategy, category.examples)
        for category in CATEGORIES
    ]
    print_aligned_table(
        ("Category", "Description", "Detection strategy", "Example"),
        rows,
        (26, 40, 42, 54),
    )
    print()


def default_paths() -> tuple[Path, Path, Path]:
    """Return default paths for the SEDCoT repository layout."""
    translate_dir = Path(__file__).resolve().parent
    translations_dir = translate_dir.parent
    return (
        translations_dir / "llm_c" / "base_trans_eval.csv",
        translations_dir / "cobol",
        translations_dir / "llm_c",
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Load data, classify every failing row, and print the two output tables."""
    default_csv, default_cobol, default_c = default_paths()
    parser = argparse.ArgumentParser(description="Flat source-plus-mismatch error taxonomy")
    parser.add_argument("--csv", default=str(default_csv), help="base_trans_eval.csv path")
    parser.add_argument("--cobol-source", default=str(default_cobol), help="COBOL source directory")
    parser.add_argument("--c-source", default=str(default_c), help="Generated C source root")
    args = parser.parse_args(argv)

    rows = read_rows(Path(args.csv))
    cobol_index = SourceIndex(Path(args.cobol_source))
    c_index = SourceIndex(Path(args.c_source))

    prompts: Set[str] = set()
    programs_by_prompt: Dict[str, Set[str]] = defaultdict(set)
    programs_by_prompt_category: Dict[str, Dict[str, Set[str]]] = defaultdict(lambda: defaultdict(set))
    evidence_by_prompt_category: Dict[str, Dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))

    for row in rows:
        sources = load_sources(row, cobol_index, c_index)
        category, detection = classify_row(row, sources)
        prompt = normalize_text(row["base_trans_type"])
        program = Path(row["file"]).stem
        prompts.add(prompt)
        programs_by_prompt[prompt].add(program)
        programs_by_prompt_category[prompt][category.name].add(program)
        evidence_by_prompt_category[prompt][category.name].update(detection.evidence)

    print(f"Using CSV:          {Path(args.csv)}")
    print(f"Using COBOL source: {Path(args.cobol_source)}")
    print(f"Using C source:     {Path(args.c_source)}")
    print()
    for prompt in sorted(prompts, key=prompt_sort_key):
        print_count_table(
            prompt,
            programs_by_prompt[prompt],
            programs_by_prompt_category[prompt],
            evidence_by_prompt_category[prompt],
        )
    print_description_table()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
