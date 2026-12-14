# Duplicate-code hook

Status: built, advisory. `hooks/duplicate_check.py`, wired in `hooks/hooks.json`.

## Behaviour

After every `Write`, `Edit` or `MultiEdit`, the hook runs jscpd over the
repository holding the edited file:

    npx -y jscpd@5.4.3 --changed --similarity --baseline <cache> -r json

- `--changed` scans the whole repository but reports only clones that touch
  files git lists as changed, and only clones absent from the baseline built
  from `HEAD`. Copies that already exist on `HEAD` are never reported.
- `--similarity` adds structural (AST) near-miss clones to exact and token
  clones.
- The hook keeps only clones involving the edited file. It gives the agent up
  to five locations as `additionalContext` and asks it to reuse or extract the
  existing code, or to say why the copy should stay. It never blocks the edit.

Nothing is excluded. Vendored code, tests and fixtures are all scanned. An
exclusion waits until the hook's output shows one is needed.

## Baseline

jscpd's default baseline is `.jscpd-baseline.json` at the repository root,
which would leave an untracked file in every repository. The hook keeps it in
`$XDG_CACHE_HOME/sibson-skills/jscpd/<hash of repo path>.json` instead
(`~/.cache` when unset). jscpd rebuilds it whenever `HEAD` moves.

## Failure is silent

The hook prints nothing and exits 0 when any of these holds:

- the file is outside a git repository;
- `npx` is missing or cannot fetch jscpd;
- jscpd fails or runs past 50 seconds.

A guardrail that cannot run says nothing, rather than interrupting the edit.

## Cost

On an Apple M4 Pro, vncdotool (230 files, 39k lines) takes 0.5 s per edit
once npx has cached jscpd, and about 0.8 s when the baseline is rebuilt. The
first run on a machine also downloads jscpd's platform binary.

## Not used

`--semantic` (embedding-based clones) is equally fast once warm. On vncdotool
its 21 package-level matches were all subclass overrides and siblings
implementing one interface. It also missed the clones that the token and AST
passes found.
