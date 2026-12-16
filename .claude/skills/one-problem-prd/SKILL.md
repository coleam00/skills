---
name: one-problem-prd
description: Plan the next release, or a new app's first version, around ONE problem for ONE user, and decide how you'll measure success in production before anything gets built. Turns a brain dump of everything you want to build into the top of PRD.md (who, the one problem, the measure, today's value, the target) and parks the rest under Later. Use when starting an app, an MVP or the next release, or when the user says "plan this", "what should we build first", "write the PRD" or "I keep adding features and never ship". For a full product PRD with evidence and hypotheses, use plan-create-prd instead.
argument-hint: "[brain dump of what you want to build] (blank = start by asking for it)"
---

# One problem PRD

**Input**: $ARGUMENTS

A coding agent can build almost anything you ask for, so the hard part is deciding what NOT to build yet. This skill
points the next piece of work at one problem and makes sure you can tell, once it's live, whether it worked.

Ask one question at a time and wait for the answer. Never answer for the user.

## 1. Take the brain dump

Get everything they're picturing: the whole app, every problem, every idea. Don't filter yet. If the input above is
empty, ask for it. For an existing app, also read the current `PRD.md` and skim the codebase so you know what is
already there.

Play back the problems you heard, one line each.

## 2. Pick the one problem

1. **Who is this for?** Themselves, someone they know, or one specific kind of user.
2. **Which ONE problem, if it were the only thing solved, would make that person start using the app right away?**
   Usually a costly mistake they keep making, or something they can't do at all today.
3. **What happens today?** What they do instead, and what it costs them.

If they pick more than one: "If you could only ship one this cycle, which one?"

## 3. Decide how you'll measure success in production

Agree on this before planning a single feature. Pick the one that fits:

- **A number in the data:** a query on production data (for example "share of last month's invoices paid late"),
  with today's value and the target ("cut it in half next month").
- **An A/B test:** when the change can go to half the users (a faster page, a new reminder), say what you compare
  and for how long.
- **A tool for yourself:** the test is whether you still use it two weeks from now.

Then prove you can measure it: write the query against the real schema and run it on test data. If the data isn't
there (no table, column or event), recording it becomes the first task of the release.

## 4. Write the top of the PRD

At the very top of `PRD.md`, above any features, kept there for the whole cycle:

```markdown
## The one problem
**Who:** <the user>
**Problem:** <what goes wrong today, in their words>

## How we'll measure success in production
**Measure:** <the query, the A/B test, or "do I still use it in two weeks">
**Today:** <current value>
**Target:** <the value that means it worked, and when you check>

## Later
- <every other idea from the brain dump>
```

## 5. Plan only that

Plan the smallest thing that solves the one problem, plus whatever is needed to measure it. When a new feature comes
up along the way (from the user or from the agent), ask: "Who runs into this, and what happens to them if we don't
build it?" Unless the answer is many users and something bad, it goes under `## Later`.

## 6. After it ships

Check the measure on the date you set.

- **It worked:** record the result in the PRD and pick the next problem (back to step 2).
- **It didn't:** don't ship five fixes at once. Find out why (talk to the user, or look at what they actually did),
  pick the next single change, and measure again, so you know what actually solved it.

This skill writes the top of the PRD and the scope of one release, nothing more. Architecture, tasks and the build
come after, with whatever planning flow you already use.
