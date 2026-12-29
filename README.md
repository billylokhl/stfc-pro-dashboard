# STFC dashboard

A [public dashboard](https://billylokhl.github.io/stfc-pro-dashboard/) for *Star Trek Fleet Command* players. It keeps a history of what stfc.pro shows only for the present, so people can see how their alliance and server change over time. It has three tabs:

- **Alliances:** who is in each alliance on server 63, how active they are, and how their stats, ranks and names change.
- **Server 63:** the server as a whole, including its population, balance of power, PvP and who moved between alliances.
- **Servers:** how every US server compares.

GitHub Actions reads [stfc.pro](https://stfc.pro) every few hours, saves what it finds in `data/`, and publishes the page on GitHub Pages. Discord alerts about Obsidian Order's roster are optional.

## Set up

1. Create a GitHub repository and push these files to `main`. On a free plan it must be public for Pages to work.
2. Go to **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Go to **Actions > Track roster > Run workflow**. The first run saves the starting roster, so it reports no changes.

If you pushed before step 2, that first run fails at the publishing step. Run it again.

## Discord alerts

1. In Discord, open **Channel settings > Integrations > Webhooks**, create a webhook and copy its URL.
2. In GitHub, go to **Settings > Secrets and variables > Actions** and add a secret named `DISCORD_WEBHOOK_URL`.
3. Run the workflow with **Send a test message to Discord** ticked.

Keep the URL secret: anyone who has it can post to the channel. Nothing is posted when nothing changed.

## How it behaves

- Players are matched by ID, so a rename is not a departure.
- Change times are when the tracker noticed, not when it happened in the game. stfc.pro refreshes on its own schedule, which can be hours apart.
- Someone who drops off the list is marked "may have left" and only recorded as left once a later stfc.pro refresh agrees, usually about 3 hours later. This keeps a site glitch out of the history.
- "Missed last refresh" on the dashboard means a player's record is over 3 hours behind the rest. They may have left.
- If the page is blocked, incomplete, or 30% of members vanish at once, the run fails and saved data is untouched. GitHub can email you about failed runs.

- The roster can be filtered by name, rank and any stat. Tick "Old names too" to find someone by a name they used since tracking began. Filters combine, each can be a minimum, a maximum or a range, and values can be typed as 200K, 1.5B, 3T, 2Q or 1Qi.
- Stats come from the same page as the roster, so they can trail a player's own stfc.pro page by a few hours.

## Progress

`data/history.json` records how each member's stats change, for the Progress section. It keeps every stfc.pro refresh for 14 days, then one a day. Each stat is a list of `[index into times, value]`, written only when the value changes. Pointing at, tapping or arrowing along a curve shows the nearest real reading, never a value between two.

`data/past_power.json` holds each member's max power from 90, 30 and 7 days before we first looked them up, read once from their own stfc.pro page. It is the only stat stfc.pro shows any history for, so the 90-day view is only complete for max power until we have tracked for that long. Charts always show the whole period chosen, with the part we have no data for shaded.

## Activity

Shows who has been quiet and how regularly people play. "Simple", the view it opens in, lists everyone once over the number of days entered: quiet, some days or every day (with 1 day, just quiet or active). Beside each name is how long they have been quiet, how many of the days they played, or their streak, and each group is sorted by it: longest quiet, fewest days and longest streak first, then A to Z. Streaks are stfc.pro's `consecutive_days_active`, which it updates once a day at about midnight UTC and has counted since January 1, 2025, or our own count if that is longer. If its streak runs on past a day we saw nothing, that day counts as played. Selecting a name opens that player's last 7 days and a few details, one player at a time. "Day by day" is the full table, with filters and sorting. The number of days is shared by both views, but Simple ignores the table's filters. A reader's choice of view is kept in their own browser. Links made before there were two views open Day by day.

A day counts as active when a stat only the player can raise goes up (`DOES` in `site/index.html`). Power, rankings and player power destroyed are left out because they change while someone is away, and ISO contributed because players report that it is wrong. Boxes and details give amounts only for the stats that say something about how much someone played (`TELLS`). Days run midnight to midnight Pacific for every reader, so everyone sees the same boxes.

Activity counts as soon as it is seen, even on a day that isn't over. Calling a day quiet needs the whole day: today, the first day, days with no check after noon Pacific, days before someone joined and days when stfc.pro's data for them was out of date show as "no data" unless they were active. stfc.pro's numbers are occasionally wrong for one refresh (42 members' player power destroyed dipped together on December 25, 2026). Progress shows them as reported; Activity ignores a rise that is taken back, so an error can't mark someone active. Find, rank and stat filters work as in Roster but are separate from it, and the summary and daily percentages describe whoever matches. Select a column heading to sort. Pointing at or tapping a box lists what went up that day, or why there is nothing to show. "Last active" is a range, such as "6–16 hours ago": it runs from the update where someone's newest rise appeared back to the update of that stat before it. Most stats refresh on stfc.pro about three times a day. Quiet lengths can't be chosen until there is enough history.

## Former members

Everyone who leaves is looked up on their own stfc.pro page every few hours, so the dashboard can show their current alliance and progress. `data/former.json` keeps each person's moves. Someone who rejoins stays on the list, marked as back, and is followed again if they leave a second time. "Not on stfc.pro" means the site has no page for them, which can mean the account was deleted. Their last known details are kept, and they are tried again daily for a month, then weekly.

## Other alliances and moves

Each check reads the server's own page, which lists every alliance on it, then the page of each alliance we follow. An alliance is followed once it has 20 members (`FOLLOW_FROM` in `scripts/track.py`), up to 30 alliances, and from then on even if it shrinks. New alliances are picked up, renamed ones keep their history because everything goes by ID, and one that disbands keeps its history but isn't read again unless it returns.

Alliances too small to follow are read about once a day, a share of them each run (`SMALL_LIMIT`, `SMALL_EVERY`). This also lets the page say where someone came from and count their strong players. Each has the same files in `data/alliances/<id>/` as a followed one, with at most one point a day. They have no Activity section, because one reading a day can't say which days someone played. If one grows enough to be followed, those daily points are set aside in `daily.json` and its history starts afresh. The "Small alliances" button after the others opens a second row, those with two or more members first, and each opens like any other alliance. Until its full roster has been read, only its members are listed (`#small-roster?a=<id>`). Players with no alliance aren't covered: stfc.pro lists them only through its `/api/`, which robots.txt disallows.

The Alliances view has a button for every alliance, ours first and then by power; the title is a menu of their full names. Further down the page, the bar at the top has the same menu, and choosing there keeps the section you are in at the same height on screen. The section you are in is the one filling most of the screen, not the last heading to pass the bar. Links to one carry its ID, as in `#roster?a=1800252084`. The page loads only the alliance shown. Activity lists every alliance's members by name, the same way as ours.

The **Server 63** view (`#moves`, its original name) is about our server as a whole. "Balance of power" is each alliance's share of the power held by the alliances we follow, "Depth" is how much its strongest members hold, and "Strongest players" is where the top 50, 100 or 200 are. All three can use power, which is what players have at that moment and can swing by tens of billions in hours, or max power, the most they have ever had.

"PvP" is player ships destroyed and player damage done each Pacific day, worked out from the rises in each player's totals, with rises that are taken back left out as in Activity. stfc.pro updates those totals about three times a day and doesn't say who was fought or on which server. The 24-hour and 3-day views have one bar for each batch of updates instead of one a day, in the reader's own time zone. When each update happened is worked out from all the alliances together (`update_times`), so one we read late still lands in the right bar. Power destroyed isn't used because it often drops and returns by billions across whole alliances.

Below those it shows who went where, each alliance's gains and losses, every move, and how many joined and left each month. Joining dates go back years; departures are only known since recording began, and the chart shades the months before that.

- `data/server_history.json` keeps each US server's players, average ops, power, wins and losses, once a day since December 23, 2026. An older reading from June 1, 2026 was left out because nothing independent confirms it. The Population sections are drawn from it.
- `data/us/` holds every US server's list of alliances, for the day the page covers more than Server 63. `days/<Pacific day>.json` has `{server: {at, alliances: {ID: [members, power]}}}`, and `names/<server>.json` has each alliance's `[tag, name, first seen]`, with a new entry when it is renamed. It isn't published on the page. The `others` job in `track.yml` reads it in batches of up to 25 pages (`US_LIMIT`), each server once a day, after our own check has finished.
- `data/us_ops.json` has `{server: {day: {levels, alliances}}}`: how many players are at each ops level in the alliances with 20 or more members, for every US server, about once a week each. Only counts are saved, never who. Alliances that look abandoned (under `EMPTY_POWER` per member, as dozens on Server 13 are) are skipped and counted in `empty`. The same job reads at most about 75 rosters a run (`US_OPS_LIMIT`) and 10 servers a day (`US_OPS_DAY`), and saves a server only when all its alliances were read. Alliances whose page lists nobody count as `empty` too, as long as they hold no more than 2% of the power read. If they hold more, nothing is saved, and `data/us/tried.json` remembers the day so that server also waits a week.
- `data/ops.json` counts everyone in an alliance on our server by ops level, one row per Pacific day, with who joined, left or levelled up since the day before (`moved` is `"50>51": 1`). Levels are stored, not grades; `GRADES` in `site/index.html` says where each grade begins. The start of G2 (ops 15) is our assumption. `data/ops_base.json` holds the levels it compares with.
- `data/directory.json` is the server's whole list. `data/alliances.json` summarises the ones we follow, with any former names. `data/alliances/<id>/` holds each one's roster, changes and history, in the same form as ours.
- `data/balance.json` keeps each alliance's `[members, power, max power]` for every Pacific day, from the last check of that day. It began on December 26, 2026. `data/overview.json` lists everyone in the alliances we follow, with the career totals the Depth card adds up (`CAREER` in `scripts/track.py`), and `data/pvp.json` holds 90 days of PvP; both are rebuilt on every run and not committed.
- `data/smaller.json` holds who was in each smaller alliance when it was last read, as `[name, level, power, max power]`, and in `gone` who has dropped off a list in the last three days.
- `data/moves.json` logs who moved. `places` is each player's last known alliance and `moves` lists `from` and `to`. An ID of 0 means no alliance; a `from` of null means we hadn't seen them in any alliance on the server (before December 28, 2026, in any we followed). While someone is still being looked up, `end` says what stfc.pro shows so far: `none` or `unlisted`. Someone who leaves is looked up on their own page for up to three days. If they still have no alliance, or can't be found, that is what is recorded. `time` is when we noticed they had left. From December 29, 2026, `none_at` is when we first saw them without an alliance, and `arrived` when we saw them in the next one.
- `data/joined.json` counts today's members by the date stfc.pro says they joined.
- A list that suddenly shrinks by 30% or disappears is believed only after 12 hours, so a real merger is recorded and a site fault isn't. People who turn up in another alliance are logged straight away.
- Quick hops between two checks can't be seen, and move times are when the tracker noticed.

## Server view

The **Servers** switch compares every US server on [stfc.pro/servers](https://stfc.pro/servers) and highlights the alliance's own. Add `#servers` to the address to link straight to it. Every section on both views has a Share button that copies a link to it with the settings chosen there, such as `#activity?quiet=7&days=14`. Links carry settings, not data: "last 7 days" always means the latest 7 days, so use Pick dates to share a fixed period. It refreshes at most once a day, during a roster check. `data/server_history.json` keeps one snapshot a day as `[players, average level, total power, incursion wins, losses]`.

## Change things

- **Another alliance:** change `ALLIANCE_ID` in `scripts/track.py`, then delete `data/state.json` and `data/events.json`.
- **How often it checks:** edit `cron` in `.github/workflows/track.yml`. GitHub skips many scheduled runs, so it asks for three an hour; expect one every few hours. Pushing a change also starts a run, but no alliance's page is read again within about two hours (`ALLIANCE_EVERY`), ours included. For reliable timing, start the workflow from another scheduler.
- **Run the tests:** `python -m unittest discover tests`

## Finding your way around

A bar of icons stays at the top and jumps to each section on the tab. It highlights the one being read, and its arrow goes back to the top. Long lists open with their first rows and a "Show all" button; our own alliance or server is always included where the list is of alliances or servers.

Each section has an arrow that hides it. The choice is kept in that browser only, and a link or a tap on the bar opens the section anyway.

## Visitor counts

Code changes go through a pull request, where `checks.yml` runs the tracker tests and opens the page at 10 screen sizes. Nothing is published until it is merged.

After each run, a second job named `look` opens the published page at a phone and a desktop size and checks for script errors, files that don't load, empty tables and layout problems. If it finds any, the run fails and GitHub emails about it; the details are at the top of the run's page. It also runs `track.py health`, which fails when rosters or server lists are overdue (`OVERDUE`), because one failed step doesn't stop the others. The Server 63 tab shows a notice when the other alliances haven't been read for a day.

The public page counts visits with [GoatCounter](https://www.goatcounter.com/) at `stfc-s63.goatcounter.com`, which needs Billy's sign-in. Each tab counts once per visit as `/alliance`, `/our-server` or `/servers`; which alliance or player someone looks at isn't sent. Script errors on a reader's device are counted there too, as events starting with `error:`, with the message and line number only. No cookies are set. Copies and local tests aren't counted. To leave your own browser out, open the page once with `#toggle-goatcounter` at the end of the address, in a new tab; do it again to undo.
