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

## Trust

The hook scans only the git repository holding the session's project
(`CLAUDE_PROJECT_DIR`, else the event's `cwd`). It ignores edits to files in
any other repository. jscpd runs git, and a repository's own config can make
git execute commands (`core.fsmonitor`). Claude Code already runs git in the
project, so scanning the project adds no exposure. jscpd strips
`GIT_CONFIG_COUNT` and `GIT_CONFIG_PARAMETERS` from the git it spawns, so the
hook cannot switch those settings off.

`npx` runs from the baseline's cache directory, not the repository. A
repository's `.npmrc` therefore cannot redirect the jscpd download, and its
`.jscpd.json` is not read.

## Failure is loud

If the check cannot run, the hook tells both the user (`systemMessage`) and
the agent (`additionalContext`) why. A guardrail that is down but looks
quiet is mistaken for one that found nothing. Failures it reports:

- an event it cannot read, or one without `tool_input.file_path` or `cwd`;
- a project that is not a git repository, or a missing `git`;
- a missing `npx`, a failed jscpd fetch or run (with the last lines of its
  output), a run past 50 seconds, or no report;
- anything unexpected, by exception type and message.

The edit itself always stands; the hook exits 0 and never blocks.

The hook stays quiet in two cases only: the check ran and found no new clone,
or the edited file lies outside the project's repository (see Trust).

## Cost

On an Apple M4 Pro, vncdotool (230 files, 39k lines) takes 0.5 s per edit
once npx has cached jscpd, and about 0.8 s when the baseline is rebuilt. The
first run on a machine also downloads jscpd's platform binary.

## Not used

`--semantic` (embedding-based clones) is equally fast once warm. On vncdotool
its 21 package-level matches were all subclass overrides and siblings
implementing one interface. It also missed the clones that the token and AST
passes found.
