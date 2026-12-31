# The data files

Everything recorded is in [`data/`](../data) as JSON. [Back to the README](../README.md)

Times are UTC. Days are Pacific, except in `server_history.json`, which uses UTC dates. Players, alliances and servers are listed by ID, because names change.

## Our alliance

| File | What it holds |
|---|---|
| `state.json` | The roster now, with every member's stats. The only file the page can't do without |
| `events.json` | Every change: who joined, who left, new ranks, levels and names |
| `history.json` | How each member's stats change. Every refresh for 14 days, then one a day |
| `past_power.json` | Each member's max power 90, 30 and 7 days before we first looked them up, read once from their own page |
| `former.json` | Everyone who has left, and where they went |

In `history.json`, each stat is a list of `[index into times, value]`, written only when the value changes.

## Our server

| File | What it holds |
|---|---|
| `directory.json` | Every alliance on the server |
| `alliances.json` | A summary of each one we follow, with any former names |
| `alliances/<id>/` | Each one's roster, changes and history, in the same form as ours |
| `smaller.json` | Who was in each smaller alliance when it was last read |
| `balance.json` | Each alliance's `[members, power, max power]` for every day since December 26, 2026, from the last check of that day |
| `moves.json` | Who moved between alliances |
| `joined.json` | How many of today's members joined on each date, from stfc.pro |
| `ops.json` | How many players in an alliance are at each ops level, one row a day |
| `ops_base.json` | Everyone's level, alliance and name, which `ops.json` compares with |

- **`smaller.json`** lists people as `[name, level, power, max power]`. `gone` holds who has dropped off a list in the last three days. Smaller alliances have a folder in `alliances/` too, with at most one point a day.
- **`ops.json`** also has who joined, left or levelled up since the day before: `moved` is `"50>51": 1`. `who` names them as `[player, name, level before, level now, alliance]`, with nothing before for someone who joined and nothing now for someone who left; names are kept for 90 days, counts for good. Levels are stored, not grades; `GRADES` in `site/index.html` says where each grade begins.
- **`moves.json`** has `places`, each player's last known alliance, and `moves`, which lists `from` and `to`:

| Value | Meaning |
|---|---|
| `from` or `to` of 0 | No alliance |
| `from` of null | We hadn't seen them in any alliance on the server (before December 28, 2026, in any we followed) |
| `time` | When we noticed they had left |
| `none_at` | When we first saw them without an alliance, from December 29, 2026 |
| `arrived` | When we saw them in the next one, from December 29, 2026 |
| `end` | What stfc.pro shows while they are still being looked up: `none` or `unlisted` |

## Every US server

| File | What it holds |
|---|---|
| `servers.json` | The latest comparison of US servers |
| `server_history.json` | One snapshot a day since December 23, 2026: `[players, average level, total power, incursion wins, losses]` |
| `us_ops.json` | `{server: {day: {levels, alliances}}}`: how many players are at each ops level, about once a week |
| `us/days/<day>.json` | `{server: {at, alliances: {ID: [members, power]}}}`, each server's list of alliances that day |
| `us/names/<server>.json` | Each alliance's `[tag, name, first seen]`, with a new entry when it is renamed |
| `us/tried.json` | Servers that were read but couldn't be saved, so that they also wait a week |

- An older server reading from June 1, 2026 was left out because nothing independent confirms it.
- `us/` isn't published on the page. It is kept for the day the page covers more than Server 63.
- `us_ops.json` covers alliances with 20 or more members, and only counts are saved, never who. Alliances that look abandoned (under `EMPTY_POWER` per member) are skipped and counted in `empty`. So are those whose page lists nobody, as long as they hold no more than 2% of the power read. If they hold more, nothing is saved for that server.

## The project itself

`runs.json` is the log behind the [operations page](https://billylokhl.github.io/stfc-pro-dashboard/operations.html). `runs` has one entry for each job in the last year: when it began, what started it (`why`), how many changes it found (nothing if it didn't read our server), seconds taken, pages read by purpose, refusals and failed tries. `days` keeps each day's totals for good, with the size of the saved data and what each tab downloads, in bytes. It has counts only, nothing about players.

`visits.json` has the visits to each tab for each UTC day since December 27, 2026, from GoatCounter. `settled` is the last day that won't be read again. `detail.hours` has the visits in each UTC hour that had any, in the order of `tabs`, kept for good. `sizes` and `errors` add up the last four weeks.

## Rebuilt on every run

These aren't saved in the project. `python scripts/track.py overview` makes the first three again.

| File | What it holds |
|---|---|
| `overview.json` | Everyone in the alliances we follow, with the career totals that Depth adds up |
| `pvp.json` | 90 days of PvP |
| `changes.json` | 90 days of ops level, rank and name changes in every alliance, for Changes on the Server 63 tab. Each is `[time, type, player, name, level, from, to, alliance]` |
| `status.json` | When the last check ran |
| `job.json` | What one job has read so far, until it is added to `runs.json` |
| `pending.json` | Changes waiting to be posted to Discord |
