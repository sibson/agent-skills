---
name: arming-task-watchdogs
description: Use when a long-running or multi-step agent job must survive interruption — the user asks for a watchdog, auto-restart, "resume if interrupted", "make this resumable", or a scheduled retry for a batch/migration/eval run that might die mid-flight.
---

# Arming Task Watchdogs

## Overview

A watchdog is a recurring scheduled task that resumes a long-running job if it dies. Built incrementally, it ships missing invariants. Design ALL of them before creating the task — interruptions are exactly when time pressure exists.

## The three artifacts

1. **Checkpoint + heartbeat file** in the job's working tree (e.g. `PROGRESS.md`): step checklist ticked as work lands, timestamp updated **before and after every step**; durable outputs flushed to disk per step, never held only in agent context.
2. **Self-contained resume spec** on disk next to the checkpoint: executable by a fresh session with zero memory of the arming conversation.
3. **Recurring, self-disabling watchdog**: cron (never one-shot `fireAt` — it can't guard its own resume run); every tick walks completion check → liveness check → attempt-cap check → claim & resume.

## Invariants checklist — verify ALL before creating the task

| Invariant | Test |
|---|---|
| Recurring until done | Would the watchdog still fire if its own resume run died? |
| Completion check is observable | Commit title, file existence, status field — never agent memory |
| Liveness lock | Heartbeat fresher than threshold → tick does NOTHING to the worktree |
| Lock claim ordering | Resumer's first write is the heartbeat, before any real work |
| Staleness threshold ≥ 2× longest step | Heartbeat written at step START, so slow steps don't look dead |
| Attempt cap | 3 consecutive failed resumes → stop touching the job, notify human, keep checking |
| Self-disable on completion | Tick sees done → disables/deletes its own task id |
| Resume ≠ restart | Resumer does only unticked steps; git log beats checkpoint on conflict |
| Notify on takeover | Human learns a resume happened; silence only for healthy no-ops |
| Scheduler matches sleep reality | Overnight/unattended window → cloud-hosted scheduled run, or keep the machine awake (`caffeinate -s` for the job's duration), or explicit acceptance of next-wake latency. A sleeping machine fires no desktop ticks; missed slots are lost, not queued |
| Limit-aware backoff | Watchdog ticks share the account's session/rate limits with the job — a limit that killed the job kills same-window ticks too. Resume is only meaningful after the limit resets; set threshold/backoff past reset |

## Common mistakes

- **No liveness check** — tick lands mid-run, duplicates work, races commits.
- **Heartbeat only at step end** — a slow step reads as dead; write at start too.
- **Retrofitting resumability** — a job that checkpoints nothing resumes nothing; message the running job to start checkpointing first.
- **No attempt cap** — a poisoned step gets hammered forever.
- **Stating the sleep caveat instead of acting on it** — field-tested insufficient 2026-08-21: batch died ~00:15 on a session limit ("resets 2:20am"); Mac slept so hourly desktop ticks never fired and the slot was lost; any pre-reset tick would have died on the same shared limit. Caveats don't resume jobs.

## Red flags — stop and redesign

"It'll probably finish before the timer" · "one trigger is enough" · "I'll add the lock if it becomes a problem" · "the Mac will be awake" · "the limit only hit the job, ticks will be fine".
