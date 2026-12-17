# garmin-cli

`garmin` reads and changes your Garmin Connect data from the terminal, as JSON. It can log or
delete weigh-ins and blood pressure readings, adjust a night's sleep times, add, edit, upload or
delete activities, manage workouts, save GPX files as
courses, send a course to a watch, rename courses or change their privacy, delete
courses, and read, create, edit, delete and send PacePro plans. Scripts, agents and people at a terminal can use it. It wraps
[python-garminconnect](https://github.com/cyberjunky/python-garminconnect).

## Install

```sh
uv tool install git+https://github.com/PatrykPodworski/garmin-cli@v1.0.1
```

This installs the latest release, `v1.0.1`. Every release from `v1.0.0` on has a
`vX.Y.Z` tag.
This puts `garmin` on your `PATH`. From a clone, run it with `uv run garmin` instead.
`garmin --version` prints the installed version.

## Log in

Login works on macOS and Linux. Windows is untested.

On macOS, `garmin auth login` reads the password from the Keychain and ignores
`GARMIN_PASSWORD`:

```sh
security add-generic-password -s garmin -a you@example.com -w  # prompts for the password
export GARMIN_EMAIL=you@example.com
garmin auth login
```

On a machine without the Keychain, such as Linux, it asks for the password in the
terminal:

```sh
export GARMIN_EMAIL=you@example.com
garmin auth login              # prompts for the password, which is not shown
```

If `GARMIN_PASSWORD` is set there, the command uses it and does not ask. Prefer the
prompt: a password in an environment variable can leak through the shell history or
process listings. Use the variable only where nobody can type, such as in a script.

`garmin auth login` asks for an MFA code if your account has one. It always logs in as
`GARMIN_EMAIL`, even when a saved login exists, and then saves the tokens to
`~/.garminconnect`, or to the path in `GARMINTOKENS` if you set it. A failed login
keeps the saved tokens. The other commands read those tokens. When the tokens expire,
a command fails and tells you to run `garmin auth login` again.

```sh
garmin auth status             # check the saved login
garmin auth logout --dry-run   # show what logout would delete
garmin auth logout             # delete the saved login
```

`garmin auth status` logs in with the saved tokens and prints the account. It exits 0
when the saved login works and 1 with `Not logged in` when it is missing or expired.

```json
{
  "logged_in": true,
  "display_name": "example-runner",
  "full_name": "Example Runner",
  "tokenstore": "~/.garminconnect"
}
```

`garmin auth logout` deletes `garmin_tokens.json` from `~/.garminconnect` or the
`GARMINTOKENS` path, without asking. Other files in the folder and the Keychain
password stay. It does not contact Garmin. It prints
`{"tokenstore": "~/.garminconnect", "deleted": true}`, or `"would_delete": true` with
`--dry-run`. With `GARMINTOKENS` set, `tokenstore` is
`the token store in GARMINTOKENS`.

| Message starts with | Fix |
|---|---|
| `Not logged in` | Run `garmin auth login`. |
| `GARMIN_EMAIL is not set` | `export GARMIN_EMAIL=you@example.com` |
| `No Keychain password` | Add it with the `security add-generic-password` line above. |
| `No password entered` | Run `garmin auth login` in a terminal and type the password, or set `GARMIN_PASSWORD`. |
| `Garmin rejected the login` | Fix the password in the Keychain or in `GARMIN_PASSWORD`, or retype it at the prompt, then run `garmin auth login`. |
| `No MFA code entered` | Run `garmin auth login` in a terminal and type the code. |
| `Garmin is rate-limiting logins` | Wait about an hour, then run `garmin auth login`. |
| `GARMINTOKENS holds the token JSON itself` | Set `GARMINTOKENS` to a token folder path, or unset it, then run `garmin auth login`. |
| `Logged in, but could not save the login` | Make the token folder writable, or point `GARMINTOKENS` at a folder you can write, then run `garmin auth login`. |
| `No saved login in` | `garmin auth logout` found no `garmin_tokens.json`. Check `GARMINTOKENS` if the login is saved elsewhere. |
| `GARMINTOKENS holds the token JSON itself, so 'garmin auth logout'` | Unset `GARMINTOKENS` to stop using that login. |
| `garmin-cli does not use` | The token path is a symlink or in another user's home folder. Point `GARMINTOKENS` at a token folder of your own. |
| `Could not delete the saved login` | Make the token folder writable, then run `garmin auth logout` again. |

## Dates

Every date argument takes `today`, `yesterday`, `tomorrow` or `YYYY-MM-DD`.

## Commands

`garmin help` lists the commands. `garmin help <command>` prints one command's
usage, options and an example, the same text as `garmin <command> --help`, for example
`garmin help workout create`. A misspelled command exits with status 2 and suggests
the closest one.

### stats view

```sh
garmin stats view         # today
garmin stats view yesterday
garmin stats view 2026-07-05
```

```json
{
  "date": "2026-07-05",
  "total_kcal": 2450,
  "active_kcal": 620,
  "bmr_kcal": 1830,
  "resting_hr": 54,
  "body_battery_high": 88,
  "body_battery_low": 21,
  "avg_stress": 31
}
```

The daily summary: calories, resting heart rate, the day's highest and lowest body
battery, and average stress. A day that has not synced yet exits with status 1.

### recovery view

```sh
garmin recovery view              # today
garmin recovery view yesterday
garmin recovery view 2026-07-05
```

```json
{
  "date": "2026-07-05",
  "recovery_time_h": 12.5,
  "readiness": {
    "score": 62,
    "level": "MODERATE",
    "feedback": "RECOVERING",
    "factors": {
      "sleep": {"pct": 80, "feedback": "GOOD"},
      "recovery_time": {"pct": 40, "feedback": "MODERATE"},
      "hrv": {"pct": 70, "feedback": "GOOD"},
      "acute_load": {"pct": 90, "feedback": "VERY_GOOD"},
      "sleep_history": {"pct": 60, "feedback": "MODERATE"},
      "stress_history": {"pct": 85, "feedback": "GOOD"}
    }
  },
  "training_status": {
    "status": "PRODUCTIVE",
    "since": "2026-07-01",
    "paused": false,
    "acute_load": 400,
    "chronic_load": 380,
    "chronic_load_min": 300.0,
    "chronic_load_max": 500.0,
    "acwr": 1.05,
    "acwr_status": "OPTIMAL",
    "load_focus": "ANAEROBIC_SHORTAGE",
    "monthly_load": {
      "aerobic_low": {"load": 500.0, "target_min": 400, "target_max": 800},
      "aerobic_high": {"load": 600.0, "target_min": 300, "target_max": 700},
      "anaerobic": {"load": 50.0, "target_min": 100, "target_max": 300}
    }
  },
  "hrv": {
    "status": "BALANCED",
    "last_night_ms": 50,
    "weekly_avg_ms": 52,
    "baseline_low_ms": 45,
    "baseline_high_ms": 60
  }
}
```

Garmin's recovery verdict for one day. `readiness` is the newest training readiness
snapshot of the day, with each contributing factor's percentage and feedback.
`recovery_time_h` is the recovery time left, in hours, from the same snapshot.
`training_status` comes from the primary training device: the status without
Garmin's number suffix (`PRODUCTIVE_3` is `PRODUCTIVE`), the acute and chronic
training load and their ratio (`acwr`), Garmin's load focus feedback, and the
monthly load per intensity with its target range. `hrv` is last night's average HRV, the 7-day average, the balanced
baseline range and the status. Garmin's own keys, such as `MODERATE` or `BALANCED`,
are printed as Garmin sends them.

A section Garmin has no data for that day is `null`. Watches without training
readiness, such as the fenix 6, always print `null` for `readiness` and
`recovery_time_h`. A day with no section at all exits with status 1.

### sleep view

```sh
garmin sleep view 2026-07-05        # the night you woke up from on July 5
garmin sleep view --night-of 2026-07-04  # the same night, by its lights-out date
garmin sleep view                   # last night
```

```json
{
  "date": "2026-07-05",
  "start": "23:10",
  "end": "06:45",
  "duration_min": 410,
  "deep_min": 85,
  "light_min": 230,
  "rem_min": 95,
  "awake_min": 45,
  "score": 81,
  "scores": {
    "rem_percentage": {"value": 22, "qualifier": "EXCELLENT"},
    "stress": {"value": null, "qualifier": "FAIR"}
  }
}
```

Garmin files a night under its wake-up date, so the positional date is the morning
you woke up. `--night-of DATE` takes the date you went to bed and queries DATE+1.
`start` and `end` are local `HH:MM`, `duration_min` is time asleep, and the `*_min`
stages are `null` when Garmin has no value. `score` is the overall sleep score, and
`scores` holds the sub-scores, each with `value` and `qualifier`. A night that has
not synced yet exits with status 1.

### sleep set

```sh
garmin sleep set 2026-07-05 --start 23:10 --end 06:45             # by the wake-up date
garmin sleep set --night-of 2026-07-04 --start 23:10 --end 06:45  # by the lights-out date
```

Moves a night's sleep window on Garmin Connect, like "Adjust sleep times" in the
Garmin Connect app, then prints the night as `garmin sleep view` does. The date works as
in `garmin sleep view` and defaults to today. `--start` and `--end` are both required,
in local `HH:MM`. The end is on the wake-up date; a start earlier than the end is on
the same date, and a later one is on the evening before. Garmin Connect recomputes
the sleep stages at once, but the sleep score may update later. stderr gets
`garmin: Set your sleep to 2026-07-04 23:10 - 2026-07-05 06:45.` A start equal to
the end exits with status 2, and a night that has not synced exits with status 1.

The times are converted with the night's own offsets from Garmin Connect: the start
with the offset at lights-out, the end with the offset at wake-up.

### weight list

```sh
garmin weight list                               # today
garmin weight list --from 2026-07-01 --to 2026-07-05
```

```json
[
  {
    "id": 1752345678901,
    "date": "2026-07-05",
    "time": "07:35:00",
    "weight_kg": 72.4
  }
]
```

One record per weigh-in, with local time. `id` is the ID `weight delete` takes.
Body composition from a smart scale (body fat, muscle mass, body water) is only in
`--raw`. A range with no weigh-ins prints `[]`. Both
`--from` and `--to` default to today, so a `--to` before `--from`, or a `--to` alone
in the past, exits with status 2.

`weight create` logs a manual weigh-in and prints what it logged:
`{"date": "2026-07-05", "time": "07:30:00", "weight": 82.4, "unit": "kg"}`. stderr
gets `garmin: Logged weight 82.4 kg at 2026-07-05 07:30.`

```sh
garmin weight create 82.4                        # kg, now
garmin weight create 181.5 --unit lbs
garmin weight create 82.4 --at "2026-07-05 07:30"  # local time
```

`--at` takes only `YYYY-MM-DD HH:MM`, because a weigh-in needs a time.

`weight delete` deletes a weigh-in from Garmin Connect without asking. Garmin
cannot edit a weigh-in, so to correct one, delete it and add it again.

```sh
garmin weight delete 1752345678901 --date 2026-07-05 --dry-run
garmin weight delete 1752345678901 --date 2026-07-05
```

Take the `id` and the `date` from `garmin weight list`. The command first reads the
weigh-ins of `--date`, so an ID that is not on that date exits with status 1 and
deletes nothing. After the deletion, stdout is `{"deleted": 1752345678901}` and stderr
`garmin: Deleted the weigh-in of 2026-07-05 07:35 (72.4 kg).` `--dry-run` only reads
the weigh-ins: stdout `{"would_delete": 1752345678901}`, stderr
`garmin: Would delete the weigh-in of 2026-07-05 07:35 (72.4 kg).`

### bp list

```sh
garmin bp list              # today
garmin bp list --from yesterday  # --to defaults to today
```

```json
[
  {
    "id": 1752345679012,
    "date": "2026-07-05",
    "time": "08:15:00",
    "systolic": 120,
    "diastolic": 78,
    "pulse": 64,
    "notes": null
  }
]
```

One record per reading, with local time. `id` is the ID `bp delete` takes. A range
with no readings prints `[]`. As with `weight list`, a `--to` before `--from` exits with
status 2.

`bp create` logs a manual reading. It takes systolic and diastolic pressure in mmHg,
whole numbers from 70 to 260 and from 40 to 150. `--pulse` is optional, from 20 to 250.

```sh
garmin bp create 121 79                                    # now
garmin bp create 121 79 --pulse 61 --at "2026-07-05 08:15" --notes "after coffee"
```

`--at` is local time and takes only `YYYY-MM-DD HH:MM`. After the write, the command
reads the readings of that date and prints the stored one, with its `id`. stderr gets
`garmin: Logged blood pressure 121/79, pulse 61, at 2026-07-05 08:15.` When Garmin
does not list the reading yet, stdout is the reading Garmin answered with, and its
`id` is `null`.

`bp delete` deletes a reading from Garmin Connect without asking. Garmin cannot
change the values of a reading, so to correct one, delete it and add it again.

```sh
garmin bp delete 1752345679012 --date 2026-07-05 --dry-run
garmin bp delete 1752345679012 --date 2026-07-05
```

Take the `id` and the `date` from `garmin bp list`. The command first reads the readings
of `--date`, so an ID that is not on that date exits with status 1 and deletes
nothing. After the deletion, stdout is `{"deleted": 1752345679012}` and stderr
`garmin: Deleted the reading of 2026-07-05 08:15 (120/78).` `--dry-run` only reads
the readings: stdout `{"would_delete": 1752345679012}`, stderr
`garmin: Would delete the reading of 2026-07-05 08:15 (120/78).`

### activity list

```sh
garmin activity list                              # the 20 most recent
garmin activity list --type running --limit 5
garmin activity list --from 2026-07-01 --to 2026-07-05
```

```json
[
  {
    "id": 1234567890,
    "date": "2026-07-05 07:00:00",
    "name": "Morning Run",
    "duration_s": 2100.0,
    "distance_m": 7000.0,
    "avg_hr": 148.0,
    "max_hr": 171.0,
    "elevation_gain_m": 45.0,
    "calories": 480.0,
    "aerobic_te": 3.0,
    "anaerobic_te": 0.8,
    "vo2max": 48.0,
    "type": "running",
    "avg_pace_s_per_km": 300
  }
]
```

Activities come newest first. `--type` takes a Garmin activity type such as
`running`, `cycling` or `swimming`. `--limit` caps the count (default 20), with or
without dates, and has no upper bound; garmin fetches only as many pages as it needs.
A `--to` before `--from` exits with status 2.
Running activities get `avg_pace_s_per_km`; other types get `avg_speed_kmh`. A key
Garmin has no value for is left out.

### activity view

```sh
garmin activity view 1234567890
```

```json
{
  "id": 1234567890,
  "date": "2026-07-05T07:00:00.0",
  "name": "Morning Run",
  "duration_s": 2100.0,
  "aerobic_te": 3.0,
  "type": "running",
  "avg_pace_s_per_km": 300,
  "laps": [
    {"duration_s": 300.0, "distance_m": 1000.0, "avg_hr": 142.0, "max_hr": 150.0, "avg_pace_s_per_km": 300}
  ],
  "hr_zones": [
    {"zone": 1, "seconds": 240.0, "low_bpm": 98}
  ]
}
```

One activity by the `id` from `garmin activity list`. It has the same keys as an
`activity list` item, plus `laps` (the same keys per lap, without `type`) and
`hr_zones` (seconds spent in each zone and the zone's lower bound in bpm). An ID that
is not a whole number of 1 or more exits with status 2 before logging in:
`garmin: Invalid activity ID 'abc'. Run 'garmin activity list' to list IDs.`

### activity create

```sh
garmin activity create --type strength_training --start "2026-07-05 18:30" --duration 45
garmin activity create --type running --start "2026-07-05 07:00" --duration 30 --distance 5.2 --name "Park run"
garmin activity create --type walking --start "2026-07-05 12:00" --duration 65 --distance 4.3 --calories 266.7
garmin activity create --file morning-run.fit
cat ride.gpx | garmin activity create --file -
```

Creates a private manual activity on Garmin Connect, for example a gym session or a
run without a watch, then prints it as `garmin activity view` does. `--type` is a Garmin
type key such as `running`, `cycling` or `strength_training`; an unknown key exits
with status 2 and suggests the closest one. `--start` is local
`YYYY-MM-DD HH:MM`, `--duration` whole minutes, and `--distance` kilometers
(default 0). `--calories` sets the kilocalories, a number above 0; without it
Garmin estimates them, often far below its web form's value. `--name` defaults to the type, like `Strength Training`. The time zone
is the machine's, from `TZ` or the `/etc/localtime` link; `--tz Europe/Warsaw`
overrides it, and a machine without one exits with status 2 and asks for `--tz`.
stderr gets `garmin: Created activity "Park run" (ID 1234567890).` When the
activity is created but reading it back fails, stderr adds `garmin: Could not read
activity 1234567890 back. Run 'garmin activity view 1234567890' to see it; running
this command again creates a second copy.`, then the cause, and the exit status is 1.

`--file FILE` uploads a FIT, GPX or TCX file instead, for example an activity
recorded by another app or device; `--file -` reads stdin. The file brings its own
type, time, track and heart rate, so `--file` takes none of the other options:
mixing them exits with status 2. garmin-cli tells the format from the content, not
the extension, and exits with status 2 before it calls Garmin when the file cannot
be read or is not FIT, GPX or TCX. After the upload it waits up to 30 seconds for
Garmin to process the file, then prints the new activity as `garmin activity view` does,
and stderr gets `garmin: Uploaded 'morning-run.fit' as activity 1234567890.` When
Garmin is still processing, stdout is `{"upload_id": 555, "file": "morning-run.fit"}`,
stderr says to look in `garmin activity list` in a minute, and the exit status is 0. A
file Garmin already has exits with status 1:
`garmin: 'morning-run.fit' is already on Garmin Connect as activity 1234567890. Run 'garmin activity view 1234567890' to see it.`

### activity edit

```sh
garmin activity edit 1234567890 --distance 4.3 --calories 266.7
garmin activity edit 1234567890 --start "2026-07-05 12:30" --duration 50
garmin activity edit 1234567890 --name "Park walk" --type walking
```

Changes an activity on Garmin Connect, for example a manual entry logged without
its distance, and prints it as `garmin activity view` does. Only the options given
change, and the activity keeps its ID. The options are the ones of `activity create`:
`--name`, `--type`, `--start`, `--duration` (whole minutes), `--distance`
(kilometers), `--calories` (kilocalories) and `--tz`. `--start` is local time in the
activity's own time zone, or in `--tz` when it is given; `--tz` alone keeps the
local start time. Garmin does not estimate the calories again after an edit: give
`--calories` with a new distance or duration.

A recorded activity, from a watch or an uploaded file, takes only `--name` and
`--type`; the others exit with status 1:
`garmin: Activity 1234567890 is a recording, so its --distance comes from the recording. Edit only --name or --type of a recorded activity.`
No option exits with status 2. The command first reads the activity, so an unknown
ID fails with the `garmin activity view` message and changes nothing. stderr gets
`garmin: Updated activity "Park walk" (ID 1234567890).`

### activity delete

```sh
garmin activity delete 1234567890 --dry-run
garmin activity delete 1234567890
```

Deletes an activity from Garmin Connect, for example a wrong manual entry, without
asking. Take the ID from `garmin activity list`. The command first reads the activity,
so an unknown ID fails with the `garmin activity view` message and deletes nothing. After
the deletion, stdout is `{"deleted": 1234567890}` and stderr
`garmin: Deleted "Park run" (2026-07-05 07:00).` `--dry-run` only reads the
activity: stdout `{"would_delete": 1234567890}`, stderr
`garmin: Would delete "Park run" (2026-07-05 07:00).` An activity without a name
shows as `activity 1234567890`; without a start time, the time is left out.

### activity download

```sh
garmin activity download 1234567890 --output run.fit
garmin activity download 1234567890 --format gpx --output run.gpx
garmin activity download 1234567890 --format gpx --output - | garmin course create --file - --name "Park run"
```

Saves an activity's recording as a file for another tool. `--format` is `fit`
(default), `gpx`, `tcx`, `kml` or `csv`; `csv` holds the splits, not the track.
For `fit`, Garmin sends the original upload as a zip, and garmin-cli writes the FIT
file inside it, not the zip. `--output` is required. An existing file is
overwritten; a folder that does not exist exits 2 before logging in. stdout is
`{"id": 1234567890, "format": "gpx", "file": "run.gpx", "bytes": 48213}` and
stderr `garmin: Saved activity "Park run" as run.gpx (48213 bytes).` An activity
without a name shows as `activity 1234567890`.

`--output -` writes the file itself to stdout, with no JSON and no stderr line, so
it can feed a pipe. When stdout is a terminal, it exits 2 and writes nothing.

The command first reads the activity, so an unknown ID exits 1 and downloads
nothing. Another account's public activity can be read but not downloaded: it
exits 1. A manual activity has no recording: it exits 1 for every format. An
activity uploaded as a GPX or TCX file has no FIT file on Garmin, so `--format fit`
exits 1 and names the format to use, for example `--format gpx`.

### workout list

```sh
garmin workout list                               # the 20 newest workouts
garmin workout list --limit 200
```

```json
[
  {
    "id": 987654321,
    "name": "Intervals 4x1k",
    "sport": "running",
    "estimated_duration_min": 45.5,
    "created": "2026-07-05T08:00:00.0",
    "updated": "2026-07-06T09:00:00.0"
  }
]
```

The workouts in the Garmin Connect workout library, newest created first.
`--limit` caps the count (default 20). An empty library prints `[]`. A key Garmin
has no value for is left out.

### workout view

```sh
garmin workout view 987654321
```

```json
{
  "id": 987654321,
  "name": "Intervals 4x1k",
  "sport": "running",
  "estimated_duration_min": 45.5,
  "created": "2026-07-05T08:00:00.0",
  "updated": "2026-07-06T09:00:00.0",
  "note": "Keep the recoveries easy",
  "steps": [
    {"type": "warmup", "end": "time", "end_value": 600.0, "target": "no.target"},
    {
      "type": "repeat",
      "iterations": 4,
      "steps": [
        {"type": "interval", "end": "distance", "end_value": 1000.0, "target": "pace.zone", "target_low": 3.7, "target_high": 4.0}
      ]
    }
  ]
}
```

One workout by the `id` from `garmin workout list`. It has the same keys as a
`workout list` item, plus `note` and `steps`. `note` is the workout note, `null` when
the workout has none. A step's `end` says when it ends (`time` in
seconds, `distance` in meters, `lap.button`) and `end_value` how much. `target`
is the target type; `target_low` and `target_high` are its limits, for a pace
target in m/s. `description` is the step note. A repeat step has `iterations` and
its own `steps`. A strength step
has `exercise`, the name `garmin exercise list` prints, and, when it has a weight,
`weight` and `weight_unit` (`kilogram`). An exercise missing from garmin-cli's
catalog shows as `CATEGORY/EXERCISE_NAME`.

### workout create

```sh
garmin workout create "6 x 400" "warmup 10min; 6x(run 400m @3:50-4:00; recovery 90s); cooldown 10min"
garmin workout create "Easy 8k" "run 8km @z2" --schedule tomorrow
garmin workout create --file intervals.json --schedule 2026-07-06
cat intervals.json | garmin workout create --file -
garmin workout create --strength --file upper.json
```

Saves a structured workout to the Garmin Connect workout library. Give a running
workout as NAME and STEPS, or any workout as `--file` in Garmin's own JSON format.
`--schedule DATE` also puts the workout on the calendar, and the watch gets it on
its next sync.

STEPS lists the steps, separated by `;`. A step is `KIND END [@TARGET]`:

- KIND is `warmup`, `run`, `recovery` or `cooldown`.
- END is a time (`90s`, `10min`, `1.5min`, `1h`), a distance (`400m`, `5km`) or
  `lap`, which ends the step when you press the lap button. `m` is meters; minutes
  are `min`.
- TARGET is optional: a pace range per km, faster pace first (`@3:50-4:00`), or a
  heart-rate zone (`@z1` to `@z5`).
- `Nx( … )` repeats the steps inside N times. A repeat cannot hold another repeat.

The step string makes running workouts only. garmin-cli checks it before it logs
in: a bad step exits with status 2 and names it, for example
`garmin: Unknown step kind 'jog' in 'jog 10min'. Use warmup, run, recovery or cooldown.`
NAME and STEPS together with `--file` also exit with status 2.

`--file` holds one workout in Garmin's own JSON format, the shape
`garmin workout view ID --raw` prints; `skills/garmin/SKILL.md` has a complete
example and lists the step, end condition and target IDs. Pace targets are in meters
per second. `--file -` reads the workout from stdin. garmin-cli checks only that the
input is a JSON object with `workoutName`, `sportType` and `workoutSegments`, and
exits with status 2 otherwise; Garmin checks the rest.

stdout is
`{"id": 1234567890, "name": "5 x 1 km", "estimated_duration_min": 55.0, "scheduled": "2026-07-06"}`
and stderr
`garmin: Created workout "5 x 1 km" (ID 1234567890) and scheduled it for 2026-07-06.`
For a step string, garmin-cli sends an estimated duration, because Garmin computes
none: a time step as given, a distance step at the middle of its pace range, and a
repeat times its count. `warmup 10min; 6x(run 400m @3:50-4:00; recovery 90s); cooldown 10min`
is 2304 seconds, 38.4 minutes. A step that ends on the lap button, or a distance step
with a heart-rate zone or no target, has no known time: the workout then goes without
an estimate, and `estimated_duration_min` is `null`.
When the scheduling fails, the workout exists without a calendar entry: the command
exits 1 with
`garmin: Created workout "5 x 1 km" (ID 1234567890) but did not schedule it. Schedule it in Garmin Connect; running this command again creates a second copy.`
followed by the cause.

#### Strength workouts

`--strength` reads a shorter file that describes a strength workout: a warm-up,
blocks of sets with exercise and rest steps, and a cool-down.

```json
{
  "name": "Upper A",
  "note": "Workout notes, up to 512 characters",
  "warmup": {"time_s": 300, "note": "Rower"},
  "blocks": [
    {"sets": 3, "steps": [
      {"exercise": "Barbell Bench Press", "reps": 8, "weight_kg": 42.5, "note": "Pause at the chest"},
      {"rest": true, "time_s": 90}
    ]},
    {"sets": 2, "steps": [
      {"exercise": "Plank", "time_s": 40},
      {"rest": true}
    ]}
  ],
  "cooldown": {}
}
```

- `name` and `blocks` are required; `note`, `warmup` and `cooldown` are optional.
- A block repeats its `steps` `sets` times.
- An exercise step names an exercise from `garmin exercise list`. Case, spaces and
  hyphens do not matter (`close grip barbell bench press` works).
- A step ends after `reps` repetitions or `time_s` seconds; with neither, it ends when
  you press the lap button. A rest step is `{"rest": true}` with an optional
  `time_s`. The warm-up and cool-down take `time_s` too.
- `weight_kg` is the weight in kilograms; leave it out for body-weight exercises. It
  is the one number the watch shows for the step. Whether it is per hand or the total
  is your choice; for dumbbells, give the weight per hand and say so in the step
  `note`.
- Garmin has no per-side reps field. For "8 per leg", write `"reps": 8` and say
  "per leg" in the step `note`.
- `note` on a step is shown on the watch, up to 200 characters.
- garmin-cli sends an estimated duration with the workout: `time_s` as given, 3
  seconds per rep, each block times its `sets`, and nothing for a step that ends on
  the lap button. The example above is 722 seconds. When Garmin answers 0, the
  `estimated_duration_min` that `workout create` and `workout edit` print is this
  estimate. A workout sent without an estimate shows Garmin's value, `0.0`.

garmin-cli checks the whole file before it logs in: an unknown key, an unknown
exercise or a bad number exits with status 2 and names the step, for example
`garmin: Step 1 of block 1 in 'upper.json' has an unknown exercise 'barbel bench press'. Did you mean 'Barbell Bench Press'? Find names with 'garmin exercise list --search TEXT'.`
Pounds, calorie and heart-rate end conditions, and Garmin's benchmark weights are
not supported. Output, `--schedule` and errors are the same as for any other
`workout create`.

### workout edit

```sh
garmin workout edit 1234567890 --steps "warmup 15min; 5x(run 1km @4:10-4:20; recovery 2min); cooldown 10min"
garmin workout edit 1234567890 --name "5 x 1 km hills"
garmin workout view 1234567890 --raw > intervals.json
# change intervals.json
garmin workout edit 1234567890 --file intervals.json
garmin workout edit 1234567890 --strength --file upper.json
```

Changes a workout in the Garmin Connect workout library. The workout keeps its ID,
so its calendar entries stay. The command reads the workout first, so an unknown ID
fails with the `garmin workout view` message and changes nothing. stdout is the
updated workout in the `garmin workout view` format and stderr
`garmin: Updated workout "5 x 1 km" (ID 1234567890).`

`--steps` replaces all steps with steps written as for `workout create`, and `--name`
replaces the name; the rest of the workout stays. Give one or both. `--steps` works on
running workouts only; for any other sport the command exits 1 and changes nothing:
`garmin: Workout 1234567890 is not a running workout. Check the ID with 'garmin workout list', or edit it with --file.`
Garmin's duration and distance estimates for the old steps are not sent with the new
steps; garmin-cli sends its own duration estimate for them, as `workout create` does.

`--file` replaces the whole workout with the workout in the file. Start from the
`garmin workout view ID --raw` output and change only what you need. `--file -` reads
the workout from stdin, and the input check is the same as for `workout create`.
`--file` does not combine with `--steps` or `--name`.

`--strength` rebuilds the workout from a file in the short format of
`workout create --strength` (see "Strength workouts" above), so changing an exercise
needs no raw JSON. The file describes the whole workout, its `note` included (the
`note` in `garmin workout view ID`), and
the input check is the same as for `workout create --strength`. The target must be a
strength workout; for any other sport the command exits 1 and changes nothing:
`garmin: Workout 1234567890 is not a strength workout. Check the ID with 'garmin workout list', or edit it without --strength.`
When Garmin answers 0 for the duration, stdout shows the estimate garmin-cli sent,
as `workout create` does. The short format has no pounds, calorie or heart-rate end
conditions, step targets or benchmark weights; edit a workout that uses them with
the `--raw` round trip, or `--strength` drops them.

### workout delete

```sh
garmin workout delete 1234567890 --dry-run
garmin workout delete 1234567890
```

Deletes a workout from the Garmin Connect workout library without asking. Take the
ID from `garmin workout list` or from the output of `garmin workout create`. Garmin also
removes the workout's calendar entries. The command first reads the workout, so an
unknown ID fails with the `garmin workout view` message and deletes nothing. After the
deletion, stdout is `{"deleted": 1234567890}` and stderr
`garmin: Deleted "5 x 1 km".` `--dry-run` only reads the workout: stdout
`{"would_delete": 1234567890}`, stderr `garmin: Would delete "5 x 1 km".` A workout
without a name shows as `workout 1234567890`.

### workout schedule

```sh
garmin workout schedule 987654321 tomorrow
garmin workout schedule 987654321 2026-07-06
```

Puts a workout from the workout library on the Garmin Connect calendar; the watch
gets it on its next sync. stdout is
`{"schedule_id": 123456789, "date": "2026-07-06", "workout_id": 987654321, "name": "Intervals 4x1k"}`
and stderr `garmin: Scheduled workout "Intervals 4x1k" (ID 987654321) for 2026-07-06.`
An unknown workout ID exits 1 before anything is scheduled.

### workout unschedule

```sh
garmin workout unschedule 123456789
```

Takes one entry off the calendar by the `schedule_id` from `garmin workout calendar`.
The workout stays in the workout library. stdout is `{"unscheduled": 123456789}` and
stderr `garmin: Removed calendar entry 123456789.`

### workout calendar

```sh
garmin workout calendar                                  # today to 4 weeks after today
garmin workout calendar --from 2026-07-01                # 2026-07-01 to 2026-07-29
garmin workout calendar --from 2026-07-01 --to 2026-07-31
```

```json
[
  {
    "schedule_id": 123456789,
    "date": "2026-07-06",
    "workout_id": 987654321,
    "name": "Intervals 4x1k"
  }
]
```

The workouts on the Garmin Connect calendar between `--from` and `--to`, both
included, oldest first. `--from` defaults to today and `--to` to 4 weeks after
`--from`; a `--to` before `--from` exits with status 2. Other calendar items, such as
activities, are left out. An empty range prints `[]`.

### exercise list

```sh
garmin exercise list --search "split squat"
garmin exercise list --search press --limit 100
garmin exercise list --category CALF_RAISE --search seated
```

```json
[
  {"name": "Back-foot Elevated Dumbbell Split Squat", "category": "LUNGE"},
  {"name": "Barbell Bulgarian Split Squat", "category": "LUNGE"}
]
```

Exercises from the Garmin Connect strength exercise catalog, sorted by name. A
`name` goes in the `exercise` key of a strength workout file. `--search` keeps the
names that contain every word, in any order, ignoring case, punctuation and the
spaces between words, so `pushup` finds `Push-up`. A word can be part of a longer
one (`raise` finds `Banded Calf Raises`). When no name has every word, the command
prints the closest names instead, closest first, with the stderr line
`garmin: No exercise has every word of 'step down'. Showing the closest names; search again if none fits.`
With no close name either, it prints `[]`.

`--category` keeps one category, in any case; `garmin exercise list --help` lists the
categories, and an unknown one exits with status 2. `--limit` caps the count
(default 20); when it cuts the list, stderr says how many more match, for example
`garmin: 15 more exercises match. Raise --limit to see them.` The catalog comes with
the garminconnect library, so the command needs no login and makes no network call.

### course create

```sh
garmin course create --file hills.gpx --name "Hill repeats" --type trail_running
garmin course create --file hills.gpx                       # running, private
cat hills.gpx | garmin course create --file - --name "Hill repeats"
```

Saves a GPX file as a course in Garmin Connect, in two Garmin steps. The import
step sends the file to Garmin, which parses it into a course object; that object
is temporary, has no ID, and nothing is saved yet. The create step saves it as a
course with its own ID, the one `garmin course view` takes. Garmin rejects the
import object as a save body, so the create step sends only the course fields
Garmin saves, leaves out the empty ones, and fills in the start point (the first
track point), the coordinate system (WGS84) and the source type (GPX) when the
import left them empty. Garmin computes distance and elevation on save. When the
import finds no track, the command exits 1 and saves nothing.

`--name` sets the course name (default: the name Garmin reads from the GPX, else
the file name without `.gpx`, or `Course` for stdin). `--type` takes a Garmin
activity type key, as `garmin activity create` does (default `running`); an unknown
key exits 2 before the import. `--privacy` is `private` (default) or `public`.
`--file -` reads the GPX from stdin.

garmin-cli checks before it calls Garmin that the file is readable XML with a
`<gpx>` root and at least 2 track or route points (`trkpt` or `rtept`), and exits
2 otherwise. TCX and FIT files are not supported. stdout is the saved course, with
the keys of `garmin course view`, and stderr
`garmin: Imported 'hills.gpx' and saved it as course "Hill repeats" (ID 1234567).`
Running it again saves a second copy. `garmin course push` sends the course to
a watch.

### course list

```sh
garmin course list
garmin course list --limit 100
```

```json
[
  {
    "id": 1234567,
    "name": "Hill repeats",
    "type": "trail_running",
    "distance_m": 5321.5,
    "elevation_gain_m": 210.25,
    "elevation_loss_m": 209.75,
    "privacy": "private"
  }
]
```

The courses saved in Garmin Connect, in the order Garmin returns them. `--limit`
caps the count (default 20). No courses prints `[]`. A key Garmin has no value for
is left out.

### course view

```sh
garmin course view 1234567
```

One course by the `id` from `garmin course list` or `garmin course create`, with
the same keys as a `course list` item. `distance_m` and the elevation keys are
meters; Garmin computes them when it saves the course.

### course edit

```sh
garmin course edit 1234567 --name "Hill repeats 2"
garmin course edit 1234567 --privacy public
```

Changes a saved course's name or privacy (`private` or `public`). Only the options
given change; give at least one, or the command exits 2. The command reads the course
first, so an unknown ID fails with the `garmin course view` message and changes
nothing. It then sends the whole course back with the new values, so the track and
the elevation stay as they are. stdout is the stored course, with the keys of
`garmin course view`, and stderr `garmin: Updated course "Hill repeats 2" (ID 1234567).`

For a few minutes after a course is saved or changed, Garmin refuses to change it
again, and the command exits 1 with
`garmin: Garmin is still processing course <id> after a change. Try again in a few minutes.`

### course push

```sh
garmin device list                         # find the watch's id
garmin course push 1234567 --device 3333333333
```

```json
{
  "course_id": 1234567,
  "course": "Hill repeats",
  "device_id": 3333333333,
  "device": "My watch",
  "message_id": 888888
}
```

Queues a saved course for one device, like *Send to Device* in Garmin Connect.
The watch downloads it on its next sync with Garmin Connect. A success means
Garmin accepted the message, not that the course is on the watch yet.

The course ID comes from `garmin course list`, and `--device` takes an `id` from
`garmin device list`; there is no default device. The command fetches the course
and the account's devices first and exits 1, sending nothing, when either ID is
unknown. stderr is
`garmin: Queued course "Hill repeats" (ID 1234567) for device "My watch" (ID 3333333333). The watch gets it on its next sync.`
`message_id` is left out when Garmin's answer has none. `--raw` prints Garmin's
answer to the push. Running it again queues the course again.

garminconnect has no call for this, so garmin-cli posts the device message
itself, through the library's HTTP client and the same endpoint the library's
`push_workout_to_device` uses for workouts. The course fields follow
[bpauli/gccli](https://github.com/bpauli/gccli) (`internal/garminapi/courses.go`,
`SendCourseToDevice`). If Garmin changes the message format, the command fails
with `Garmin Connect rejected the request`.

### course delete

```sh
garmin course delete 1234567 --dry-run
garmin course delete 1234567
```

Deletes a course from Garmin Connect without asking. Take the ID from
`garmin course list`. Garmin deletes the course's PacePro plans with it, and the
stderr line names them. The command first reads the course, so an unknown ID fails
with the `garmin course view` message and deletes nothing. After the deletion,
stdout is `{"deleted": 1234567}` and stderr
`garmin: Deleted course "Hill repeats" and its PacePro plan "Hill repeats 10k".`
With two or more plans the line ends
`and its 2 PacePro plans "Hill repeats 10k", "Hill repeats 5k".` and without plans
it ends after the course. `--dry-run` only reads the course and the plans: stdout
`{"would_delete": 1234567}`, stderr `garmin: Would delete course "Hill repeats" …`.
A course without a name shows as `course 1234567`, a plan without a name as its ID.

For a few minutes after a course is saved, Garmin refuses to delete it, and the
command exits 1 with
`garmin: Garmin is still processing course <id> after a change. Try again in a few minutes.`

### pacepro list

```sh
garmin pacepro list
garmin pacepro list --limit 50
```

```json
[
  {
    "id": 7654321,
    "name": "Hill repeats 10k",
    "course_id": 1234567,
    "split": "elevation",
    "distance_m": 10000.0,
    "goal_time_s": 4000,
    "goal_pace_s_per_km": 400,
    "pacing_strategy": -0.25,
    "uphill_effort": 1.5,
    "splits": 12
  }
]
```

The PacePro plans saved in Garmin Connect, in the order Garmin returns them.
`--limit` caps the count (default 20). No plans prints `[]`. A key Garmin has no
value for is left out.

- `course_id` is the course the plan was made from; `garmin course view` takes it.
- `split` is `km` or `elevation`, the split modes seen on a real account. Any other
  value Garmin sends (for example miles) is printed unchanged.
- `goal_pace_s_per_km` comes from Garmin's goal speed; `splits` is the number of splits.
- `pacing_strategy` and `uphill_effort` are Garmin's slider values, printed unchanged.
  Garmin does not document their scale or which sign means a negative split.

### pacepro view

```sh
garmin pacepro view 7654321
```

```json
{
  "id": 7654321,
  "name": "Hill repeats 10k",
  "split": "elevation",
  "splits": [
    {
      "distance_m": 4000.0,
      "pace_s_per_km": 417,
      "elevation_change_m": 30.5,
      "cumulative_distance_m": 4000.0,
      "cumulative_time_s": 1666.67
    }
  ]
}
```

One plan by the `id` from `garmin pacepro list`, with the `pacepro list` keys and
its splits in order: each split's length, target pace, elevation change from start
to end, and the distance and time from the start at its end. An unknown ID exits 1.

garminconnect 0.3.20 has one PacePro call, `get_pace_bands()`, and no call to
create, edit, delete or send a plan. `pacepro view`, `pacepro create`,
`pacepro edit`, `pacepro delete` and `pacepro push` send the Garmin Connect
website's own requests through the library's HTTP client. Change a plan's split
type, sliders or single paces in Garmin Connect: Training & Planning → PacePro
Pacing Strategies.

### pacepro create

```sh
garmin pacepro create --course 1234567 --goal-time 1:00:00 --dry-run
garmin pacepro create --course 1234567 --goal-pace 5:45 --name "Hill race"
```

Computes a PacePro plan from a saved course and saves it to Garmin Connect. stdout
is the saved plan with the keys of `garmin pacepro view`, and stderr
`garmin: Created PacePro plan 7654321 from course 1234567.` When Garmin accepts
the plan but does not return its ID, stdout is the plan as sent, stderr says
`garmin: Sent a PacePro plan from course 1234567, but Garmin did not return its ID.
Run 'garmin pacepro list' to find it.`, and the exit status is 0. Each run saves a
new plan. `--dry-run` prints the plan it would save and saves nothing.

- `--course` takes an `id` from `garmin course list`. An unknown ID, or a course
  without a GPS track with elevation of at least 1 m, exits 1 before anything is
  saved.
- Give exactly one of `--goal-time H:MM:SS` and `--goal-pace M:SS` (per km).
  The goal pace is turned into a goal time over the course distance. A goal pace
  that gives a goal time under 1 s exits 1 before anything is saved.
- `--name` names the plan (default: the course name).

The plan has a split every km and the website's default sliders (uphill effort 0,
pacing strategy 0). Elevation splits, miles and other slider values are not
supported; make those plans on the website.

The Garmin Connect website computes every split's target pace in the browser and
sends the finished plan; Garmin's servers only store it. garmin-cli computes the
splits with its own algorithm (`src/garmin_cli/pacing.py`, see
[ADR 0001](docs/adr/0001-pacepro-clean-room-algorithm.md)), tuned against plans
saved on the website with the default sliders: ten plans on courses from 5 to
55 km, flat to hilly, with grades per km from −11 % to +13 %. On nine of them every
split is within 3 s/km of the website's, and on the tenth within 3.4 s/km. The
model:

- Each split runs at the goal pace times
  `1 + 1.68 × grade + 2.5 × grade²` on a climb and
  `1 + 1.68 × grade + 10 × grade²` on a descent, where grade is the split's
  elevation change over its length. All splits, the last one included, are then
  scaled to finish in the goal time.
- Near flat, 1 % of grade makes a split about 1.7 % slower uphill or faster
  downhill. Climbs cost a little more as they steepen. On descents the gain peaks
  at about −8 % (7 % faster than flat) and is gone by about −17 %.
- The splits end at the track's great-circle length, which is a little shorter
  than the course distance Garmin shows, as on the website. Each split's grade is
  measured along that length.

### pacepro edit

```sh
garmin pacepro edit 7654321 --name "Hill race"
garmin pacepro edit 7654321 --goal-time 0:58:00
garmin pacepro edit 7654321 --goal-pace 5:40 --name "Hill race"
```

Changes a saved PacePro plan's name, goal or both, and keeps its ID. Give at least
one of `--name`, `--goal-time H:MM:SS` and `--goal-pace M:SS` (per km); with none,
or with both goals, it exits 2. The command first reads the plan, so an unknown ID
fails with the `garmin pacepro view` message and changes nothing. stdout is the
stored plan with the keys of `garmin pacepro view`, and stderr
`garmin: Updated PacePro plan "Hill race".`

- A new name alone keeps the plan's splits and settings.
- A new goal recomputes every split from the plan's course with the same algorithm
  as `pacepro create`, so the course needs a GPS track with elevation. A goal pace
  is turned into a goal time over the course distance. The plan is then saved with
  km splits and the default sliders, even when it had elevation splits, other
  slider values or paces edited by hand on the website. When it had any of those,
  stderr says so: `garmin: Updated PacePro plan "Hill race"; it now has km splits
  at the default sliders.`

### pacepro delete

```sh
garmin pacepro delete 7654321 --dry-run
garmin pacepro delete 7654321
```

Deletes a PacePro plan from Garmin Connect without asking. Take the ID from
`garmin pacepro list`. The command first reads the plan, so an unknown ID fails with
the `garmin pacepro view` message and deletes nothing. After the deletion, stdout is
`{"deleted": 7654321}` and stderr `garmin: Deleted PacePro plan "Hill repeats 10k".`
`--dry-run` only reads the plan: stdout `{"would_delete": 7654321}`, stderr
`garmin: Would delete PacePro plan "Hill repeats 10k".` A plan without a name shows
as `PacePro plan 7654321`.

### pacepro push

```sh
garmin device list                         # find the watch's id
garmin pacepro push 7654321 --device 3333333333
```

```json
{
  "plan_id": 7654321,
  "plan": "Hill repeats 10k",
  "device_id": 3333333333,
  "device": "My watch"
}
```

Queues a PacePro plan for one device, like *Send to Device* in Garmin Connect. The
watch downloads it on its next sync with Garmin Connect. A success means Garmin
accepted the plan, not that it is on the watch yet.

The plan ID comes from `garmin pacepro list`, and `--device` takes an `id` from
`garmin device list`; there is no default device. The command fetches the plan and
the account's devices first and exits 1, sending nothing, when either ID is
unknown. stderr is
`garmin: Queued PacePro plan "Hill repeats 10k" (ID 7654321) for device "My watch" (ID 3333333333). The watch gets it on its next sync.`
A plan without a name shows as `PacePro plan 7654321`, and a key with no value is
left out of stdout. `--raw` prints Garmin's answer to the push, which is `{}`
because Garmin answers with no body. Running it again queues the plan again.

The command sends only the plan. The watch runs a PacePro plan with its course, so
the course has to reach the watch too: if it does not arrive with the plan, push it
with `garmin course push` and the plan's `course_id`.

garminconnect has no call for this, so garmin-cli sends the website's own request
through the library's HTTP client. If Garmin changes it, the command fails with
`Garmin Connect rejected the request`.

### device list

```sh
garmin device list
```

```json
[
  {
    "id": 3333333333,
    "name": "My watch",
    "model": "fēnix 6 Pro"
  }
]
```

The devices registered to the Garmin Connect account. `id` is what
`garmin course push --device` and `garmin pacepro push --device` take, `name` is the device's name in Garmin Connect,
and `model` its product name. A key Garmin has no value for is left out. No
devices prints `[]`.

## Raw output

`stats view`, `recovery view`, `sleep view`, `weight list`, `bp list`, `activity list`,
`activity view`, `workout list`, `workout view`, `workout calendar`, `course list`,
`course view`, `course push`, `pacepro list`, `pacepro view`, `pacepro push` and
`device list` accept `--raw`. It
prints the full Garmin response instead of the summary. `activity view --raw` combines
three responses under `summary`, `splits` and `hr_zones`, and `recovery view --raw`
under `training_readiness`, `training_status` and `hrv`. `workout calendar --raw`
prints Garmin's calendar items for the workouts in the range, without the other
item types. `stats view --raw` and
`recovery view --raw` skip the not-synced check.

## Output and exit codes

Results go to stdout as JSON, except for `activity download --output -`, which
writes the downloaded file. Summary floats are rounded to two decimals; `--raw`
output is not. Errors go to stderr as one line,
`garmin: <What happened.> <What to do.>`.

| Code | Meaning | Example |
|---|---|---|
| 0 | Success | JSON on stdout |
| 1 | Garmin error, data not synced yet, login error, or a bug | `garmin: Not logged in: no valid saved login in ~/.garminconnect. Run 'garmin auth login'.` |
| 2 | Bad arguments | `garmin: Unknown command 'slep'. Did you mean 'sleep'?` |

Messages for status 1:

| Case | Message |
|---|---|
| `stats view` day not synced | `garmin: No daily summary for <date> yet. Sync your watch with Garmin Connect, then try again.` |
| `recovery view` day not synced | `garmin: No recovery data for <date> yet. Sync your watch with Garmin Connect, then try again.` |
| `sleep view` night not synced | `garmin: No sleep data for the night ending <date> yet. Sync your watch with Garmin Connect, or use --night-of if <date> is the night you went to bed.` |
| `sleep view --night-of` night not synced | `garmin: No sleep data for the night of <date> yet. Sync your watch with Garmin Connect, then try again.` |
| `sleep set` night has no time zone | `garmin: Garmin Connect sent no time zone for the night ending <date>, so garmin-cli cannot convert the times. Adjust the sleep times in the Garmin Connect app.` |
| `activity view <id>` not found | `garmin: No activity with ID <id>. Run 'garmin activity list' to list recent IDs.` |
| `activity download <id>` of a manual activity | `garmin: Activity <id> is a manual entry, so it has no recording to download. Run 'garmin activity view <id>' to see it.` |
| `activity download <id>` of another account's activity | `garmin: Cannot download activity <id>: it belongs to another account. Download your own activities only.` |
| `activity download <id>` as `fit` of an uploaded GPX file | `garmin: Activity <id> was uploaded as a GPX file, so Garmin has no FIT file for it. Use --format gpx.` |
| `workout view <id>`, `workout edit <id>` or `workout schedule <id>` not found | `garmin: No workout with ID <id>. Run 'garmin workout list' to list IDs.` |
| `course view <id>` not found | `garmin: No course with ID <id>. Run 'garmin course list' to list IDs.` |
| `course delete <id>` not found | `garmin: No course with ID <id>. Run 'garmin course list' to list IDs.` |
| `course delete <id>` course saved minutes ago | `garmin: Garmin is still processing course <id> after a change. Try again in a few minutes.` |
| `course push <id>` course not found | `garmin: No course with ID <id>. Run 'garmin course list' to list IDs.` |
| `course push --device <id>` device not found | `garmin: No device with ID <id>. Run 'garmin device list' to list IDs.` |
| `pacepro create --course <id>` course not found | `garmin: No course with ID <id>. Run 'garmin course list' to list IDs.` |
| `pacepro create` or `pacepro edit` course without a track, or a point without elevation | `garmin: Course <id> has no track with elevation, which PacePro needs. Pick another course from 'garmin course list'.` |
| `pacepro create` or `pacepro edit` track under 1 m | `garmin: Course <id> has a track with no length, which PacePro needs. Pick another course from 'garmin course list'.` |
| `pacepro create` or `pacepro edit` goal pace gives under 1 s | `garmin: Course <id> is too short for a goal pace of <M:SS> per km: the goal time rounds to 0 s. Give a slower --goal-pace or a --goal-time.` |
| `pacepro edit <id>` plan not found | `garmin: No PacePro plan with ID <id>. Run 'garmin pacepro list' to list IDs.` |
| `pacepro push <id>` plan not found | `garmin: No PacePro plan with ID <id>. Run 'garmin pacepro list' to list IDs.` |
| `pacepro push --device <id>` device not found | `garmin: No device with ID <id>. Run 'garmin device list' to list IDs.` |
| `course create` import has no track | `garmin: Garmin found no track in '<file>', so no course was saved. Check that the file imports in Garmin Connect's course import.` |
| `workout unschedule <id>` not found | `garmin: No calendar entry with schedule ID <id>. Run 'garmin workout calendar' to list schedule IDs.` |
| Rate limit | `garmin: Garmin is rate-limiting requests from this machine. Wait a few minutes and try again.` |
| Tokens expired | `garmin: Not logged in: no valid saved login in ~/.garminconnect. Run 'garmin auth login'.` |
| Unreadable response | `garmin: Garmin Connect sent a response garmin-cli could not read. Try again in a few minutes; if it keeps failing, rerun with --debug and report it at https://github.com/PatrykPodworski/garmin-cli/issues.` |
| Network failure | `garmin: Could not reach Garmin Connect (<reason>). Check your internet connection and try again.` |
| Ctrl-C | `garmin: Interrupted.` |
| Bug in garmin-cli | `garmin: Unexpected error (<reason>). Rerun with --debug and report it at https://github.com/PatrykPodworski/garmin-cli/issues.` |

`<reason>` is `<error type>: <first line of the message>`, with URL query strings
shortened to `?…`, `Bearer` values to `Bearer …`, and the whole cut to 100 characters.

When the reader of stdout closes the pipe early, as `garmin … | head` does,
`garmin` stops writing and exits 1 without a message.

`--debug` prints the full Python traceback for an unexpected error instead of the
one-line message. It goes anywhere in the command line: `garmin --debug stats view`
and `garmin stats view --debug` both work.

Include the output of `garmin --version` when you report a bug.

## Stability

From 1.0 on, command names and verbs, flags, exit codes, and the keys and value types
of the JSON output change only in a new major version. A new command, verb, flag or JSON
key comes in a minor version (1.1, 1.2), so scripts must accept JSON keys they do not
know. `--raw` output and the wording of error messages can change in a minor version;
errors stay one `garmin: …` line on stderr. The decision is in
[ADR 0002](docs/adr/0002-stability-policy.md).

## Use from an agent

`skills/garmin/SKILL.md` tells Claude Code and similar agents when and how to call
`garmin`. Install it from a clone:

```sh
ln -s "$PWD/skills/garmin" ~/.claude/skills/garmin
```

## Development

```sh
uv sync
uv run mypy
uv run pytest
uv run ruff check
uv run ruff format --check
uv run typos
uv run vulture
uv run deptry src
uv run zizmor .github
uv run python scripts/check_adrs.py
```

Test and fixture rules are in [CLAUDE.md](CLAUDE.md).

## Release

A release is a `vX.Y.Z` tag and a GitHub release whose notes are the version's
[CHANGELOG.md](CHANGELOG.md) entry. Patryk says yes before each tag and release.

1. In a pull request for the release issue:
   - Run `uv version X.Y.Z`. It sets `version` in `pyproject.toml` and updates
     `uv.lock`.
   - In `CHANGELOG.md`, rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`, add
     an empty `## [Unreleased]` above it, and update the links at the bottom.
   - In `README.md`, under Install, change the tag in the install line and the
     sentence below it to `vX.Y.Z`.
2. After the pull request merges, tag the merge commit on `main` and push the tag:

   ```sh
   git switch main && git pull
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

3. The `Release tag` workflow (`.github/workflows/release.yml`) fails when the tag is
   not `v` plus the `pyproject.toml` version, or when `CHANGELOG.md` has no dated
   `## [X.Y.Z]` entry. If it fails, delete the tag with
   `git push origin :refs/tags/vX.Y.Z` and `git tag -d vX.Y.Z`, fix the version or the
   changelog in a new pull request, and start again at step 2.
4. When the workflow passes, create the release from the changelog entry:

   ```sh
   awk '/^## \[X.Y.Z\]/ {f = 1; next} /^## \[/ || /^\[.*\]: / {f = 0} f' CHANGELOG.md > temp/notes.md
   gh release create vX.Y.Z --verify-tag --title vX.Y.Z --notes-file temp/notes.md
   ```
