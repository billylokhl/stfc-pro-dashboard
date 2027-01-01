# Progress

Where the work stands, what comes next and why things are the way they are, so that anyone can pick it up without the earlier conversations. How to keep this file: [Keep track of the work](AGENTS.md#keep-track-of-the-work).

Last updated: December 31, 2026 (Pacific).

## Now

- **Nothing is half done.** Everything built so far is merged, up to #71.
- The dashboard is live and every limit on the [operations page](https://billylokhl.github.io/stfc-pro-dashboard/operations.html) is within bounds.
- Work moved from a cloud session to Billy's own computer on December 31, 2026.

## To check

| When | What | Why |
|---|---|---|
| Early January 2027 | "Show 100 more" appears in Changes on the Server 63 tab once the list passes 200 rows | It is live (#71), but no real list was that long yet |
| January 13, 2027 | Numbers on the operations page against `LIMITS` | Two weeks of normal running. The limits were set from only a few days |
| Late March 2027 | All guides against the code, and new README pictures | The three-month rule in `AGENTS.md` |
| When someone can | On an iPhone: the section menu in Chrome, the "Back to" button, and text boxes opening clear of the finger | Tested only in simulated browsers |

## Ideas, not decided

None of these has an OK yet.

- **A link preview** (title and picture) for when the dashboard's address is posted in a chat.
- **Server ranking table:** its "Change since" column could follow the period chosen for the tab.
- **Progress:** "this week compared with last week", possible from about January 6, 2027, when there are two full weeks.
- **Depth:** a "last 30 days" option, possible from late January 2027.
- **Split older history by month,** around spring 2027. Each alliance's history is one download and could near the 1 MB limit after a year.
- **Retire the daily visit counter.** Since #69 the hourly counts hold the same numbers, so reading both is a fallback only.
- **A scheduler outside GitHub** to start runs on time, and something that notices if runs stop altogether.

## Decisions

Newest first. Rules that came out of a decision are in `AGENTS.md`; this is the reasoning.

| Date | Decision | Why |
|---|---|---|
| Dec 31, 2026 | Lists over 200 rows add 100 at a time; no "Show all" and no hard cap | On a slow phone 2,500 rows took 5 seconds to draw, 200 about half a second. A hard cap would hide old rows |
| Dec 31, 2026 | Visits are shown down to the hour | Chosen knowing that in a small group someone could guess who an early visitor was. Countries and languages stay out |
| Dec 31, 2026 | GoatCounter's time zone is worked out from the counts | Its API answered 404 when asked for the account, although the key was good. The cause isn't known |
| Dec 31, 2026 | A download is tried three times; "ResizeObserver loop" isn't an error | 47 of the first 52 errors were that notice, which readers can't see. The other 5 were downloads cut off in Safari |
| Dec 31, 2026 | Other US servers keep being read at today's pace | About 220 pages a day, never refused so far. Reading more isn't worth the load on stfc.pro now |
| Dec 31, 2026 | Data stays in this repository, not on a separate drive | It grows about 0.5 MB a day, so GitHub's advice of 1 GB is years away. Another host would add an account and a way to fail |
| Dec 31, 2026 | Only what stfc.pro shows without signing in is read | A signed-in reader would tie the project to one person's account |
| Dec 31, 2026 | A grade's bar turns orange for the highlighted alliance, and names in lists lose their underline | The highlight was hard to see and the lists looked busy |
| Dec 29, 2026 | No Discord commands (built in #30, removed in #32) | Tried on a test server, then dropped. Alerts are still possible and are off until `DISCORD_WEBHOOK_URL` is set |
| Dec 28, 2026 | A reading from June 2026 was taken off the page | It couldn't be checked against an independent source |
| Dec 28, 2026 | G2 is taken to start at ops 15 | An assumption, not confirmed in the game |

## Known limits

- **GitHub starts about three scheduled runs a day,** though it is asked for three an hour. Many readings so far came from our own page updates, so they will be rarer when changes slow down.
- **Visit counts include our own visits** and the automatic checks done by hand in a browser.
- **ISO contributed looks unreliable** on stfc.pro, so Activity doesn't use it.
- **GoatCounter's numbers:** in its public counter, `end` covers only the first hour of that day, and answers are kept for up to four hours. `count_visits` works around both.

## Useful when working here

What the other guides don't say, learned the hard way.

- **Python 3.12 or newer** is needed for `tests/test_docs.py`; the one that comes with macOS may be older. GitHub uses 3.13.
- **To look at the page locally,** run `python scripts/track.py overview` first, which rebuilds files that aren't saved in the project, then serve a folder holding the contents of `site/` with `data/` inside it. Put changed data back with `git checkout -- data`, which also drops any edit of yours there.
- **Don't run the tracker's reading commands locally without a reason.** They read stfc.pro and change saved history.
- **Force light mode** for a preview with `document.documentElement.style.colorScheme = "light"`. On the operations page set `dataset.theme` instead.
- **Show a picture before asking.** For a change people can see, render it at the three widths in `AGENTS.md` and say plainly that it isn't live. Label made-up numbers in the picture itself.
- **After merging,** wait for the run of `track.yml` on that commit, including its `look` job, then open the live page.
- **Secrets** (`GOATCOUNTER_TOKEN`) exist only in GitHub, so the steps that use them can't be tried locally. Their first real test is the run after merging; read that step's log.
- **Test data hides problems.** Several bugs showed only with lists far longer than today's, or a connection cut off once. Try the size the data will have in a year.

## Done lately

The newest 15 or so. Everything earlier is in the [pull requests](https://github.com/billylokhl/stfc-pro-dashboard/pulls?q=is%3Apr+is%3Amerged).

| PR | What changed |
|---|---|
| #71 | "Show 100 more" on long lists, and a faster run list on the operations page |
| #70 | Downloads are tried again when cut off; a harmless notice no longer counts as an error |
| #68, #69 | Visits by the hour to the month, usual time of day, size of screen and page errors |
| #66, #67 | New operations page with every run, freshness, limits and visits |
| #65 | The same buttons under every long list |
| #64 | Text boxes open clear of the finger |
| #63 | A thin dotted line from a chart to its label, so it isn't read as data |
| #62 | Names behind "joined", "left" and "moved up" in each grade |
| #61 | No underlines in lists and tables |
| #60 | Orange for the highlighted alliance in grade lists |
| #59 | "Back to" button after a jump |
