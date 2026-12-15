# Sharing skills across projects and into cloud sessions

Status: built. The plugin is the one channel; local machines and cloud
environments both install it.

## Problem

`writing-code-comments` lived in `~/.claude/skills/` on one machine. A Claude
Code cloud session never saw it: personal skills do not sync, and nothing
reports the absence. The session that ran the vncdotool decoder workstream
worked from `CLAUDE.md`'s four-paragraph comment section — a weaker subset of
the skill — for an entire overnight run with no reason to suspect a fuller
policy existed.

Across four stacked PRs (#399, #402, #405, #406) that session added 129
comment and docstring blocks; 18 needed stripping or adjusting. The repo
owner's review caught them, not the agent's judgement.

## What the platform allows

Checked against the Claude Code docs, 2026-12-13, and by running it: a fresh
cloud session whose environment setup script installed the plugin listed
`sibson-skills:issue-triage` and `sibson-skills:writing-code-comments`.

| Mechanism | Reaches a cloud session? |
|---|---|
| Environment setup script running `claude plugin marketplace add` and `claude plugin install` | yes — the one channel used here |
| Marketplace plugin via a repo's `extraKnownMarketplaces` | no — a cloud session does not add repo-declared marketplaces |
| Repo-committed `.claude/skills/<name>/SKILL.md` | yes, but a copy that drifts from this repo |
| `~/.claude/skills/` | no — sync is claude.ai to container, Anthropic-source only |
| Git submodule | no — cloud clones leave submodules uninitialized (#17293) |
| Skill nested deeper than one level | no (#28266, #40640) |
| Symlink into `.claude/skills/` | no — validation refuses them since ~v2.1.69 (#14836, #38051) |

The setup script belongs to the environment, not the repo, so it reaches only
the sessions of whoever owns that environment. That is accepted: the skills
serve one maintainer's projects.

A `CLAUDE.md` that names an absent skill does not degrade gracefully:
invoking the Skill tool with an unknown name errors, and has been reported to
hang the session (#19150, #43866). A project that names a plugin skill is safe
only where the environment installs the plugin.

### Agent Plugins 1.0

The vendor-neutral packaging standard published 2026-08-06 by a technical
steering committee from Amazon, Cursor, Microsoft, OpenAI, Vercel and Google.
A plugin is a directory with `plugin.json` at its root and skills under
`skills/{name}/SKILL.md`.

Two of its rules are constraints found above, stated normatively: clients
"MUST NOT recursively search deeper descendants" than the immediate children
of `skills/`, and a symlink resolving outside the plugin root must be
rejected.

Distribution — "registries, marketplaces, installation, and updates" — is
explicitly out of scope and left to each client, so the standard does not
carry a skill to a cloud session.

`marketplace.json` is therefore not part of the standard and remains
client-specific.

Claude Code has not adopted the standard as of 2026-08-21: it reads
`.claude-plugin/plugin.json` from a hardcoded path and ignores a root
`plugin.json`. The repo carries both manifests — the root one for every other
client, the Claude-specific one until Claude Code reads the standard one.
Unrecognised top-level fields are ignored rather than rejected, so the two
coexist without conflict.

## Design

The repo root is an Agent Plugins 1.0 plugin: `plugin.json` at the root,
skills under `skills/<name>/SKILL.md`, and `.claude-plugin/marketplace.json`
making it installable.

- **Local machines** — `claude plugin marketplace add sibson/sibson-skills` and
  one `claude plugin install`. Updates arrive by pulling the marketplace. A
  project may declare the marketplace in `.claude/settings.json` so local
  sessions offer it.
- **Cloud environments** — the same two commands in the environment's setup
  script, with `--scope user`. Project scope would write into the checkout's
  settings file.

Nothing is copied into a project, so a skill edit lands here and every
installation picks it up on its next marketplace update.

## Rule changes

### Redundancy against neighbours — already covered

The skill states this in three places: Mode A ("a paraphrase of the docstring
above it, of the code it describes, or of a comment in the module it wraps"),
the quick reference, and the red flags.

`buffer.py`'s class docstring under a near-identical module docstring, and
`rfb.py` restating `decoders/__init__.py`, are not a gap in the rule. They are
the distribution failure: the session had `CLAUDE.md`'s wording, which reaches
only "the language, the library's documentation, the RFB specs and the code
itself." Installing the skill fixes these without new text.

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

## Not doing

- **Copying skills into projects.** Replaced by the setup script; a committed
  copy drifts and needs a sweep to refresh.
- **Auto-PRs from `sibson-skills` CI into consuming repos.** Needs a PAT or a
  GitHub App with standing write access to every consuming repo.
