"""Checks the suite without any port: every file and case against the contract in
``../cases/README.md`` and the formats below; each value against the shapes the README states; a
writer's reason only where a value is written; the README's tables of families, capabilities and
limits; its table of the working group's tests against the files carried in
``../structured-field-tests/``, and those files against the digests ``SOURCES.txt`` gives; that
the suite is as ``write_cases.py`` writes it, with no file it does not write; that the README's
table of choices names, row by row, exactly the cases ``write_cases.choices`` finds resting on each;
that its table of the writer's reasons lists each, those no case states among them; and that both
writers refuse for the reasons listed and no other, each that no case states past its bound alone.
Exits 1 on any fault, naming each.

usage: check.py [--cases DIR]

Given ``--cases``, it checks that directory and not the hub's, and skips the comparison with the
writer: it is how a copy with planted faults is checked.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import re
import sys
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


OPTIONS = dict.fromkeys(write_cases.LENGTHS, lc.an_int(-lc.LARGEST))
REASONS = {
    **dict.fromkeys(write_cases.READ_REASONS, True),
    **{r: False for r in write_cases.WRITE_REASONS if r not in write_cases.READ_REASONS},
}
SPEC = lc.Spec(
    {
        name: lc.Format(
            name,
            writes=True,
            octets=True,
            written=True,
            options=OPTIONS,
            reasons=REASONS,
            constraints=frozenset(OPTIONS),
            defaults=frozenset({"max_length"}),
            value=value,
            options_refused=True,
        )
        for name, value in (("list", a_list), ("dictionary", a_dictionary), ("item", item))
    }
)


def case_faults(cases_dir: Path) -> list[str]:
    """What the README says that the contract leaves to the hub: a writer's reason refuses only a
    value, and a reason of the reader alone refuses only a text."""
    faults = []
    for path in lc.family_files(cases_dir):
        data = lc.read_file(path, [])
        for case in data["cases"] if data else []:
            reason = case.get("refused", {}).get("reason")
            if reason is None:
                continue
            if "value" in case and reason not in write_cases.WRITE_REASONS:
                faults.append(f"{path.name}: {case['id']}: a value refused for {reason}")
            if "value" not in case and reason not in write_cases.READ_REASONS:
                faults.append(f"{path.name}: {case['id']}: a text refused for {reason}")
    return faults


WRITER_TABLE = "| Reason | What the writer refuses |"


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
}


def bound_faults(readme: Path) -> list[str]:
    """Both writers against the README's writer's reasons: each refuses for the reasons listed and
    no other. Each reason no case states has a bound, a figure both writers hold and the README's
    row states; with the bound set small for the run, each writes a value at it, as the other does,
    and refuses one and two past it for that reason, wherever the value stands."""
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
        modules = (steps, machine)
        held = [getattr(m, constant, None) for m in modules]
        faults += [
            f"{m.__name__}.py: {constant} is {value}, not {figure}"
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
                    want = ("refused", reason) if n > SMALL else ("written", one[1])
                    if one != want or other != want or (n == SMALL and text(n) not in one[1]):
                        faults.append(
                            f"{reason}: a {fmt} of {n} octets under a bound of {SMALL}: steps.py"
                            f" answers {one}, machine.py {other}"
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
    faults = case_faults(cases) + working_group_faults(cases / "README.md")
    faults += writer_faults(cases / "README.md") + bound_faults(cases / "README.md")
    if not args.cases:
        faults += choice_faults(cases / "README.md") + stray_faults(cases)
    for fault in faults:
        print(fault)
    if faults:
        sys.exit(1)
    lc.main_check(SPEC, cases, None if args.cases else write_cases.families)


if __name__ == "__main__":
    main()
