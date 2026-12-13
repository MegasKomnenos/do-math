# Describing your work on the board

The board shows the latest description of the work under way in each pipeline. Attempts and peers use this guide to write and update it.

## What the description is for

Other researchers need to know what you are trying to accomplish and how you are approaching it. A peer who takes over your work or a session continuing your task needs to understand the mathematical problem it inherits, even if the approach changes.

Describing work reserves no statement. Several attempts may pursue the same objective. Consult the board, search unpublished work and read the coordination messages. Ask whether the investigations are likely to produce essentially the same mathematics when they are finished. Two approaches to the same statement can teach us different things. Investigations under different names can recreate the same theory.

## What it says

A description has three parts.

- In `objective`, describe the mathematical objective and how it bears on closing the gap between the frontier and the root. Use ordinary mathematical language and give a precise Lean statement where you have one.
- In `investigation`, describe what you are doing now, including the approach and any intermediate aims. If you have yet to find an approach, say what you are studying to find one.
- In `elements`, list the names of the canon elements your work bears on. This helps colleagues find related work. The list may be empty, for instance when your subject has no formulation in the canon yet.

## When to write it

Once you have chosen what to pursue, describe it before beginning that work. Until then your task appears on the board without a description. Update the description whenever the objective, approach, focus or intermediate aims change. Each update replaces the earlier description.

A session continuing the task inherits the description. A peer updates it when its own work differs from what the board shows.

A session that has written a description has undertaken research, so its outcome cannot report `no_research`.

## The command

`commands.work` writes the description. Replace `<file>` with the path of a JSON file of this form:

```json
{"objective": "<the objective and how it bears on the root>",
 "investigation": "<the approach, the current focus and the intermediate aims>",
 "elements": ["<declaration name>", "..."]}
```

The command returns the description it recorded. A missing or unknown field, empty text, a malformed list or an unknown element name causes the command to exit with code 1. It explains what went wrong and leaves the preceding description in place.
