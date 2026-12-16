---
name: one-problem-prd
description: Focus the next release on ONE problem for ONE user, with how you'll measure success in production decided before anything gets built. Works from a brain dump for a new app, from an existing app (its PRD, code, backlog, feedback and data), or from a PRD you already have that needs priorities, a target user and a measure. Writes the one problem and its measure at the top of PRD.md and moves everything else under Later. Use when starting an app, an MVP or the next release, when a PRD or backlog has too much in it, or when the user says "plan this", "what should we build next", "prioritise this PRD", "who is this for" or "I keep adding features and never ship". For a full product PRD with evidence and hypotheses, use plan-create-prd instead.
argument-hint: "[brain dump, or path to an existing PRD] (blank = look for PRD.md, then ask)"
---

# One problem PRD

**Input**: $ARGUMENTS

A coding agent can build almost anything you ask for, so the hard part is deciding what NOT to build yet. This skill
points the next piece of work at one problem and makes sure you can tell, once it's live, whether it worked.

Ask one question at a time and wait for the answer. Never answer for the user.

## 1. Collect the candidate problems

Start from whatever exists. If the input is empty, look for `PRD.md` (or a path the user names) before asking.

- **New app:** ask for everything they're picturing: the whole app, every problem, every idea. Don't filter yet.
- **Existing app:** read the current PRD, skim the codebase for what is already live, and pull in what users are
  running into: open issues, support requests, feedback, and production data if you can query it. Ask the user what
  is on their mind for the next release.
- **An existing PRD to prioritise:** read it end to end. Turn every feature and goal into the problem behind it
  ("Team invites" -> "freelancers with an assistant can't share invoices"). Note what the PRD never says: who it is
  for, which problem comes first, how success is measured.

Play back the candidate problems, one line each, marking which are already solved in the live app.

## 2. Pick the user and the one problem

1. **Who is this for?** Themselves, someone they know, or one specific kind of user. For an existing app, the users
   it actually has (or should have), not everyone.
2. **Which ONE problem, if it were the only thing solved, would make that person start using the app (or use it
   more) right away?** Usually a costly mistake they keep making, or something they can't do at all today.
3. **What happens today?** What they do instead, and what it costs them. For an existing app, show the evidence:
   the issue count, the support thread, the number in the data.

If they want more than one: "If you could only ship one this cycle, which one?" When candidates compete, ask of
each: "Who runs into this, and what happens to them if we don't fix it?" Many users and something bad wins.

## 3. Decide how you'll measure success in production

Agree on this before planning a single feature. Pick the one that fits:

- **A number in the data:** a query on production data (for example "share of last month's invoices paid late"),
  with today's value and the target ("cut it in half next month").
- **An A/B test:** when the change can go to half the users (a faster page, a new reminder), say what you compare
  and for how long.
- **A tool for yourself:** the test is whether you still use it two weeks from now.

Then prove you can measure it: write the query against the real schema and run it (production data for an existing
app, test data for a new one). If the data isn't there (no table, column or event), recording it becomes the first
task of the release.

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
- <every other candidate problem>
```

For an existing PRD, edit it in place: add these sections at the top and move every feature that doesn't serve the
one problem under `## Later`, worded as the problem it solves. Delete nothing. Show the user the diff before saving.

## 5. Plan only that

Plan the smallest thing that solves the one problem, plus whatever is needed to measure it. When a new feature comes
up along the way (from the user or from the agent), ask the same question as in step 2: "Who runs into this, and
what happens to them if we don't build it?" Unless the answer is many users and something bad, it goes under
`## Later`.

## 6. After it ships

Check the measure on the date you set.

- **It worked:** record the result in the PRD and pick the next problem from `## Later` (back to step 2).
- **It didn't:** don't ship five fixes at once. Find out why (talk to the user, or look at what they actually did),
  pick the next single change, and measure again, so you know what actually solved it.

This skill sets the target user, the one problem and its measure, and the scope of one release, nothing more.
Architecture, tasks and the build come after, with whatever planning flow you already use.
