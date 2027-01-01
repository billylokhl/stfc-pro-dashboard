# What the numbers mean

How each part of the dashboard is worked out, and what it can't tell you. [Back to the README](../README.md)

- [Things that apply everywhere](#things-that-apply-everywhere)
- **Alliances:** [Roster](#roster), [Activity](#activity), [Progress](#progress), [Former members](#former-members), [Which alliances are covered](#which-alliances-are-covered)
- **Server 63:** [Population and grades](#population-and-grades), [Power](#power), [Depth](#depth), [PvP](#pvp), [Changes on the server](#changes-on-the-server), [Moves](#moves)
- **Servers:** [Comparing servers](#comparing-servers)
- [Finding your way around](#finding-your-way-around)

## Things that apply everywhere

- **Players and alliances are matched by ID,** so a new name is not a departure.
- **Times are when the tracker noticed,** not when something happened in the game. stfc.pro refreshes on its own schedule, which can be hours apart.
- **Exact times are in your time zone.** Activity, PvP and Balance of power go by whole Pacific days for every reader, so everyone sees the same boxes and bars.
- **Numbers are shown as stfc.pro reports them,** errors included. Its pages can trail a player's own page by a few hours.
- If a page is blocked, incomplete, or 30% of our members vanish at once, the run fails and saved data is untouched.

## Roster

- Filter by name, rank and any stat. Filters combine, and each can be a minimum, a maximum or a range. Values can be typed as 200K, 1.5B, 3T, 2Q or 1Qi.
- "Old names too" finds someone by a name they used since tracking began.
- **"May have left"** means someone dropped off the list. They are recorded as having left only once a later stfc.pro refresh agrees, usually about 3 hours later. This keeps a site glitch out of the history.
- **"Missed last refresh"** means a player's record is over 3 hours behind the rest. They may have left.

## Activity

Shows who has been quiet and how regularly people play. It is a sign, not proof.

**Two views.** "Simple" opens first and lists everyone once, over the number of days entered: quiet, some days or every day (with 1 day, just quiet or active). Beside each name is how long they have been quiet, how many of the days they played, or their streak, and each group is sorted by it: longest quiet, fewest days and longest streak first, then A to Z. Selecting a name opens that player's last 7 days. "Day by day" is the full table, with filters and sorting. The number of days is shared by both views, but Simple ignores the table's filters. Your choice of view is kept in your own browser. Links made before there were two views open Day by day.

**What counts as active.** A day is active when a stat only the player can raise goes up (`DOES` in `site/index.html`). Power, rankings and player power destroyed are left out because they change while someone is away, and ISO contributed because players report that it is wrong. Amounts are shown only for stats that say something about how much someone played (`TELLS`).

**What counts as quiet.** Activity counts as soon as it is seen, but calling a day quiet needs the whole day. These show as "no data" unless the player was active:

- today, and the first day of tracking
- days with no check after noon Pacific
- days before someone joined
- days when stfc.pro's data for them was out of date

**Streaks** are stfc.pro's `consecutive_days_active`, which it updates once a day at about midnight UTC and has counted since January 1, 2025, or our own count if that is longer. If its streak runs on past a day we saw nothing, that day counts as played.

**"Last active"** is a range, such as "6–16 hours ago". It runs from the update where someone's newest rise appeared back to the update of that stat before it. Most stats refresh about three times a day.

**Mistakes in the source.** stfc.pro's numbers are occasionally wrong for one refresh: 42 members' player power destroyed dipped together on December 25, 2026. Progress shows them as reported. Activity ignores a rise that is taken back, so an error can't mark someone active.

Select a column heading to sort. Pointing at or tapping a box lists what went up that day, or why there is nothing to show. The summary and daily percentages describe whoever matches the filters. Quiet lengths can't be chosen until there is enough history.

## Progress

What each member gained in the period chosen, for six stats side by side, so you can see who fights, who mines and who helps. Select a heading to sort by it, and again to turn the order round. Each bar is compared with the most any member gained in that column, so bars can't be compared across columns. "0" means no gain was seen, and "–" means we have no reading. The grade buttons show one grade at a time, by ops level now, and the bars then compare with the most any member of that grade gained: a G4 player rarely out-mines a G7 one, so comparing them says little. On phones, three menus (time, grade and sort) take the place of the buttons and headings. All six columns cover the same time, which never starts before tracking did.

**Behind a name** is every stat over the same period. Running totals, such as hostiles destroyed, have a bar for each Pacific day (each week when the period is over about three months). Paler bars are days we have only part of. A day's bar can include play from late the day before, because stfc.pro refreshes most stats only about three times a day. A dip or spike that reverses is left out of the bars, so the days always add up to the gain shown. Stats that can fall, such as power, are curves, and so is everything when the period is 3 days or less. Pointing at, tapping or arrowing along a chart shows the real numbers. Charts always show the whole period chosen, with the part we have no data for shaded.

Max power is the only stat stfc.pro shows any history for, so its curve behind a name can reach back before tracking began: 90, 30 and 7 days before we first looked a member up.

## Former members

Everyone who leaves our alliance is looked up on their own stfc.pro page every few hours, to show their current alliance and progress. Someone who rejoins stays on the list, marked as back, and is followed again if they leave a second time.

"Not on stfc.pro" means the site has no page for them, which can mean the account was deleted. Their last known details are kept, and they are tried again daily for a month, then weekly.

## Which alliances are covered

- **An alliance is followed once it has 20 members** (`FOLLOW_FROM` in `scripts/track.py`), up to 30 alliances, and from then on even if it shrinks. New ones are picked up by themselves. One that disbands keeps its history but isn't read again unless it returns.
- **Smaller ones are read about once a day,** a share of them each run. They are behind the "Small alliances" button (on phones, the last choice in the menu beside the alliance's name) and have no Activity section, because one reading a day can't say which days someone played. If one grows enough to be followed, its daily points are set aside in `daily.json` and its history starts afresh.
- **Players with no alliance aren't covered.** stfc.pro lists them only through its `/api/`, which robots.txt disallows.

## Population and grades

Summary and Population share one time period, 7 days to begin with, so their changes always agree. Changing it in either changes both, and Population on the Servers tab too. Summary gives the starting date only for all time, or when the period reaches back past our first reading.

The total is stfc.pro's own count for the server, read once a day. It doesn't say who it includes, and its player lists show fewer people, so trust the trend more than the exact number.

"Each grade" shows everyone in an alliance by grade. Select a grade to see who joined, left or moved up, with their alliance, and how many of its players are in each alliance. "Not known" is everyone else: stfc.pro's count for the server minus the players on its alliances' lists. Only some of them have no alliance. On December 29, 2026 that was 467 people, while stfc.pro's own ranking page showed 208 players without an alliance on the server, so the other 259 or so appeared in none of its lists and we don't know why. That ranking page gets its names from `/api/`, which robots.txt disallows, so the tracker doesn't read it. Their average level comes from the server's: if 1,607 players average 41.99 and the 1,140 we can see average 52.65, the other 467 must average about 16. Percentages are of all the players on the server. The grades are:

| Grade | G1 | G2 | G3 | G4 | G5 | G6 | G7 |
|---|---|---|---|---|---|---|---|
| Ops level | 1–14 | 15–25 | 26–39 | 40–50 | 51–60 | 61–70 | 71–80 |

The start of G2 is our assumption.

## Power

- **Power** is what players have at that moment. It can swing by tens of billions in hours.
- **Max power** is the most each player has ever had, so it is steadier.

"Balance of power" is each alliance's share of the power held by the alliances we follow. "Strongest players" is where the top 50, 100 or 200 are.

## Depth

How much of an alliance's total comes from its strongest members. The bars and columns show the share held by its top 5 and top 10. The 50% column says how many members it takes to reach half: "Top 21" means the 21 strongest hold half of it.

The menu changes the stat being added up: power, max power, hostiles destroyed, ships destroyed, mined or raided. All but power and max power are totals for a player's whole career, including time in earlier alliances.

## PvP

Player ships destroyed and damage done to players each day, worked out from the rises in each player's totals. Rises that are taken back are left out, as in Activity.

- stfc.pro doesn't say who was fought, or on which server.
- It updates these totals about three times a day, so a fight can count toward the next day. The 24-hour and 3-day views have one bar for each batch of updates, in your own time zone. Anything finer would be made up.
- When each update happened is worked out from all the alliances together (`update_times`), so one we read late still lands in the right bar.
- Power destroyed isn't used, because it often drops and returns by billions across whole alliances.

## Changes on the server

Every change of ops level, rank and name in every alliance we read, and every move between them, newest first, for up to 90 days. It opens with the newest 10, and a button adds 20 older ones at a time. Each player's alliance is beside their name: the one they were in when it changed. "Moves" are players joining or leaving an alliance. In the game nobody can go straight from one alliance to another, so someone who changes alliance has a row for leaving and a row for joining, each on the day we noticed. If both happened between two checks, we can't tell when each did, so they share one row with both alliances. "Who moved where" below has the detail.

Players without an alliance aren't covered. Small alliances are read about once a day, so a change there can show up a day late. Times are when the tracker noticed.

## Moves

"Who moved where" shows who went where, each alliance's gains and losses, and every move.

- **Select a band** to light it up and see who moved, with their ops, power and date. "Every move" further down then lists only those players, until you select the band again or close the box.
- **Every move** has a timeline for each player: which alliances they were in, when they had none, and what isn't known. Over a long period, where a short stay would be too thin to see, the steps show their dates instead.
- **"Elsewhere"** means we hadn't seen them in an alliance on this server.
- Someone who leaves is looked up on their own page for up to three days. If they still have no alliance, or can't be found, that is what is recorded.
- A list that suddenly shrinks by 30% or disappears is believed only after 12 hours, so a real merger is recorded and a site fault isn't. People who turn up in another alliance are logged straight away.
- Quick hops between two checks can't be seen.
- Joining dates go back years, but departures are only known since recording began. The monthly chart shades the months before that.

## Comparing servers

The Servers tab compares every US server on [stfc.pro/servers](https://stfc.pro/servers), refreshed at most once a day. Our history of it starts on December 23, 2026.

"By grade" shows one grade at a time across all servers. It counts only alliances with 20 or more members, and each server is read about once a week, 10 servers a day at most, so some may be missing or several days old. Alliances that look abandoned are left out.

## Finding your way around

- On the Server 63 tab, orange marks one alliance in every chart: the one you last chose on Alliances, or in the "Highlighted" menu under the title. It is ours until you choose another. A link you share from there keeps it. A small alliance appears only in the grade lists and Strongest players, so only those can mark it.
- The bar of icons stays at the top, jumps to each section and highlights the one being read. Its arrow goes back to the top.
- After a link takes you to another alliance or section, a "Back to …" button at the bottom returns you to the spot you left. Your browser's Back does the same. Choosing a tab or an alliance yourself hides the button.
- A player's planet opens their page on stfc.pro. Their name does too, unless it opens their details here, which have a link to stfc.pro inside. Accounts that no longer exist have no link.
- Point at a chart to see its numbers. On a touch screen, tap it, and tap the same place again to close the box.
- Long lists open with their first rows. Each press of "Show 20 more" adds to them, and "Show all" opens the whole list at once. Lists of more than 200 have "Show 100 more" instead. Our own alliance or server is always included where the list is of alliances or servers.
- Each section has an arrow that hides it. The choice is kept in that browser only, and a link or a tap on the bar opens the section anyway.
- Every section has a Share button that copies a link with the settings chosen there, such as `#activity?quiet=7&days=14`. Links carry settings, not data: "last 7 days" always means the latest 7 days, so use Pick dates to share a fixed period.
