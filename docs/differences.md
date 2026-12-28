# Where the ports differ on purpose

A difference between two ports is a defect in one of them unless it is listed here. An entry says
what differs, why, and whether it changes an answer: one that does has a rule in the conformance
suite, named in the entry, so that the suite expects it and nothing else.

One port is implemented, the Java, on its `main`, not released. With no second port, no entry
parts two ports' answers yet: each below says what the Java counts or chose where another port may
do otherwise, so that a port written next knows it is no defect.

## Capability declarations

A port declares each capability of the suite it lacks, and its reader skips exactly the cases a
declaration marks. The suite's README lists them under The capabilities: `octets`,
`lone_surrogates`, each reason of the writer, `KEY`, `INTEGER_RANGE`, `DECIMAL_RANGE`,
`STRING_CHARACTER`, `TOKEN`, `DATE_RANGE` and `DISPLAY_STRING_SCALAR`, and `write_options`; and the
two capabilities of an answer, `write_reasons` and `count`, which skip no case but leave that part
of an answer uncompared. The writer's `BYTE_SEQUENCE_SIZE` is no capability: no case states it, so
no port declares it, and a declaration of it would mark no case. Each host of the five languages
makes a value of 134,217,729 octets, on a 32-bit platform or wider: a Java array holds up to
2^31 - 1, and a JavaScript `Uint8Array`, a Python `bytes`, a Go slice and a Rust `Vec<u8>` each
hold more. A port whose host could not would have no such value to refuse, and its entry here
would say so.

| Port | Declares it lacks |
| --- | --- |
| Java | at its `SUITE_PIN`, `b2dca7f`, of version 2: nothing. Its `main` reads octets, holds a lone surrogate in a `String`, and refuses each value the writer refuses. Read at version 3, it lacks `write_options`, since its write, `toString()`, takes no option, and `count`, since `StructuredFieldConstraintException` carries `bound()` and no count: its reader is to declare both when it reads version 3 |

## What the Java's `main` does that the suite does not allow

Neither item here is a difference on purpose, and neither is decided here: each is what the Java's
`main` does today, against a rule the suite states, recorded here until an issue is raised for it,
and then recorded in the issue. The Java's reader pins `b2dca7f`, written to version 2, which held
a write's refusal to its verdict alone and stated no write under a length, so nothing fails today.
Read at this commit, its `main` fails these 4 cases:

- **A write of no option is bounded by no length.** The Java's `toString()` writes a value whose
  text passes the default `max_length` of 32,768 code points, where the suite refuses it for
  `max_length` with its count: `choice-length-limit.write-default.item.32769`,
  `.write-default.list.32769` and `.write-default.dictionary.32769`, and the write of the value
  read of `choice-length-limit.spelling.default.32769`, a List read in 32,768 code points and
  written in 32,769.

**A value of more than one fault, which is no failure.** The Java judges each part of a value where
the caller makes it, so the reason a value of two faults is refused for is that of the part made
first. Its reader makes the parts in the order section 4.1 writes them, as the suite's README says
(A write, A value of more than one fault), and so meets the fault the suite states: for
`write-refusals.two.1`, `.two.4` and `.two.8`, it makes each key before the value under it, and
meets `KEY`. Made in another order, the Java gives the reason of the value: `INTEGER_RANGE`,
`STRING_CHARACTER` and `TOKEN`. Whether the writer's reasons stay judged where a value is made, or
move to the write, is one of the choices of the proposal for this library's format, its section on
the refusals, which the owner has parked; the suite's answer is the same either way.

## Ones that change an answer

None.

## Ones that change no answer

- **What an index counts.** The Java reads a `CharSequence`, whose index counts UTF-16 units, and
  a `byte[]`, whose index counts octets, each from the start of what the caller handed, a range
  included. The contract allows it: "A port whose own index counts another unit, UTF-16 units in
  Java and JavaScript or octets in Go and Rust, converts it before comparing", and a read of a
  range is one "where both a refusal's index and an accepted read's end count from the larger
  text's start" (`conformance/cases/README.md`, Indexes and lengths, and Judging a case). Over a
  whole text the Java's index is the count of code points too, since every character before a
  refusal's index is ASCII: one beyond it is refused first, `NOT_ASCII`. Over a range, the
  characters before its start are the caller's, of any kind, and count in UTF-16 units: U+1F600,
  `1` and `,`, a `CharSequence` of four units read as a List over `[2, 4)`, is refused
  `TRAILING_COMMA` at 4 by the Java, where its count in code points is 3. Its reader converts,
  and the index less the range's start is the count of code points in every case.
- **A value is judged as it is made.** The Java refuses a value RFC 9651 section 4.1 could not
  write when the caller makes it, with `StructuredFieldValueException` and one of the writer's
  eight reasons, `BYTE_SEQUENCE_SIZE` among them, so that a value that exists can always be
  written; its `toString()` is the text. Its reader asks a write case by making the value, its
  parts in section 4.1's order (above). The writer's refusal is no
  `StructuredFieldParserException`, the sealed base of a read's refusals, as point 6 of the first
  issue proposes; it awaits the owner.
- **A Decimal is rounded as it is made.** Section 4.1.5 rounds a Decimal when it is written. The
  Java's `SfDecimal` rounds it when it is made, to three places, half to even, by ltr8-number's
  writer of a decimal to places, and holds the number that writer wrote: `1.50` makes `1.5`,
  `2.0005` makes `2.0`. The text written is the same, and two Decimals are equal where they are
  written alike. `DECIMAL_RANGE` is judged once it is rounded, as section 4.1.5 judges it. It
  parts from point 9 of the first issue, which proposes holding what was read and rounding when
  written. The Java's writer chose it so that making a Decimal takes the writer's own time and no
  more: stripping a vast value's zeros is quadratic on Java 21. A caller that needs the value it
  gave keeps it itself. It awaits the owner. Whether ltr8-number's writer rounds a value of more
  places, refuses it, or leaves it to the caller is raised at that hub as a design issue,
  ltr8-io/ltr8-number#78, and point 9 waits on it. Until then the Java stays as it is.
