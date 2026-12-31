# Running your own

[Back to the README](../README.md)

## Set up

1. Create a GitHub repository and push these files to `main`. On a free plan it must be public for Pages to work.
2. To follow a different alliance, make [those changes](#follow-another-alliance) now.
3. Go to **Settings > Pages** and set **Source** to **GitHub Actions**.
4. Go to **Actions > Track roster > Run workflow**. The first run saves the starting roster, so it reports no changes.

If you pushed before step 3, that first run fails at the publishing step. Run it again.

## Follow another alliance

1. In `scripts/track.py`, change `ALLIANCE_ID` to the number in your alliance's stfc.pro address.
2. If it isn't on server 63, also empty the `OTHERS` list there. It names alliances on that server; yours are found by themselves.
3. Delete everything in `data/`. It is the history of the old alliance and its server.
4. In `.github/workflows/track.yml`, change the page address in the `look` job to your own.

The Servers tab covers US servers only, so an alliance in another region wouldn't be highlighted there.

## Discord alerts

1. In Discord, open **Channel settings > Integrations > Webhooks**, create a webhook and copy its URL.
2. In GitHub, go to **Settings > Secrets and variables > Actions** and add a secret named `DISCORD_WEBHOOK_URL`.
3. Run the workflow with **Send a test message to Discord** ticked.

Keep the URL secret: anyone who has it can post to the channel. Nothing is posted when nothing changed.

## How often it checks

Edit `cron` in `.github/workflows/track.yml`. GitHub skips many scheduled runs, so it asks for three an hour; expect one every few hours. For reliable timing, start the workflow from another scheduler.

Pushing a change also starts a run, but no alliance's page is read again within about two hours (`ALLIANCE_EVERY`), ours included.

Other limits are at the top of `scripts/track.py`:

| Setting | What it limits |
|---|---|
| `FOLLOW_FROM`, `FOLLOW_MOST` | How many members an alliance needs to be followed, and how many are followed at most |
| `SMALL_LIMIT`, `SMALL_EVERY` | Smaller alliances read in one run, and how often each is |
| `US_LIMIT`, `US_EVERY` | Other servers' lists read in one run, and how often each is |
| `US_OPS_LIMIT`, `US_OPS_DAY` | Other servers' rosters read in one run, and servers a day |

## Checks

**Before a change is merged,** `checks.yml` runs the tracker tests, checks the names, links and limits in these guides, compares the page's own arithmetic with answers worked out by hand, and opens the page at 10 screen sizes. Nothing is published until it is merged.

**After every update,** a job named `look` opens the published page at a phone and a desktop size. It looks for script errors, files that don't load, empty tables and layout problems. It also runs `track.py health`, which fails when rosters or server lists are overdue (`OVERDUE`), because one failed step doesn't stop the others. If anything is wrong the run fails and GitHub emails about it, with the details at the top of the run's page.

**Limits.** Each job counts what it reads and how long it takes, and the main one also measures the saved data and what each tab downloads. `track.py health` fails the run when something passes a limit (`LIMITS` in `scripts/track.py`):

| What | Emails when |
|---|---|
| Pages read from stfc.pro | More than 900 in 24 hours |
| stfc.pro refuses | Even once |
| Failed tries | 5 or more since the run before |
| Time taken | Over 10 minutes for the main job, 16 for other servers |
| Saved data | Over 500 MB, or 20 MB more than the day before |
| What a tab downloads | Over 1 MB, compressed |

The [operations page](https://billylokhl.github.io/stfc-pro-dashboard/operations.html) shows all of these over time. If our own roster can't be read, the run stops there and GitHub emails about it, but that run isn't in the log. If GitHub stops starting runs altogether, no email is sent; the page then says how long it has been.

**On the page,** the Server 63 tab shows a notice when the other alliances haven't been read for a day.

To run them yourself:

```bash
python -m unittest discover tests     # the tracker
python tests/check_numbers.py         # the page's arithmetic; needs the same as the last one
python scripts/track.py overview      # rebuild the files that aren't saved in the project
python tests/check_layout.py          # the page; needs: pip install playwright && playwright install chromium
```

## The README's pictures

`python docs/pictures.py` takes them again from the saved data, in dark and light mode. Look at them before committing, and update the date at the bottom of the README.

## Visitor counts

The public page counts visits with [GoatCounter](https://www.goatcounter.com/) at `stfc-s63.goatcounter.com`, which needs Billy's sign-in. Copies and local tests aren't counted.

- Each tab counts once per visit, as `/alliance`, `/our-server` or `/servers`. Which alliance or player someone looks at isn't sent.
- Script errors on a reader's device are counted there too, as events starting with `error:`, with the message and line number only. `ResizeObserver loop` isn't an error a reader can notice, so it's neither sent nor counted.
- No cookies are set.
- The [operations page](https://billylokhl.github.io/stfc-pro-dashboard/operations.html) shows the visits by day. That needs "Allow adding visitor counts on your website" switched on in GoatCounter's settings, which lets anyone look up how often a path was visited, and nothing else.
- Visits by the hour, size of screen and the number of page errors need a key. In GoatCounter, click your name and then **API**, and create one that can only **Read statistics**. Save it as a GitHub secret named `GOATCOUNTER_TOKEN`. Without it, the page shows visits by UTC day only.

To leave your own browser out, open the page once with `#toggle-goatcounter` at the end of the address, in a new tab. Do it again to undo.
