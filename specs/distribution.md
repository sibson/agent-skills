# Sharing skills across projects and into cloud sessions

Status: built. `bin/sync` and `.githooks/post-merge` implement what follows.

## Problem

`writing-code-comments` lives in `~/.claude/skills/` on one machine. A Claude
Code cloud session never sees it: personal skills do not sync, and nothing
reports the absence. The session that ran the vncdotool decoder workstream
worked from `CLAUDE.md`'s four-paragraph comment section — a weaker subset of
the skill — for an entire overnight run with no reason to suspect a fuller
policy existed.

Across four stacked PRs (#399, #402, #405, #406) that session added 129
comment and docstring blocks; 18 needed stripping or adjusting. The repo
owner's review caught them, not the agent's judgement.

## What the platform allows

Established against the Claude Code docs and issue tracker, 2026-08-21. Each
of these closes off an option that would otherwise be the obvious design:

| Mechanism | Reaches a cloud session? |
|---|---|
| Repo-committed `.claude/skills/<name>/SKILL.md` | yes, no install step |
| `~/.claude/skills/` | no — sync is claude.ai to container, Anthropic-source only |
| Marketplace plugin via `extraKnownMarketplaces` | no — external plugins need a manual `claude plugin install` |
| Git submodule | no — cloud clones leave submodules uninitialized (#17293) |
| Skill nested deeper than one level | no (#28266, #40640) |
| Symlink into `.claude/skills/` | no — validation refuses them since ~v2.1.69 (#14836, #38051) |

Two further findings shape the design. There is no bootstrap path in a cloud
container — no dotfiles, no environment-setup UI, no `postStartCommand`; a
`SessionStart` hook running `claude plugin install` headless is undocumented
and unverified. And a `CLAUDE.md` that names an absent skill does not degrade
gracefully: invoking the Skill tool with an unknown name errors, and has been
reported to hang the session (#19150, #43866). A pointer is only safe where
the file is guaranteed present.

So a committed copy is the only channel that reaches a cloud session, and
every alternative that would avoid copies is closed.

### Agent Plugins 1.0

The vendor-neutral packaging standard published 2026-08-06 by a technical
steering committee from Amazon, Cursor, Microsoft, OpenAI, Vercel and Google.
A plugin is a directory with `plugin.json` at its root and skills under
`skills/{name}/SKILL.md`.

Two of its rules are the same constraints found above, now stated normatively
rather than observed as client bugs: clients "MUST NOT recursively search
deeper descendants" than the immediate children of `skills/`, and a symlink
resolving outside the plugin root must be rejected.

What it does not do is carry a skill to a cloud session. Distribution —
"registries, marketplaces, installation, and updates" — is explicitly out of
scope and left to each client. The standard makes the package portable across
Codex, Cursor, Copilot, Gemini CLI and the rest; it does not change how the
package arrives. Vendoring stays.

`marketplace.json` is therefore not part of the standard and remains
client-specific.

Claude Code has not adopted the standard as of 2026-08-21: it reads
`.claude-plugin/plugin.json` from a hardcoded path and ignores a root
`plugin.json`. The repo carries both manifests — the root one for every other
client, the Claude-specific one until Claude Code reads the standard one.
Unrecognised top-level fields are ignored rather than rejected, so the two
coexist without conflict.

## Design

### `sibson/agent-skills`

The repo root is an Agent Plugins 1.0 plugin: `plugin.json` at the root,
skills under `skills/<name>/SKILL.md`. That one layout serves two channels:

- **Local machines** — `.claude-plugin/marketplace.json` makes it installable.
  `claude plugin marketplace add sibson/agent-skills` plus one
  `claude plugin install` covers every project on the machine, and updates
  arrive by pulling the marketplace.
- **Cloud-bound projects** — `bin/sync` copies a skill into the target
  project's `.claude/skills/<name>/` as real files. You review the diff and
  commit it in that project. The container clones the project and finds the
  skill already there.

The sync script never runs in a container and the container never fetches
`agent-skills`. All of that happens on your machine, before a session starts.

### What sync knows

`bin/sync <project> <skill>` vendors a skill and writes an `.agent-skills.json`
beside it naming the source and the canonical commit sha. The stamp is a
sidecar rather than added frontmatter because an unrecognised frontmatter key
risks failing skill validation, and a skill that fails to load is the silent
absence this repo exists to remove.

`bin/sync <project>` with no skill name reads those stamps and refreshes what
it finds. The target repo's own vendored files record what it pulls, so there
is no separate per-project skill list to drift.

A stamp that cannot be parsed is reported rather than skipped quietly: read as
"not ours", the skill would drop out of every later refresh and never be
mentioned again.

`.targets` in `agent-skills` lists the local checkouts that vendor anything —
`~/src/vncdotool` to start, others as they take a skill. It exists only so the
sync can find them; which skills each takes still comes from the stamp in the
vendored copy.

It is gitignored. The repo is public, the sync only ever runs from a local
clone, and which projects sit where on a laptop is not part of the package.

### Propagation

A skill edit lands in `agent-skills` through a PR, reviewed and merged on
GitHub as normal. Propagation happens after that merge, from your machine,
using your existing `gh` credentials. No CI in `agent-skills` fails because a
downstream repo is behind — that repo's build status describes that repo. No
cross-repo token exists.

The trigger is a `.githooks/post-merge` hook. GitHub performs the merge, but
the `git pull` that brings main to your machine fires `post-merge` — so the
sync runs the moment your machine sees the merge, with no rule anyone has to
remember. `CLAUDE.md` stated the history rule by name and five violations
shipped anyway; remembered enforcement is the class of failure that produced
this problem.

Git does not clone hooks. `git config core.hooksPath .githooks` is the one
manual step, once per clone of `agent-skills`, and an unset `hooksPath` is a
silent no-op — so `bin/sync` checks it and says so when it is missing.

Each stale target gets a branch, a commit, and
`gh pr merge --auto --squash --delete-branch`. What `--auto` waits on is
whatever that repo's branch protection requires, which on a repo requiring
nothing is nothing — the PR merges on creation, unreviewed. That is accepted
rather than worked around: the review that matters already happened in
`agent-skills`, and the downstream PR is there for the audit trail and for
whatever gate the target repo does impose.

The sweep runs unattended, from a hook, against checkouts holding work that has
nothing to do with skills, so it refuses any target whose state it does not
fully understand rather than working around it: a dirty working tree, a
propagate branch carrying commits `origin/<default>` does not have, or an
unreadable `origin/HEAD`. Each refusal names the path, says nothing was
changed, and leaves the other targets to run; `--propagate` exits non-zero if
any target was refused or failed. Nothing is stashed, reset, or guessed on the
maintainer's behalf. The ref the checkout started on is restored on every exit
path, or, if that restoring checkout itself fails, the failure is printed
naming the branch the target is left on.

## Rule changes

### Redundancy against neighbours — already covered

The skill states this in three places: Mode A ("a paraphrase of the docstring
above it, of the code it describes, or of a comment in the module it wraps"),
the quick reference, and the red flags.

`buffer.py`'s class docstring under a near-identical module docstring, and
`rfb.py` restating `decoders/__init__.py`, are not a gap in the rule. They are
the distribution failure: the session had `CLAUDE.md`'s wording, which reaches
only "the language, the library's documentation, the RFB specs and the code
itself." Vendoring the skill fixes these without new text.

### Citing by identifier — a real gap

"Name the source, or write nothing" tells you to cite the spec so the reader
can check, and nothing distinguishes naming a document from naming an opaque
identifier inside one. `R3:` reads as compliance. Add to that section:

> Cite a source by naming it, not by its identifier. `R3`, `N2`, `#264` are
> lookups, not citations — the reader cannot check them without opening
> something else and searching it. Name the constraint in the comment; if the
> document is worth pointing at, point at it by title.

And to the quick reference:

> | Cites a requirement or issue by bare identifier: `R3`, `N2`, `#264` | rewrite — name the constraint, or the document by title |

### When the sweep runs

The sweep ran per-PR across four open PRs, which forced a full-stack rebase to
apply fixes. It belongs per-commit, before a PR exists.

No pre-commit hook can do this — judging a comment is a model task. It goes in
Mode B as a trigger: sweep the diff you are about to commit, not the branch you
are about to open a PR on. Whatever prepares a PR keeps a final pass for
anything that arrived by rebase.

## vncdotool `CLAUDE.md`

Trim to what is specific to the repo: the `loggingproxy.py` example, the
`rfb.py` vendored exclusion, the `CHANGELOG.rst` entry format, the topical test
file convention. The general policy comes from the vendored skill.

Keeping a second copy of the general rules is how the two drifted apart —
`CLAUDE.md`'s version was written independently and is weaker on exactly the
point that cost 18 comments.

## Not doing

- **Auto-PRs from `agent-skills` CI into target repos.** Needs a PAT or a
  GitHub App with standing write access to every consuming repo.
  `GITHUB_TOKEN` is scoped to its own repository; shared ownership grants
  nothing. Revisit if propagation ever has to work with the laptop off.
- **Scheduled pull-based checks in each consuming repo.** Too slow while a
  skill is under active iteration, and it puts a workflow in every repo.
- **Vendoring into all ~30 projects.** Marketplace covers local work. Vendor
  where a cloud session runs: vncdotool now, redbeat when it needs it.

## Steps

1. Create `sibson/agent-skills`; move `writing-code-comments` in as
   `skills/writing-code-comments/`.
2. Add `.claude-plugin/marketplace.json`, `bin/sync`, `targets.txt`, and
   `.githooks/post-merge`; set `core.hooksPath`.
3. Install locally: `claude plugin marketplace add sibson/agent-skills`, then
   install the plugin.
4. Apply the two rule changes to the skill.
5. `bin/sync ~/src/vncdotool writing-code-comments`; commit and push.
6. Trim vncdotool's `CLAUDE.md` comment section to the repo-specific parts.
7. Verify in a cloud session on `sibson/vncdotool` that the skill is listed.
