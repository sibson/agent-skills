# agent-skills

Canonical home for skills shared across my projects, packaged as an
[Agent Plugins 1.0](https://agent-plugins.org/) plugin — so the skills work in
Claude Code, Codex, Cursor, Copilot and Gemini CLI alike.

Skills live in `skills/<name>/SKILL.md`. That directory serves two channels:

- **Local machines** — this repo is a plugin marketplace. Install once and
  every project on the machine has the skills.
- **Cloud sessions** — `bin/sync` vendors a skill into a project's
  `.claude/skills/` as real committed files. A cloud container clones the
  project and finds the skill already there; personal skills, marketplace
  plugins, submodules and symlinks all fail to reach one.

Agent Plugins 1.0 standardises the package, not how it arrives — distribution
is explicitly out of its scope — so the vendoring half has no standard to
lean on. See `specs/distribution.md` for why each alternative is closed off.

## Ideas

`ideas/<name>.md` holds patterns too large or too one-off to be a skill: a
single file you paste to an agent to build something once in a repository,
after [Karpathy's LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
They are not part of the plugin and `bin/sync` does not vendor them.

- `ideas/software-factory.md` — a ledger, quiet checks and a
  builder/verifier workflow so agents land verified work without anyone
  reading the diffs.

## Install locally

    claude plugin marketplace add sibson/agent-skills
    claude plugin install agent-skills@sibson-skills

## Vendor into a project

    bin/sync ~/src/vncdotool writing-code-comments

Review the diff in that project, commit, and push. The skill reaches a cloud
session only once it is pushed to the project's GitHub remote.

## Keeping copies current

`.githooks/post-merge` runs the sync when your machine pulls a merged main.
Git does not clone hooks — activate it once per clone:

    git config core.hooksPath .githooks

The sync reads `.targets`, one checkout path per line. It is untracked and
local to each clone: the sync only ever runs from one, and the paths are
nobody else's business.

    echo ~/src/vncdotool >> .targets
