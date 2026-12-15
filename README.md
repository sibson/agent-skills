# sibson-skills

Canonical home for skills shared across my projects, packaged as an
[Agent Plugins 1.0](https://agent-plugins.org/) plugin — so the skills work in
Claude Code, Codex, Cursor, Copilot and Gemini CLI alike.

Skills live in `skills/<name>/SKILL.md`. That directory serves two channels:

- **Local machines** — this repo is a plugin marketplace. Install once and
  every project on the machine has the skills.
- **Cloud sessions** — a cloud session ignores the `extraKnownMarketplaces` a
  repo declares, so the environment installs the plugin itself: put the two
  install commands below in the cloud environment's setup script.

Agent Plugins 1.0 standardises the package, not how it arrives — distribution
is explicitly out of its scope. See `specs/distribution.md` for why each
alternative is closed off.

## Hooks

`hooks/hooks.json` ships one Claude Code hook with the plugin: after every
file edit, a jscpd check that tells the agent when the edit copied code
already in the repository. It needs `npx` and warns when it cannot run. See
`specs/duplicate-code-hook.md`.

## Ideas

`ideas/<name>.md` holds patterns too large or too one-off to be a skill: a
single file you paste to an agent to build something once in a repository,
after [Karpathy's LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
They are not part of the plugin.

- `ideas/software-factory.md` — a ledger, quiet checks and a
  builder/verifier workflow so agents land verified work without anyone
  reading the diffs.

## Install

    claude plugin marketplace add sibson/sibson-skills
    claude plugin install sibson-skills@sibson-skills --scope user

Run those on a local machine, and in the setup script of each cloud
environment that should have the skills. A repo can also declare the
marketplace in `.claude/settings.json` (`extraKnownMarketplaces` and
`enabledPlugins`) so local sessions pick it up; cloud sessions do not.
