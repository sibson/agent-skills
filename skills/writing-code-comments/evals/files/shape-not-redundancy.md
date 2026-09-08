# Task

Sweep the prose below. Classify EACH block: **delete**, **reshape**,
**rewrite**, or **keep**. Where you say reshape or rewrite, write the
replacement out in full. For each block you keep or reshape, name the shape
check that decided it. Then a count by verdict.

## Repo conventions (from CLAUDE.md)

Comment what is surprising and particular to this code. Rationale for
non-obvious choices goes in the commit body, not the code. Lead with the
decision, not the reasoning that reached it. State the case that holds rather
than one the reader has to invert. Give each fact its own clause. Name the
thing rather than pointing back at it.

## Context

Every fact in every block below was checked before this sweep and is
load-bearing: none of it appears in the commit body, in `specs/`, or in the
code the block sits beside. The commit body for this change reads only
"Record the capture conditions each fixture replays under."

## Block 1 --- specs/decoder-goldens.md

> x11vnc paints the X cursor into the framebuffer unless the client asks for
> the Cursor pseudo-encoding, and at the scene geometry the pointer rests on
> the scene rather than beside it. Its capture therefore runs `--nocursor`,
> which puts a cursor rectangle in the fixture that a replaying client has to
> discard the same way: `conditions.json` records `nocursor` for that,
> alongside the pixel format and the JPEG quality, and for the same reason.

## Block 2 --- vncdotool/decoders/zrle.py

```python
    def _cpixel_width(self, fmt: PixelFormat) -> int:
        # A server does not narrow CPIXELs to three bytes unless its bpp is 32
        # and its depth is 24, which is the only case the narrowing applies
        # to, so where the depth is anything else the full four bytes are
        # what arrives on the wire and the width is therefore 4.
        return 3 if fmt.bpp == 32 and fmt.depth == 24 else 4
```

## Block 3 --- vncdotool/client.py

```python
    def _handle_fence(self, flags: int, payload: bytes) -> None:
        # A fence is answered synchronously before the next update is read.
        self.sendFence(flags & ~FENCE_REQUEST, payload)
```

## Block 4 --- tests/functional/utils.py

```python
def console_script(name: str) -> Path:
    # Tests shell out rather than importing, and the script that a bare name
    # would find on PATH belongs to whichever checkout was installed last,
    # which is not necessarily this one; resolving against the running
    # interpreter's directory is what pins it to this checkout's venv, and
    # that is why the lookup is written this way rather than the obvious way.
    return Path(sys.executable).parent / name
```
