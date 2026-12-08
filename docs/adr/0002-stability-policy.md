---
status: accepted
---

# 0002. 1.0 freezes commands, flags, exit codes and JSON keys

Scripts and agents call `garmin` and parse its output, so 1.0 promises that the interface
does not break. From 1.0 on, a change to any of these needs a new major version:

- command names and their verbs
- flags and their meaning
- exit codes: 0 success, 1 Garmin, login, not-synced or unexpected error, 2 bad arguments
- the keys of the JSON output and the types of their values

Additions are a minor version (1.1, 1.2):

- a new command, verb or flag
- a new key in the JSON output

Scripts must accept JSON keys they do not know.

These can also change in a minor version:

- `--raw` output, because it is Garmin's own response and Garmin changes it without notice
- the wording of error messages; the format stays one stderr line,
  `garmin: <What happened.> <What to do.>`

Decided on #196. Additions as minor versions decided on #223.
