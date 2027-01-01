# Instructions for coding agents

A public dashboard for the STFC alliance Obsidian Order (ØØ, server 63) and a comparison of US servers. GitHub Actions reads stfc.pro, saves JSON in `data/`, and publishes `site/` to GitHub Pages. Read `README.md` first, then `PROGRESS.md` for where the work stands, `docs/what-it-shows.md` for behaviour and `docs/data-files.md` for the data.

## Ask first

- **Anything that reaches `main` updates the public site.** Code changes get there through a pull request. Show Billy the change and get his OK before merging, or before any direct push.
- The site and repo are public. Never commit secrets or anything private. The Discord webhook lives only in the `DISCORD_WEBHOOK_URL` secret and must never be printed.

## Keep track of the work

`PROGRESS.md` lets any agent, on any platform, carry on without having seen the earlier conversations. Keeping it true is part of every task, not an extra.

- **Before starting,** read it, then look at the open pull requests and branches for work that isn't merged yet.
- **While working,** write down a decision when it is made: the date, what was chosen, what was turned down and why, with the numbers behind it. Put a plan or an idea there as soon as Billy brings it up or agrees to it.
- **Before stopping,** for any reason, make "Now" say what is finished, what isn't, which branch it is on, what was tested and the next step. Commit that on the same branch and push it, so the work isn't stuck on one machine.
- **Goes in the same pull request as the work.** Update "Last updated", move finished items to "Done lately" and drop the oldest there.
- **Say how sure it is.** Keep what was measured, what someone said and what is assumed apart, and mark ideas that have no OK. An OK noted there covers only what it names; anything new still needs one.
- **Keep it short and current.** Use full dates, never "yesterday". Correct or remove what no longer holds. A lasting rule belongs in this file, and how something works belongs in `docs/`.
- **It is public.** What can't be public goes in `PROGRESS.private.md`, which Git ignores, so it exists only on Billy's computer. Read it if it is there, and never copy from it into anything public. Passwords, keys and tokens go in neither.

## Requirements for every dashboard change

- **Works on phone, tablet and desktop.** See [Screen sizes](#screen-sizes).
- **Dark by default,** with a light option that is remembered. Check both.
- **Times are in the reader's own time zone,** with the zone shown beside the check times. Store UTC, convert only for display, and never hard-code a zone.
- **Usable by keyboard,** with visible focus that survives a redraw and labels on every control. Colour is never the only signal.
- **One page.** Alliance, our server and Servers are a switch (`#moves` is our server's view, `#servers` compares servers), not separate pages. `operations.html`, about the project itself, is the one exception: it is linked only from the README and the footer, so it stays out of readers' way. Every section has an `id` people can link to; new sections need one, and existing ones must not change because links have been shared. The same goes for the setting names and values in `SETTINGS`; a new control in a section belongs there too.
- **Only our own dated readings.** Billy doesn't want older numbers on the page that can't be checked against an independent source.
- **Familiar first.** On every tab the sections go from simple and familiar to specialist: who is here, who is strong, what they do, what changed, then anything that needs explaining. A new section takes its place in that order, not the top.
- **Orange on our server's tab is the highlighted alliance,** `lit()`: the one last chosen, or ours. Don't mark ours there because it is ours, and don't use orange there for anything else. On Servers, orange is our server.
- **The icons in both Changes lists are colored by how good the news is:** gold for a rise in ops, purple for a promotion, green for joining, gray for a new name, red for leaving or a demotion. Blue is a switch: both halves of a move that happened between two checks. It is good for one alliance and bad for another, so it stays neutral. Ops can't fall in the game, so a fall is stfc.pro's error: it shows as reported, in gray with an arrow down. Gold dark enough to see on white looks like the orange that marks the highlighted alliance, so in light mode the arrow is bright gold with a dark edge. Shapes and words must differ too, for color-blind readers.
- **A grade keeps its color** on every chart, `.g1` to `.g7`. The one exception is the highlighted alliance's bar in a grade's list, which is orange. Neighbors differ in brightness as well as hue so color-blind readers can tell them apart; none is close to the orange that marks our server. Check any change for both modes.
- **Small alliances stay out of the way.** They are behind one button, or the last choice in the menu beside the name on phones, closed until asked for, and the menus list only the one being viewed. Their page says when it was read and why there is no Activity; never show them an empty chart.
- **Keep tabs short.** Lists open with 10 rows or fewer, with search still covering everything. `moreRows` gives every one the same buttons: "Show 20 more", "Show all" for someone looking for one thing ("Show 100 more" once a list passes 200 rows, because drawing thousands is slow on a phone), and "Show fewer". Both lists of changes have no period to choose: they are newest first, so a period would only cut off the end. Every section needs a short name and an icon in `JUMPS`, which fills the bar that stays at the top.
- **PvP is never finer than one bar for each batch of stfc.pro updates,** about three a day. Hourly bars would be made up.
- **Sections start open.** Only the reader closes them, and links must always open the section they point to.
- **Order columns by what the table is for,** with background details last. Words and dates align left, numbers right, and a heading aligns with its column.
- **Plain, honest wording.** Say when data is old, partial or a guess ("may have left", "account may be deleted"). Never imply more history than there is.
- **No data is never shown as quiet.** Activity counts as soon as it is seen, but a day is quiet only once we have watched all of it. Only stats a player has to raise themselves count. It is a sign, not proof, and the page must say so. That is why the page says "quiet", not "inactive".
- **Show stfc.pro's numbers as reported,** errors included; don't smooth or correct them. Only Activity, which draws a conclusion about a person, ignores rises that are taken back.
- **Activity days are Pacific days,** the one exception to the reader's time zone, so everyone sees the same boxes. The same goes for PvP and Balance of power. Show dates there, never "today", with a `ptime` line giving the time now in Pacific. `DAY_ZONE` in the tracker must match.
- **A jump can be undone.** A link to another part of the page brings up "Back to …" at the bottom, which returns to the exact spot, as does the browser's Back. Links inside `main` get this by themselves; code that jumps calls `leave` first and then sets the hash. Tabs, menus and the bar of icons don't: there the reader chose where to go.
- **No underlines in lists, tables or charts.** A name there is a link anyway; its underline shows on hover and keyboard focus. Keep one where nothing else shows that words can be tapped: in a sentence, or on their own ("View on stfc.pro", "See their moves").
- **Only data looks like data.** The line from a chart's last point to its label is thin and dotted, even when the alliance is highlighted, so it can't be taken for a last rise or fall.
- **A player always leads to stfc.pro.** Their planet opens their page there (`playerIcon`), and so does their name (`playerLink`) unless it opens details here, which then hold "View on stfc.pro" (`viewPlayer`). The planet is a shortcut, never the only way, because some lists hide it on phones. Accounts we know are gone stay plain. Chart tooltips can't hold links, so names there are plain too. Never load those pages before someone asks.
- **Numbers are accepted and shown the way the game does it:** K, M, B, T, Q, Qi.
- **Only `state.json` is essential.** If any other data file is missing, the rest of the page still works.
- **Visits are counted, people are not.** Our code sends GoatCounter the tab name, and for a script error its message and line number (at most three a visit). Never the alliance, player, search or filters. Keep the notice in the footer. Never publish countries or languages, which could point to one person. The key lives only in the `GOATCOUNTER_TOKEN` secret and must never be printed.
- **Player, alliance and server names are untrusted.** Set them as text, never as HTML, and keep them out of shell commands.

## Screen sizes

Decide what a change looks like on each size before building it. Phones are short of room; tablets and computers aren't, so a fix for phones usually stays on phones.

| Size | Width | Layout |
|---|---|---|
| Phone | up to 34rem (544 pixels) | One column, menus in place of rows of buttons |
| Tablet | up to 56rem (896 pixels) | Buttons, with side-by-side charts stacked |
| Computer | wider | Buttons, with charts side by side |

Use these widths for a new rule. Add another only where the content itself stops fitting, as Progress does at 46rem, where its table stacks and its buttons become menus.

- **Nothing runs off the page or gets clipped** from 360 to 1920 pixels wide, including with rows opened. Wide tables scroll inside their panel with the name column fixed.
- **Everything works by touch.** Nothing depends on hover. What a mouse shows by pointing at a chart, a tap shows, and a second tap on the same place closes (`mount` and `tapAgain` do both). Lines can be tapped anywhere along them, not only on their dots. After a tap, the box opens above the fingertip and clear of it, so it can be read without moving the hand: place every one with `boxSpot`.
- **On phones, content comes before controls.** A row of buttons that would wrap becomes a menu: add its ID to `MENUS` in the page, which copies the buttons, so there is nothing else to keep in step. Don't make people scroll sideways to find a button.
- **On phones, a chart gets the full width.** Put its labels above or below it, not in columns beside it that squeeze it.
- **On phones, a list row that would wrap badly takes two planned lines:** the name, then the detail, as in both Changes lists.
- **Redraw a chart only when its width changes.** Opening a row changes the height, and redrawing then can lose the reader's click.
- **Look at 390, 820 and 1280 pixels wide,** in dark and light, before showing Billy a change. The page check finds overflow and clipping, not a squeezed chart or controls that fill the screen.

## Rules the tracker must keep

- **Match players by ID, never by name.** A rename is not a departure.
- **Someone has left only when a later stfc.pro refresh agrees.** A bad, partial or blocked page must never change saved history; fail the run instead.
- **History is permanent.** Don't rewrite or drop past events except to correct a proven mistake.
- **Former members** can join another alliance, move again, have no alliance, rejoin, or vanish from stfc.pro when an account is deleted. Handle all five and keep their last known details.
- **Other alliances never affect ours.** They are read after our roster is saved, can fail on their own, and never reach Discord.
- **Alliances come, go and change names.** Match them by ID, never by name or tag, and never hard-code how many there are.
- **Don't stop tracking an alliance that shrinks or merges.** Its history stays useful, and it may grow again.
- **Activity says whether someone played, not how well.** Mining and hostile damage count as signs of life, but their amounts aren't shown there, and ISO contributed isn't used (players' feedback, December 27, 2026).
- **Keep Activity's Simple view simple.** One number of days decides all three groups; don't add a second. The groups differ by color and by the shape of their dot, so color is never the only sign. Readers found the daily table overwhelming (December 27, 2026). New filters, stats and columns belong in Day by day.
- **Sections on Alliances run Roster, Activity, Progress, Changes, Former members,** after the ops chart (players' request, December 27, 2026).
- **Every alliance is shown the same way.** Billy decided on December 26, 2026 that Activity names members of all alliances, not just ours. Don't single one out.
- **Nothing stops quietly.** One failed step doesn't hold up the rest, so `track.py health` fails the run once rosters or server lists are overdue, and the Server 63 tab says when the other alliances' are. A new source of data needs a line in `health`.
- **Every request to stfc.pro goes through `fetch`,** which counts it for `data/runs.json`. When a tab starts or stops loading a file, change `TABS` too; the page check compares them. Limits in `LIMITS` sit well above normal, so that an email always means something.
- **Alerts go out only after the history is saved,** so nothing is announced that wasn't recorded.

## Respect stfc.pro

- Read the public pages only: one page per tracked alliance, at most every two hours (ours too, however often we push), one a day for each alliance too small to follow, one a day for each other US server's list of alliances and one a week for each of its alliances with 20 or more members, keeping only counts from those (the `others` job in `track.yml`, which must run after our own check and never at the same time), five seconds apart, plus a limited number of player lookups with a pause between them. Stop at the first refusal. Don't use `/api/`, which its robots.txt disallows.
- Don't get around a block. It blocks other sites from showing its images, so members get generated planets instead of game avatars.

## Keep it simple

- Python standard library only; one HTML file with no build step or framework.
- GitHub skips many scheduled runs. Gaps of several hours are normal, so never promise hourly checks.
- The workflow commits to `main` too: run `git pull --rebase` before pushing.
- **Keep the guides true, in the same pull request.** Before opening one, search the README, `docs/` and this file for what you changed (a name, a number, a behaviour) and correct what no longer holds. Don't reread everything each time. `tests/test_docs.py` catches missing files, renamed settings, broken links and changed limits; it can't tell whether a sentence is still true.
- **Read all the guides against the code about every three months,** or after a run of large changes, and retake the README's pictures then.
- The README stays short: it is for someone seeing the project for the first time, and details belong in `docs/`. Its pictures come from `docs/pictures.py` and name no players.

## Pull requests

Every code change gets one, so its history can be found among the automatic data updates. Those updates still go straight to `main`, so don't turn on a rule that would block them. Squash when merging, unless separate commits would be easier to review or undo.

Fill in `.github/pull_request_template.md` from the actual diff, not from memory of the work.

- **It has to stand alone.** Readers can't see the chat. Start with what this part of the dashboard is for, then what was wrong, with a number, date or example. Explain game and project terms, and don't leave the point of a link behind the link.
- **Describe the result, not the journey.** Group by what people will see rather than by file, and give the reason for each item.
- **Facts are checked again just before posting.** Recount numbers and re-read dates and names. Keep what was measured, what someone told us and what we assume apart. Give a cause only if something showed it; otherwise say it isn't known.
- **Checks lists only what was run, with the result,** and says what wasn't tested. "Please look at" names the riskiest or least tested part. "Not covered" names what is still wrong.
- **Keep it current.** After more commits, reread it against the new diff.
- **It is public.** No secrets, no alliance business, and no feedback or requests credited to a named person.

## Before calling a change done

```bash
python -m unittest discover tests     # tracker logic; also runs in GitHub Actions
python tests/check_numbers.py         # the page's own arithmetic, on a made-up server; needs a browser too
python tests/check_layout.py          # page at 10 screen sizes; needs: pip install playwright && playwright install chromium
python tests/check_layout.py URL      # the published page, as the "look" job does after every run
```

Add a test for every tracker bug you fix, and for every wrong number on the page. Work the expected answer out by hand and put the sum beside it; never copy what the page says. Then break the page on purpose to see the test fail. Look at the page as well: passing checks don't prove it reads well.
