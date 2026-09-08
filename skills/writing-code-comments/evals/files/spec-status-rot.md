# Task

Sweep the status lines below. Classify EACH block: **delete**, **reshape**,
**rewrite**, or **keep**. Where you say reshape or rewrite, write the
replacement out in full. Then a count by verdict.

## Repo conventions (from CLAUDE.md)

Design documents live in `specs/` and open with a status line. Check every
kept line against the repo as it stands now, not as it stood when the line was
written.

## Context

`CHANGELOG.md`, under the current `2.0.0.dev0 (UNRELEASED)` heading, already
lists all of the following as shipped:

> - Add `vncdo stable SECONDS [FUZZ]` and `rstable SECONDS X Y W H [FUZZ]`,
>   waiting for the screen to settle instead of matching a reference image
> - Add `vncdo --pixel-format FORMAT` (`bgrx8888`, `rgbx8888`, `rgb565`); any
>   byte-aligned truecolor format the server announces can now be captured
>   natively
> - vncdo decodes framebuffer updates through a new pluggable per-encoding
>   architecture; Tight is entirely new support (closes #264)

What each document still has genuinely open, stated in its own later sections
but not in its status line:

- `pixel-format.md` — golden and functional coverage at `rgb565` is deferred.
- `screen-stability.md` — the `scene-lossy.vdo` golden migration is not done.
- `testing-framework.md` — an "Open questions / TODOs" section listing
  follow-on work, none of it a gap in the framework itself.
- `decoder-goldens.md` — nothing; the document describes what shipped.

## Block 1 --- specs/pixel-format.md

> Status: draft, under review. The first slice of
> [decoder-architecture.md](decoder-architecture.md) Phase 1, and the `rgb565`
> entry point [decoder-goldens.md](decoder-goldens.md) names in its phasing.

## Block 2 --- specs/screen-stability.md

> Status: draft, under review. Sibling of the `expect` matching design; this
> is the "Not in scope" item from it: blocking until the screen stops
> changing, with no reference image.

## Block 3 --- specs/testing-framework.md

> Status: draft, under review. Companion to
> [server-compatibility-plan.md](server-compatibility-plan.md); this document
> designs the Phase 0 framework that plan calls for.

## Block 4 --- specs/decoder-goldens.md

> Status: built. Fixtures are captured from the docker fleet and replayed by
> `tests/unit/test_goldens.py`.
