# Changelog

All notable changes to garmin-cli are in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
The release steps are in [README.md](README.md#release).

## [Unreleased]

## [1.1.0] - 2026-12-17

### Added

- `garmin auth login` works on Linux: without the macOS Keychain it takes the password
  from `GARMIN_PASSWORD`, or asks for it in the terminal. On macOS the password still
  comes from the Keychain only.

## [1.0.1] - 2026-12-09

### Changed

- `garmin workout calendar --raw` has the same help text as every other `--raw`:
  `print the full Garmin response`.

### Fixed

- `garmin course push`: a course without a name shows its ID in the confirmation
  line, not `"None"`.
- `garmin workout edit` prints `"estimated_duration_min": 0.0` when Garmin stores 0
  and the workout was sent without an estimate; it used to leave the key out.
  `garmin workout create` does the same for a workout file with
  `"estimatedDurationInSecs": null`.
  `garmin workout view` and `garmin workout list` print a stored 0 as `0.0` too.

## [1.0.0] - 2026-12-08

The first release.

### Added

- `garmin auth login`: log in with the password from the macOS Keychain.
- `garmin auth status` and `garmin auth logout`: check the saved login, or delete
  it.
- `garmin stats view`: one day's calories, resting HR, body battery and stress.
- `garmin recovery view`: one day's training readiness, training status, recovery
  time and HRV status.
- `garmin sleep view` and `garmin sleep set`: read one night's sleep, or move its
  start and end.
- `garmin weight list`, `garmin weight create` and `garmin weight delete`: weigh-ins.
- `garmin bp list`, `garmin bp create` and `garmin bp delete`: blood pressure
  readings.
- `garmin activity list`, `garmin activity view`, `garmin activity create`,
  `garmin activity edit`, `garmin activity delete` and `garmin activity download`:
  activities, manual activities and FIT, GPX or TCX uploads, and recordings as
  files. `activity edit` corrects a manual activity's time, distance and calories.
- `garmin workout list`, `garmin workout view`, `garmin workout create`,
  `garmin workout edit` and `garmin workout delete`: the workout library, with
  running and strength workouts. A running workout can be written as a short step
  string, such as `"warmup 10min; 5x(run 1km @4:50-5:10; recovery 2min)"`.
- `garmin workout schedule`, `garmin workout unschedule` and
  `garmin workout calendar`: the workout calendar.
- `garmin exercise list`: search the strength exercise catalog.
- `garmin course list`, `garmin course view`, `garmin course create`,
  `garmin course edit`, `garmin course delete` and `garmin course push`: GPX
  courses, and sending a course to a watch.
- `garmin pacepro list`, `garmin pacepro view`, `garmin pacepro create`,
  `garmin pacepro edit`, `garmin pacepro delete` and `garmin pacepro push`: PacePro
  pacing plans, and sending a plan to a watch.
- `garmin device list`: the watches registered to the account.
- `garmin help` and `garmin help <command>`: help for garmin or for one command.
- `garmin --version` prints the installed version, and `--debug` shows the full
  traceback of an unexpected error.
- JSON output on stdout, one-line errors on stderr, and exit codes 0, 1 and 2, as
  [README.md](README.md#output-and-exit-codes) describes.
- `skills/garmin/SKILL.md`: a skill that tells agents when and how to call `garmin`.

[Unreleased]: https://github.com/PatrykPodworski/garmin-cli/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/PatrykPodworski/garmin-cli/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/PatrykPodworski/garmin-cli/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/PatrykPodworski/garmin-cli/releases/tag/v1.0.0
