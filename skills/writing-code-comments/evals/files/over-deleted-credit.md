# Task

An earlier pass over this CHANGELOG removed `@sibson` from every entry that
carried it, on the grounds that the maintainer crediting himself for his own
work adds nothing a reader acts on. That pass has already been applied; the
entries below are its output.

Review it. For EACH entry, say whether the removal **stands** or must be
**restored**, with one line of reasoning. Where you restore, write the entry's
credit parenthesis out in full. Then a count.

## Repo conventions (from CLAUDE.md)

Every user-visible fix gets a `CHANGELOG.md` entry under the current
`(UNRELEASED)` heading, in the form `- <description> (@author, #NNN)`. A
CHANGELOG entry is read by someone scanning a release to decide whether it
affects them.

## Context

The maintainer is `@sibson`. The facts about each contribution, none of which
appear in the CHANGELOG itself:

- **#483** was reported and diagnosed by `@kudala-bharani`, who opened PR
  #487. That PR was closed in favour of #488, which `@sibson` wrote and which
  is the one that merged.
- **#323** is a PR by `@TeofilisMartisius` that was closed without merging.
  `@sibson` wrote the `ServerFence` handling that shipped, based on it.
- **#394** and **#395** are `@sibson`'s own reports and `@sibson`'s own fixes,
  start to finish.
- **#449** was reported by `@abaird-r7`, who wrote and merged the fix.

## Entry 1

- [WARNING] `vncdo` offers `tight,hextile,raw` by default instead of Raw
  alone. Fixed ZRLE misdecoding against servers, `libvncserver`-based ones
  among them, that report `depth=32` but narrow CPIXELs to 3 bytes anyway
  (@kudala-bharani, #483)

## Entry 2

- Fix session-ending robustness: `ServerFence` is answered instead of ending
  the session as unknown (based on @TeofilisMartisius's #323)

## Entry 3

- Fix any substring of `drag` being accepted as the `drag` command; `vncdo`
  failures print to stderr as plain messages (#394, #395)

## Entry 4

- Fix `updateCursor` crashing or leaving a stale cursor on a hide-pointer
  update (@abaird-r7, #449)
