"""Checks the suite without any port: every file and case against the contract in
``../cases/README.md`` and the formats below; each value against the shapes the README states; a
writer's reason only where a value is written; the README's tables of families, capabilities and
limits; its table of the working group's tests against the files carried in
``../structured-field-tests/``, and those files against the digests ``SOURCES.txt`` gives; that
the suite is as ``write_cases.py`` writes it, with no file it does not write; that the README's
table of choices names, row by row, exactly the cases ``write_cases.choices`` finds resting on each;
that its table of the writer's reasons lists each, those no case states among them; that its list
of the spellings out of bounds is the suite's; that every ``value`` case is written or refused as
this checker's own write of section 4.1 under the case's options answers, its count among it; and
that the three writers refuse for the reasons listed and no other, each that no case states past
its bound alone. Exits 1 on any fault, naming each.

usage: check.py [--cases DIR]

Given ``--cases``, it checks that directory and not the hub's, and in place of the comparison of
files with the writer, compares each case with the case of its id the writer derives, naming each
that differs: it is how a copy with planted faults is checked.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import inspect
import re
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import httpwg  # noqa: E402
import ltr8cases as lc  # noqa: E402
import machine  # noqa: E402
import steps  # noqa: E402
import write_cases  # noqa: E402

INT64 = 2**63
INTEGER = re.compile(r"-?(0|[1-9][0-9]*)")
DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)\.(0|[0-9]*[1-9])")
HEX = re.compile(r"([0-9a-f]{2})*")


def an_integer(v) -> str | None:
    if not isinstance(v, str) or not INTEGER.fullmatch(v) or v == "-0":
        return "no integer written in its shortest decimal form"
    return None if -INT64 <= int(v) < INT64 else "an integer no 64 bits hold"


def a_decimal(v) -> str | None:
    if not isinstance(v, str) or not DECIMAL.fullmatch(v) or v == "-0.0":
        return "no decimal written in its shortest form with a point"
    return None


BARE = {
    "integer": an_integer,
    "decimal": a_decimal,
    "string": lc.text_fault,
    "token": lc.text_fault,
    "byte_sequence": lambda v: None if isinstance(v, str) and HEX.fullmatch(v) else "no base16",
    "boolean": lc.a_bool,
    "date": an_integer,
    "display_string": lc.text_fault,
}


def bare(v) -> str | None:
    if not isinstance(v, dict) or len(v) != 1 or next(iter(v)) not in BARE:
        return f"no bare item: {str(v)[:60]}"
    kind = next(iter(v))
    fault = BARE[kind](v[kind])
    return f"{kind}: {fault}" if fault else None


def entries(v, value_check) -> str | None:
    """An ordered map: an array of key and value, no key given twice."""
    if not isinstance(v, list):
        return "no array of keys and values"
    seen = []
    for entry in v:
        if not isinstance(entry, dict) or sorted(entry) != ["key", "value"]:
            return "an entry of no key and value"
        fault = lc.text_fault(entry["key"]) or value_check(entry["value"])
        if fault:
            return fault
        if entry["key"] in seen:
            return "a key given twice"
        seen.append(entry["key"])
    return None


def parameters(v) -> str | None:
    return entries(v, bare)


def item(v) -> str | None:
    if not isinstance(v, dict) or sorted(v) != ["bare_item", "parameters"]:
        return "no item"
    return bare(v["bare_item"]) or parameters(v["parameters"])


def member(v) -> str | None:
    if isinstance(v, dict) and "inner_list" in v:
        if sorted(v) != ["inner_list", "parameters"] or not isinstance(v["inner_list"], list):
            return "no inner list"
        return next(filter(None, map(item, v["inner_list"])), None) or parameters(v["parameters"])
    return item(v)


def a_list(v) -> str | None:
    if not isinstance(v, list):
        return "no array of members"
    return next(filter(None, map(member, v)), None)


def a_dictionary(v) -> str | None:
    return entries(v, member)


# This checker's own write of a value, by section 4.1 and the README's rule of a write, apart from
# both of write_cases.py's means: the value as the case states it, never a Python value made by
# write_cases.py. It is ``write`` of each format, so that the shared checker holds every ``value``
# case to it, both ways. It answers every value of the shape, under every options, and returns.

DEFAULT_MOST = 32_768  # the README's The options, apart from write_cases.MAX_LENGTH
GREATEST_MOST = 262_144
BYTE_SEQUENCE_MOST = 134_217_728  # octets; the README's row of BYTE_SEQUENCE_SIZE
KEY_FIRST = frozenset("abcdefghijklmnopqrstuvwxyz*")
KEY_LATER = KEY_FIRST | frozenset("0123456789_-.")
LETTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
TOKEN_LATER = LETTERS | frozenset("0123456789!#$%&'*+-.^_`|~:/")
RANGE = 10**15  # an Integer's and a Date's magnitude is less than this
NO_PARSER = ("reason", "no parser: the options make none, and a value states no such options")


class Unwritable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def chars(v) -> str:
    """A text value of the contract as a Python string: an array of code points is joined."""
    return v if isinstance(v, str) else "".join(map(chr, v))


def own_key(v) -> str:
    k = chars(v)
    if not k or k[0] not in KEY_FIRST or any(c not in KEY_LATER for c in k):
        raise Unwritable("KEY")
    return k


def own_decimal(v: str) -> str:
    thousandths = round(Fraction(v) * 1000)  # half to even, as section 4.1.5 rounds
    units, places = divmod(abs(thousandths), 1000)
    if units >= 10**12:
        raise Unwritable("DECIMAL_RANGE")
    sign = "-" if thousandths < 0 else ""
    return f"{sign}{units}." + (str(places).rjust(3, "0").rstrip("0") or "0")


def own_bare(bare: dict) -> str:
    ((kind, v),) = bare.items()
    if kind == "integer":
        if abs(int(v)) >= RANGE:
            raise Unwritable("INTEGER_RANGE")
        return str(int(v))
    if kind == "date":
        if abs(int(v)) >= RANGE:
            raise Unwritable("DATE_RANGE")
        return "@" + str(int(v))
    if kind == "decimal":
        return own_decimal(v)
    if kind == "string":
        t = chars(v)
        if any(not 0x20 <= ord(c) <= 0x7E for c in t):
            raise Unwritable("STRING_CHARACTER")
        return '"' + "".join("\\" + c if c in '"\\' else c for c in t) + '"'
    if kind == "token":
        t = chars(v)
        if not t or (t[0] not in LETTERS and t[0] != "*") or any(c not in TOKEN_LATER for c in t):
            raise Unwritable("TOKEN")
        return t
    if kind == "byte_sequence":
        if len(v) // 2 > BYTE_SEQUENCE_MOST:
            raise Unwritable("BYTE_SEQUENCE_SIZE")
        return ":" + binascii.b2a_base64(binascii.unhexlify(v), newline=False).decode() + ":"
    if kind == "boolean":
        return "?1" if v else "?0"
    t = chars(v)
    if any(0xD800 <= ord(c) <= 0xDFFF for c in t):
        raise Unwritable("DISPLAY_STRING_SCALAR")
    raw = t.encode("utf-8")
    return (
        '%"'
        + "".join(chr(o) if 0x20 <= o <= 0x7E and o not in b'%"' else f"%{o:02x}" for o in raw)
        + '"'
    )


def own_parameters(entries: list) -> str:
    out = ""
    for e in entries:
        out += ";" + own_key(e["key"])
        if e["value"] != {"boolean": True}:
            out += "=" + own_bare(e["value"])
    return out


def own_member(m: dict) -> str:
    if "inner_list" in m:
        return (
            "(" + " ".join(map(own_member, m["inner_list"])) + ")" + own_parameters(m["parameters"])
        )
    return own_bare(m["bare_item"]) + own_parameters(m["parameters"])


def own_text(fmt: str, value) -> str:
    if fmt == "item":
        return own_member(value)
    if fmt == "list":
        return ", ".join(map(own_member, value))
    out = []
    for m in value:
        name = own_key(m["key"])
        if m["value"].get("bare_item") == {"boolean": True}:
            out.append(name + own_parameters(m["value"]["parameters"]))
        else:
            out.append(name + "=" + own_member(m["value"]))
    return ", ".join(out)


def own_write(fmt: str):
    """The write of ``fmt``: a writer's reason first, then the text's length as a read of it would
    be judged, ``min_length`` and then ``max_length``, with the count of its code points."""

    def write(value, options) -> tuple:
        if not isinstance(options, dict) or set(options) - {"min_length", "max_length"}:
            return NO_PARSER
        figures = [options.get(n) for n in ("min_length", "max_length")]
        if any(f is not None and type(f) is not int for f in figures):
            return NO_PARSER
        least = 0 if figures[0] is None else figures[0]
        most = DEFAULT_MOST if figures[1] is None else figures[1]
        if not (1 <= most <= GREATEST_MOST and 0 <= least <= most):
            return NO_PARSER
        try:
            text = own_text(fmt, value)
        except Unwritable as refused:
            return ("reason", refused.reason)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            return ("reason", f"no value of the shape: {type(e).__name__}")
        count = len(text)  # section 4.1 writes ASCII alone, one code point a character
        if count < least:
            return ("constraint", "min_length", count)
        if count > most:
            return ("constraint", "max_length", count)
        return ("written", text)

    return write


OPTIONS = dict.fromkeys(write_cases.LENGTHS, lc.an_int(-lc.LARGEST))
SPEC = lc.Spec(
    {
        name: lc.Format(
            name,
            writes=True,
            octets=True,
            written=True,
            options=OPTIONS,
            reasons=dict.fromkeys(write_cases.READ_REASONS, True),
            write_reasons=frozenset(write_cases.WRITE_REASONS + write_cases.UNSTATED_WRITE_REASONS),
            constraints=frozenset(OPTIONS),
            defaults=frozenset({"max_length"}),
            value=value,
            options_refused=True,
            write=own_write(name),
        )
        for name, value in (("list", a_list), ("dictionary", a_dictionary), ("item", item))
    }
)


def the_cases(path: Path) -> list[dict]:
    """The cases of a file that are objects. What is wrong with the rest, a file that is no object
    or a ``cases`` that is no list among it, is the shared check's to say."""
    data = lc.read_file(path, [])
    found = data.get("cases") if isinstance(data, dict) else None
    return [c for c in found if isinstance(c, dict)] if isinstance(found, list) else []


def case_faults(cases_dir: Path) -> list[str]:
    """What the README says that the contract leaves to the hub: a writer's reason refuses only a
    value, and a reason of the reader alone refuses only a text."""
    faults = []
    for path in lc.family_files(cases_dir):
        for case in the_cases(path):
            refused = case.get("refused")
            reason = refused.get("reason") if isinstance(refused, dict) else None
            if not isinstance(reason, str):
                continue
            if "value" in case and reason not in write_cases.WRITE_REASONS:
                faults.append(f"{path.name}: {case.get('id')}: a value refused for {reason}")
            if "value" not in case and reason not in write_cases.READ_REASONS:
                faults.append(f"{path.name}: {case.get('id')}: a text refused for {reason}")
    return faults


WRITER_TABLE = "| Reason | Of | What is wrong |"


def writer_faults(readme: Path) -> list[str]:
    """The README's table of the writer's reasons against those the writer knows: the ones cases
    state, and those no case can state, which no case is refused for."""
    lines = readme.read_text(encoding="utf-8").splitlines()
    if WRITER_TABLE not in lines:
        return ["README.md: no table of the writer's reasons"]
    listed = []
    for line in lines[lines.index(WRITER_TABLE) + 2 :]:
        if not line.startswith("|"):
            break
        listed += lc.names_in(line.split("|")[1])[:1]
    known = set(write_cases.WRITE_REASONS) | set(write_cases.UNSTATED_WRITE_REASONS)
    return [
        f"README.md: the writer's reason {name} is {'not listed' if name in known else 'unknown'}"
        for name in sorted(known ^ set(listed))
    ]


# The writer's reasons no case states, each with its bound: the figure, the name of the constant
# that holds it in steps.py and in machine.py, the bare item of n octets, and its text.
UNSTATED_BOUNDS = {
    "BYTE_SEQUENCE_SIZE": (
        134_217_728,
        "BYTE_SEQUENCE_MOST",
        lambda n: {"byte_sequence": "00" * n},
        lambda n: ":" + base64.b64encode(bytes(n)).decode("ascii") + ":",
    ),
}
SMALL = 3  # the bound each writer is held to for the run, in place of its own


def places(bare: dict) -> list[tuple[str, object]]:
    """A bare item where a value can hold one: an Item, a parameter, a List's member, an Inner
    List's item and a Dictionary's member."""
    one = write_cases.item(bare)
    return [
        ("item", one),
        ("item", write_cases.item({"integer": "1"}, [("a", bare)])),
        ("list", [one]),
        ("list", [{"inner_list": [one], "parameters": []}]),
        ("dictionary", [{"key": "a", "value": one}]),
    ]


GIVEN = {
    "steps.py": (lambda: inspect.getsource(steps.Writer), r'Refused\("([A-Z0-9_]+)", None\)'),
    "machine.py": (lambda: inspect.getsource(machine), r'Stop\("([A-Z0-9_]+)"\)'),
    "check.py": (
        lambda: "".join(inspect.getsource(f) for f in (own_key, own_decimal, own_bare)),
        r'Unwritable\("([A-Z0-9_]+)"\)',
    ),
}


def bound_faults(readme: Path) -> list[str]:
    """The three writers, write_cases.py's two and this checker's own, against the README's
    writer's reasons: each refuses for the reasons listed and no other. Each reason no case states
    has a bound, a figure each writer holds and the README's row states; with the bound set small
    for the run, each writes a value at it, as the others do, and refuses one and two past it for
    that reason, wherever the value stands."""
    listed = set(write_cases.WRITE_REASONS) | set(write_cases.UNSTATED_WRITE_REASONS)
    faults = []
    for name, (source, refusal) in GIVEN.items():
        given = set(re.findall(refusal, source()))
        faults += [
            f"{name}: the writer gives {r}, which is not listed" for r in sorted(given - listed)
        ]
        faults += [
            f"{name}: the writer never gives {r}, which is listed" for r in sorted(listed - given)
        ]
    unstated = set(write_cases.UNSTATED_WRITE_REASONS)
    faults += [
        f"check.py: {r} is listed with no bound to hold it to"
        for r in sorted(unstated - set(UNSTATED_BOUNDS))
    ]
    faults += [
        f"check.py: {r} has a bound and is not listed"
        for r in sorted(set(UNSTATED_BOUNDS) - unstated)
    ]
    stated = set(write_cases.READ_REASONS) | set(write_cases.WRITE_REASONS)
    faults += [f"check.py: {r} is no case's and a case's reason" for r in sorted(unstated & stated)]
    lines = readme.read_text(encoding="utf-8").splitlines()
    rows = {}
    for line in lines[lines.index(WRITER_TABLE) + 2 :] if WRITER_TABLE in lines else []:
        if not line.startswith("|"):
            break
        rows.update(dict.fromkeys(lc.names_in(line.split("|")[1])[:1], line))
    for reason, (figure, constant, bare, text) in UNSTATED_BOUNDS.items():
        if f"{figure:,}" not in rows.get(reason, ""):
            faults.append(f"README.md: the row of {reason} does not state {figure:,}")
        modules = (steps, machine, sys.modules[__name__])
        held = [getattr(m, constant, None) for m in modules]
        faults += [
            f"{Path(m.__file__).name}: {constant} is {value}, not {figure}"
            for m, value in zip(modules, held, strict=True)
            if value != figure
        ]
        try:
            for m in modules:
                setattr(m, constant, SMALL)
            for n in (SMALL, SMALL + 1, SMALL + 2):
                for fmt, value in places(bare(n)):
                    one = write_cases.write_answer(fmt, value)
                    other = write_cases.machine_write(fmt, value)
                    own = own_write(fmt)(value, {})
                    own = ("refused", own[1]) if own[0] == "reason" else own
                    want = ("refused", reason) if n > SMALL else ("written", one[1])
                    if (
                        one != want
                        or other != want
                        or own != want
                        or (n == SMALL and text(n) not in one[1])
                    ):
                        faults.append(
                            f"{reason}: a {fmt} of {n} octets under a bound of {SMALL}: steps.py"
                            f" answers {one}, machine.py {other}, check.py {own}"
                        )
        finally:
            for m, value in zip(modules, held, strict=True):
                setattr(m, constant, value)
    return faults


def section(lines: list[str], heading: str) -> list[str]:
    if heading not in lines:
        return []
    start = lines.index(heading) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start:end]


def working_group_faults(readme: Path) -> list[str]:
    """The README's table of the working group's files against what each holds, and each carried
    file against the digest ``SOURCES.txt`` gives it."""
    faults = []
    lines = readme.read_text(encoding="utf-8").splitlines()
    if "## The working group's tests" not in lines:
        return ["README.md: no section The working group's tests"]
    rows = lc.table_rows(section(lines, "## The working group's tests"), "File") or []
    listed = {}
    for cells in rows:
        name = re.fullmatch(r"`([^`]+)\.json`", cells[0])
        if name and len(cells) == 5:
            listed[name[1]] = tuple(int(c.replace(",", "")) for c in cells[1:4])
        elif cells[0] == "All" and len(cells) == 5:
            listed["All"] = tuple(int(c.replace(",", "")) for c in cells[1:4])
        else:
            faults.append(f"README.md: a row of the working group's tests unread: {cells[:1]}")
    counts = httpwg.counts()
    counts["All"] = tuple(sum(row[k] for row in counts.values()) for k in range(3))
    for name in sorted(set(counts) | set(listed)):
        if listed.get(name) != counts.get(name):
            faults.append(
                f"README.md: {name}.json holds {counts.get(name)}, not {listed.get(name)}"
            )
    sources = (httpwg.CARRIED / "SOURCES.txt").read_text(encoding="ascii").splitlines()
    digests = dict(re.findall(r"^([0-9a-f]{64})  (\S+)$", "\n".join(sources), re.MULTILINE))
    carried = {
        p.relative_to(httpwg.CARRIED).as_posix()
        for p in httpwg.CARRIED.rglob("*")
        if p.is_file() and p.name != "SOURCES.txt"
    }
    for name in sorted(carried | set(digests.values())):
        path = httpwg.CARRIED / name
        digest = next((d for d, n in digests.items() if n == name), None)
        if digest is None:
            faults.append(f"structured-field-tests/{name}: carried and no digest in SOURCES.txt")
        elif not path.is_file():
            faults.append(f"structured-field-tests/{name}: in SOURCES.txt and not carried")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            faults.append(f"structured-field-tests/{name}: not the bytes SOURCES.txt names")
    return faults


def choice_faults(readme: Path) -> list[str]:
    """The README's table of choices against the ids each choice decides, row by row in the order
    ``write_cases.CHOICES`` gives them."""
    rows: list[list[str]] = []
    lines = readme.read_text(encoding="utf-8").splitlines()
    for line in section(lines, lc.CHOICES):
        if line.startswith("| ") and not set(line) <= set("|- "):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells[-1] != "Cases":
                rows.append(re.findall(r"`([^`]+)`", cells[-1]))
    found = write_cases.choices()
    if len(rows) != len(found):
        return [f"README.md: {len(rows)} choices listed, not {len(found)}"]
    return [
        f"README.md: the choice {name} names {sorted(set(listed) ^ set(ids))[:5]} wrongly"
        for listed, (name, ids) in zip(rows, found.items(), strict=True)
        if sorted(listed) != sorted(ids)
    ]


def spelled_faults(cases_dir: Path) -> list[str]:
    """The README's list of the spellings out of bounds, under A write, against the accepted cases
    whose ``written`` breaks a bound of a length of the case, set or by the default, both ways."""
    lines = (cases_dir / "README.md").read_text(encoding="utf-8").splitlines()
    text = " ".join(section(lines, "## A write"))
    # The list is the ids between "both ways:" and the sentence after it, "The last is".
    start = text.find("both ways: ")
    end = text.find(". The last is", start)
    listed = set(re.findall(r"`([a-z0-9.-]+)`", text[start:end])) if 0 <= start < end else set()
    defaults = {name: (DEFAULT_MOST, frozenset()) for name in SPEC.formats}
    found = set()
    for path in lc.family_files(cases_dir):
        for case in the_cases(path):
            fmt = case.get("format")
            fmt = SPEC.formats.get(fmt) if isinstance(fmt, str) else None
            if fmt is not None and lc.written_refusal(case, fmt, defaults) is not None:
                found.add(str(case.get("id")))
    if not listed:
        return ["README.md: A write lists no spellings out of bounds"]
    return [
        f"README.md: {cid} is {'a spelling out of bounds not listed' if cid in found else 'listed'}"
        f"{'' if cid in found else ', and no spelling out of bounds'}"
        for cid in sorted(found ^ listed)
    ]


def derived_faults(cases_dir: Path) -> list[str]:
    """Each case of a directory against the case of its id that ``write_cases.py`` derives, by its
    two means: so that ``--cases`` names each case whose answer differs, a planted one among them,
    and each id that is the writer's and missing, or no id of the writer's."""
    derived = {c["id"]: c for f in write_cases.families()[0] for c in f.cases}
    faults, seen = [], set()
    for path in lc.family_files(cases_dir):
        for case in the_cases(path):
            cid = case.get("id")
            if not isinstance(cid, str):
                faults.append(f"{path.name}: a case whose id is no string: {cid!r}"[:200])
                continue
            seen.add(cid)
            if cid not in derived:
                faults.append(f"{path.name}: {cid}: no case of that id is derived")
            elif case != derived[cid]:
                keys = sorted(
                    k for k in set(case) | set(derived[cid]) if case.get(k) != derived[cid].get(k)
                )
                faults.append(f"{path.name}: {cid}: differs from the case derived, in {keys}")
    faults += [f"{cid}: derived, and not in {cases_dir}" for cid in sorted(set(derived) - seen)]
    return faults


def stray_faults(cases_dir: Path) -> list[str]:
    return [
        f"{p.name}: in the suite, and not written by write_cases.py"
        for p in write_cases.stray(cases_dir, write_cases.families()[0])
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cases", type=Path)
    args = parser.parse_args()
    cases = args.cases or HERE.parent / "cases"
    readme = cases / "README.md"
    checks = [
        (case_faults, cases),
        (working_group_faults, readme),
        (writer_faults, readme),
        (bound_faults, readme),
        (spelled_faults, cases),
    ]
    checks += [(derived_faults, cases)] if args.cases else []
    checks += [] if args.cases else [(choice_faults, readme), (stray_faults, cases)]
    faults: list[str] = []
    for check, where in checks:
        # Whatever an odd file makes one check raise is a fault of the suite, named with the
        # check, and the other checks go on.
        try:
            faults += check(where)
        except Exception as e:
            faults.append(f"{check.__name__} cannot go on: {type(e).__name__} {e}")
    for fault in faults:
        print(fault)
    # The contract's checks run whatever the hub's found, so that every fault is named.
    # Given the hub's faults, its last line counts them with its own.
    status = 0
    try:
        lc.main_check(SPEC, cases, None if args.cases else write_cases.families, faults)
    except SystemExit as stop:
        status = 1 if stop.code else 0
    except Exception as e:
        print(f"the shared check cannot go on: {type(e).__name__} {e}")
        status = 1
    sys.exit(1 if faults else status)


if __name__ == "__main__":
    main()
