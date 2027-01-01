<a href="https://billylokhl.github.io/stfc-pro-dashboard/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png"><img alt="STFC dashboard: how alliances and servers change over time. Small planets are stacked in columns by level, one for each member of an alliance." src="docs/images/banner-light.png" width="100%"></picture></a>

<p align="center">
  <a href="https://billylokhl.github.io/stfc-pro-dashboard/"><b>Open the dashboard</b></a> &nbsp;|&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;|&nbsp;
  <a href="docs/running.md">Run your own</a> &nbsp;|&nbsp;
  <a href="#read-more">Read more</a>
</p>

<p align="center">
  <a href="https://github.com/billylokhl/stfc-pro-dashboard/actions/workflows/track.yml"><img alt="Status of the latest update" src="https://github.com/billylokhl/stfc-pro-dashboard/actions/workflows/track.yml/badge.svg"></a>
  <img alt="Python: standard library only" src="https://img.shields.io/badge/Python-standard_library_only-2270cd">
  <img alt="Page: one HTML file" src="https://img.shields.io/badge/page-one_HTML_file-a04bd0">
  <img alt="Hosting: GitHub only" src="https://img.shields.io/badge/hosting-GitHub_only-b45309">
</p>

*Star Trek Fleet Command* is a mobile game where players join alliances and share a server with thousands of others. [stfc.pro](https://stfc.pro) shows how everyone is doing right now. This project reads it every few hours and keeps the history, so you can see what changed: who joined, who left, who is growing and how one server compares with the rest.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png"><img alt="The dashboard on a computer, comparing US servers by number of players, and on a phone, showing one alliance." src="docs/images/dashboard-light.png" width="100%"></picture>

## What you can see

| Tab | What it answers |
|---|---|
| 🪐&nbsp;**[Alliances](https://billylokhl.github.io/stfc-pro-dashboard/#alliance)** | Who is in each alliance, how active are they, and how are their stats, ranks and names changing? |
| ⚖️&nbsp;**[Server&nbsp;63](https://billylokhl.github.io/stfc-pro-dashboard/#moves)** | Who holds the power, who is fighting, and who moved where? |
| 🌌&nbsp;**[Servers](https://billylokhl.github.io/stfc-pro-dashboard/#servers)** | How does every US server compare in players, level, power and wins? |

<table>
<tr>
<td width="50%" valign="top"><b>Who moved where</b><br>Players moving between alliances on the server.<br><br><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/moves-dark.png"><img alt="Bands flow from the alliances players left, on the left, to the ones they joined, on the right." src="docs/images/moves-light.png" width="100%"></picture></td>
<td width="50%" valign="top"><b>Any stat against another</b><br>Here, average level against players.<br><br><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/compare-dark.png"><img alt="A dot for each server, with average level going up and number of players going across." src="docs/images/compare-light.png" width="100%"></picture></td>
</tr>
<tr>
<td valign="top"><b>Growing and shrinking servers</b><br>Change in players on each US server.<br><br><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/change-dark.png"><img alt="A column for each server, from the one that grew most to the one that shrank most." src="docs/images/change-light.png" width="100%"></picture></td>
<td valign="top"><b>Players by grade</b><br>Tap a grade to see its alliances.<br><br><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/grades-dark.png"><img alt="One colored bar for each grade, G7 to G1, with the number of players in it." src="docs/images/grades-light.png" width="100%"></picture></td>
</tr>
</table>

Orange marks our own server among the others and, on the Server 63 tab, whichever alliance you last chose (ours until you choose another). It all works on a phone, in dark or light mode, and every section has a Share button that links to exactly what you are looking at.

## How it works

There is no server to run, no database and nothing to build. GitHub does all of it, and the history is saved as files in this repository.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png"><img alt="stfc.pro's public pages are read every few hours by track.py on GitHub Actions, which saves changes as JSON files in data. Those feed the dashboard, index.html on GitHub Pages. Discord alerts are optional, and GitHub sends an email if a check finds something broken." src="docs/images/how-it-works-light.png" width="100%"></picture>

| Part | What it does |
|---|---|
| [`scripts/track.py`](scripts/track.py) | Reads the pages, works out what changed and saves it |
| [`site/index.html`](site/index.html) | The whole dashboard: every chart is drawn by plain JavaScript, with no libraries |
| [`data/`](data) | Everything recorded so far |
| [`.github/workflows/`](.github/workflows) | Runs the updates and the checks |
| [`tests/`](tests) | Tests the tracker, and opens the page at 10 screen sizes |

## Ideas behind it

- 🔍 **Don't trust one reading.** Someone who drops off a list has only left once a later update agrees. If 30% of an alliance vanishes at once, nothing is saved until that is confirmed.
- 📊 **Show what isn't known.** Days without data are shaded as "No data yet", never drawn as zero. A day only counts as quiet if all of it was watched.
- 🤝 **Be a polite guest.** There is a pause between pages, most are read once a day or less, and reading stops at the first refusal. Nothing that `robots.txt` disallows is read.
- 🔔 **Don't fail quietly.** After each update, the published page is opened and checked. Data that hasn't been read for too long fails the run, and GitHub sends an email. The [operations page](https://billylokhl.github.io/stfc-pro-dashboard/operations.html) shows how it is running, including how much it asks of stfc.pro.
- 🔒 **Count visits, not people.** There are no cookies, and which player or alliance someone looks at is never sent.

## Try it on your computer

You need Python 3 and nothing else.

```bash
git clone https://github.com/billylokhl/stfc-pro-dashboard.git
cd stfc-pro-dashboard
python3 -m unittest discover tests      # test the tracker
python3 scripts/track.py overview       # rebuild two files that aren't saved here
mkdir -p _site && cp -r site/. data _site/
python3 -m http.server -d _site         # then open http://localhost:8000
```

This uses the data already saved here and doesn't contact stfc.pro, so the page can't say when it was last checked.

## Read more

| Guide | For when you want to know |
|---|---|
| 📖 [What the numbers mean](docs/what-it-shows.md) | How activity, moves, PvP and the rest are worked out, and what they can't tell you |
| 🗂️ [The data files](docs/data-files.md) | What is in each file, so you can use the data yourself |
| ⚙️ [Running your own](docs/running.md) | Setting up a copy, Discord alerts, following another alliance, and the checks |
| 🤖 [Rules for changes](AGENTS.md) | What every change has to respect, for people and coding agents |
| 🧭 [Progress](PROGRESS.md) | What is done, what comes next, and the reasons behind the decisions |

## About this project

Designed and directed by Billy Lo, with code written by Claude. You're welcome to look around and try it on your own computer. If you'd like to build on it, please open an issue and tell me what you have in mind. I'd like projects based on this to be noncommercial and stay open.

<sub>A fan project, not affiliated with the makers of the game or with stfc.pro. Pictures taken on December 29, 2026; the dashboard has moved on since.</sub>
