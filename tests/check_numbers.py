"""Check the page's own arithmetic against answers worked out by hand.

Needs a browser, like check_layout.py:
  pip install playwright && playwright install chromium

The tracker's tests cover what is saved. This covers what the page works out from it: Depth, who moved
where, shares of power, and who was active. It opens the real page with a small made-up server, at a
fixed time, and reads what a visitor would read. Every expected answer has its sum beside it.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://dashboard.test/"
NOW = datetime(2027, 1, 12, 20, tzinfo=timezone.utc)  # noon in Pacific time


def at(day, hour=20):
    """That day of January 2027. 20:00 UTC is noon Pacific."""
    return datetime(2027, 1, day, hour, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- A server with three followed alliances ----
FOLLOWED = {"1": ("US", "Us", 560), "2": ("BIG", "Big", 100), "3": ("TWO", "Two", 50001)}
ALLIANCES = {i: {"tag": tag, "name": name, "server": 63, "members": 12, "power": power, "checked_at": at(12), "data_as_of": at(12),
                 "tracking_since": at(1) if i == "1" else at(5, 0), **({"ours": True} if i == "1" else {})} for i, (tag, name, power) in FOLLOWED.items()}
POWERS = {1: [100, 90, 80, 70, 60, 50, 40, 30, 20, 10, 5, 5], 2: [50, 30, 10, 10], 3: [10000] * 5 + [1]}
# id, name, level, power, max power, alliance, then hostiles and ships destroyed, mined, raided. Only Big has destroyed any ships.
OVERVIEW = [[f"{a}{n}", f"P{a}-{n}", 50, p, p * 2, a, None, p if a == 2 else 0, 1, 1] for a, list_ in POWERS.items() for n, p in enumerate(list_)]
BALANCE = {"2027-01-11": {"1": [12, 560, 1], "2": [4, 100, 1], "3": [6, 340, 1]}, "2027-01-12": {"1": [12, 250, 1], "2": [4, 250, 1], "3": [6, 500, 1]}}


def move(player, day, a, b, **more):
    return {"time": at(day), "player": player, "name": player, "level": 50, "power": 5, "from": a, "to": b, **more}


MOVES = {"since": at(5, 0), "places": {}, "started": at(5, 0), "alliances": {"7": {"tag": "TINY", "name": "Tiny", "server": 63}, "8": {"tag": "FAR", "name": "Far", "server": 5}}, "moves": [
    move("Straight", 8, 1, 2),
    move("Gap", 7, 2, 3, none_at=at(7), arrived=at(9)),
    move("Waiting", 11, 1, None, status="waiting", end="none", none_at=at(11)),
    move("Twice", 7, 2, 0), move("Twice", 10, 0, 3),
    move("Gone", 9, 3, None, end="unlisted"),
    move("Newcomer", 9, None, 1),
    move("Boomerang", 10, 1, 1),
    move("Abroad", 10, 2, 8), move("Little", 10, 7, 2),
    move("Older", 2, 2, 1),  # over a week ago
]}

# ---- Our members, read every six hours from January 1 at noon Pacific to now ----
TIMES = [datetime(2027, 1, 1, 20, tzinfo=timezone.utc) + timedelta(hours=6 * n) for n in range(45)]
TIMES = [t for t in TIMES if not datetime(2027, 1, 6, 20, tzinfo=timezone.utc) <= t < datetime(2027, 1, 7, 8, tzinfo=timezone.utc)]  # no check on January 6 after 6 AM Pacific, so nobody can be called quiet that day
check = lambda day, hour=20: TIMES.index(datetime(2027, 1, day, hour, tzinfo=timezone.utc))
HISTORY = {
    "Daily": {"missions": [[check(d, 14 if d == 6 else 20), d] for d in range(1, 13)]},  # up every day, at noon if there was a check
    "Quiet": {"missions": [[0, 5]]},
    "Early": {"missions": [[0, 5], [check(4), 6]]},  # last seen 8 days ago
    "Some": {"missions": [[0, 5], [check(7), 6], [check(9), 7]]},
    "Evening": {"missions": [[0, 5], [check(9), 6], [check(10, 2), 7]]},  # noon, then 6 PM Pacific: one day, though two in UTC
    "Takenback": {"missions": [[0, 10], [check(8), 50], [check(8) + 1, 10]]},  # a rise that stfc.pro took back
    "Dipped": {"missions": [[0, 100], [check(8), 40], [check(8) + 1, 100]]},  # a dip that came back up
    "Powerful": {"missions": [[0, 5]], "power": [[0, 1], [check(10), 9]], "power_destroyed": [[0, 1], [check(10), 9]]},  # can change while someone is away
    "Streaky": {"missions": [[0, 5], [check(12), 6]]},  # seen only today, but stfc.pro counts five days in a row
    "Recent": {"missions": [[check(11), 5]]},
}
STATE = {"alliance": {"id": 1, "name": "Us", "tag": "US", "server": 63, "url": "https://stfc.pro/alliances/1"}, "data_as_of": at(12), "tracking_since": at(1),
         "members": {n: {"name": n, "level": 65 if n == "Dipped" else 50, "rank": "Agent", "power": 5, "joined": "2027-01-11" if n == "Recent" else "2025-01-01", "stale": False, "title": "", "stats": {"streak": 5 if n == "Streaky" else 0}} for n in HISTORY}}
# 20 of the 60 players on the server are in an alliance. Yesterday one of the G5 players was still at ops 50.
OPS = {"2027-01-11": {"levels": {"70": 4, "50": 9, "55": 7}}, "2027-01-12": {"levels": {"70": 4, "50": 8, "55": 8}, "moved": {"50>55": 1}, "joined": {}, "left": {"70": 1}, "who": [["21", "Climber", 50, 55, 2], ["19", "Goner", 70, None, 7], ["23", "Inside", 51, 52, 2]]}}
SERVERS = {"region": "US", "data_as_of": at(12), "fetched_at": at(12), "servers": {"63": {"name": "Test", "players": 60, "avg_level": 28.0, "max_level": 70, "total_power": 1000, "wins": 1, "losses": 1, "opened": "2021-01-01"}}}
SERVER_HISTORY = [{"date": d, "servers": {"63": [n, 28.0, 1000, 1, 1]}} for d, n in (("2026-12-20", 40), ("2027-01-05", 55), ("2027-01-11", 60), ("2027-01-12", 60))]
CHANGES = [[at(4), "level", "9", "Old", 41, 40, None, 1], [at(11), "level", "8", "Up", 51, 50, None, 2], [at(12), "name", "7", "New", 50, "Before", None, 1]]
FILES = {"ops": OPS, "servers": SERVERS, "server_history": SERVER_HISTORY, "alliances": ALLIANCES, "status": {"checked_at": at(12)}, "state": STATE, "alliances/2/state": {**STATE, "alliance": {"id": 2, "name": "Big", "tag": "BIG", "server": 63, "url": "https://stfc.pro/alliances/2"}}, "events": [], "overview": OVERVIEW, "changes": CHANGES, "balance": BALANCE, "moves": MOVES, "joined": {},
         "history": {"times": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in TIMES], "members": HISTORY}, "former": {"players": {}}, "past_power": {}, "smaller": {"alliances": {}, "gone": {}}}

wrong, right = [], 0


def same(what, got, expected):
    global right
    if got == expected:
        right += 1
    else:
        wrong.append(f"{what}\n    the page says: {got!r}\n    it should say: {expected!r}")


def serve(route):
    name = route.request.url.split("?")[0].removeprefix(BASE) or "index.html"
    if name == "index.html":
        return route.fulfill(content_type="text/html", body=(ROOT / "site" / "index.html").read_text())
    data = FILES.get(name.removeprefix("data/").removesuffix(".json"))
    route.fulfill(status=200, content_type="application/json", body=json.dumps(data)) if data is not None else route.fulfill(status=404, body="")


def visit(browser, view, zone="UTC"):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, timezone_id=zone, locale="en-US")
    context.set_default_timeout(10000)
    page = context.new_page()
    page.on("pageerror", lambda e: wrong.append(f"script error on {view}: {e}"))
    page.clock.set_fixed_time(NOW)
    page.route("**/*", lambda route: route.abort())
    page.route(BASE + "**", serve)
    page.goto(f"{BASE}#{view}")
    page.wait_for_selector("#main:not([hidden])")
    return page


def depth(page):
    """{alliance: [top 5, top 10, members for half]}"""
    rows = page.evaluate("""() => [...document.querySelectorAll("#drows .gain")].map(r => [r.querySelector("a").textContent, ...[...r.querySelectorAll(":scope > .num")].map(n => n.textContent)])""")
    return {name.split("]")[0].strip("["): rest for name, *rest in rows}


def check_depth(browser):
    page = visit(browser, "depth")
    page.wait_for_selector("#drows .gain")
    same("Depth by power", depth(page), {
        "US": ["71%", "98%", "Top 4"],  # 400 of 560; 550 of 560; 100+90+80 = 270 falls short of 280, and 70 more passes it
        "BIG": ["100%", "100%", "Top 1"],  # only 4 members; the first has exactly half
        "TWO": [">99%", "100%", "Top 3"]})  # 50,000 of 50,001 isn't everyone; 3 x 10,000 passes 25,000.5
    bar = page.locator("#drows .gain", has_text="[US]").locator(".stack").get_attribute("aria-label")
    same("Depth bar", bar, "Top 5: 400, 71%. Next 5: 150, 27%. Everyone else: 10, 2%.")
    page.select_option("#dstat", "ships_destroyed")
    same("Depth when nobody has any", depth(page), {"US": ["–", "–", "–"], "BIG": ["100%", "100%", "Top 1"], "TWO": ["–", "–", "–"]})
    page.context.close()


def check_grades(browser):
    page = visit(browser, "population")
    page.wait_for_selector("#glist .gain")
    rows = page.evaluate("""() => [...document.querySelectorAll("#glist > .gain")].map(r => [r.querySelector(".who b").textContent, r.querySelector(".num b").textContent, r.querySelector(".num .small").textContent, r.querySelector(".why")?.textContent || "", r.querySelector(".gradebar").style.width])""")
    same("Each grade", rows, [  # shares are of all 60; bars are against the longest, 40
        ["G7", "0", "0%", "", "0%"], ["G6", "4", "7%", "1 left", "10%"],
        ["G5", "8", "13%, +1", "1 moved up from G4", "20%"], ["G4", "8", "13%, −1", "1 moved up to G5", "20%"],
        ["G3", "0", "0%", "", "0%"], ["G2", "0", "0%", "", "0%"], ["G1", "0", "0%", "", "0%"],
        ["Not known", "40", "67%", "", "100%"]])  # 60 less 20
    for grade, want in ((6, [["Goner [TINY]", "Left at ops 70"]]), (5, [["Climber [BIG]", "Ops 50→55"]]), (4, [["Climber [BIG]", "Ops 50→55"]])):
        page.evaluate("g => { gradeOpen = g; drawPopulation(); }", str(grade))  # a rise within a grade isn't listed
        same(f"Who changed grade {grade}", page.evaluate("[...document.querySelectorAll('#gwho li .brief > div')].map(d => [...d.children].map(n => n.textContent.trim()))"), want)
    # 60 x 28 = 1,680 levels in all. The 20 we see have 280 + 400 + 440 = 1,120. That leaves 560 for 40 people: 14 each.
    same("Level of those not known", "about ops 14," in page.locator("#gwhy").text_content(), True)
    page.context.close()


def check_balance(browser):
    page = visit(browser, "power-balance")
    page.wait_for_selector("#power-balance svg.marks")
    text = page.locator("#power-balance svg.marks").text_content()
    for tag, share in (("US", "25.0%"), ("BIG", "25.0%"), ("TWO", "50.0%")):  # of 1,000 on the last day
        same(f"Balance of power for {tag}", f"{tag} {share}" in text, True)
    marks = page.evaluate("""() => [...document.querySelectorAll("#power-balance svg.marks [aria-label]")].map(n => n.getAttribute("aria-label"))""")
    same("Balance of power, change", [m for m in marks if m.startswith("[US] Us, Jan 12")], ["[US] Us, Jan 12: 25.0%, 250 power, 12 members. Down 31.0 points since Jan 11."])  # from 560 of 1,000
    page.context.close()


def moved(page):
    """{player: [the moves in words, the note under them]}"""
    page.wait_for_selector("#mlist li:not(.axis)")
    return page.evaluate("""() => Object.fromEntries([...document.querySelectorAll("#mlist li:not(.axis)")].map(li => {
      const path = li.querySelector(".path"); return [li.querySelector(".who :is(b, .out)").textContent, [path.children[0].textContent, path.querySelector(".small")?.textContent || ""]]; }))""")


def check_moves(browser):
    page = visit(browser, "move-list")
    got = moved(page)
    same("Moves in words", got, {
        "Straight": ["[US] Us → [BIG] Big", ""],
        "Gap": ["[BIG] Big → No alliance → [TWO] Two", "2 days without an alliance"],  # the 7th to the 9th
        "Waiting": ["[US] Us → No alliance", "No alliance for 1 day so far"],
        "Twice": ["[BIG] Big → No alliance → [TWO] Two", "3 days without an alliance"],  # the 7th to the 10th, as two moves
        "Gone": ["[TWO] Two → Not on stfc.pro", "Account may be deleted"],
        "Newcomer": ["Elsewhere → [US] Us", ""],
        "Boomerang": ["Left [US] Us and came back", ""],
        "Abroad": ["[BIG] Big → [FAR] Far (server 5)", ""],
        "Little": ["[TINY] Tiny → [BIG] Big", ""],
        "Older": ["[BIG] Big → [US] Us", ""]})
    # The strip runs from January 1 at noon to now: 11 days. The gap starts 6 days in and lasts 2.
    strip = page.locator("#mlist li", has_text="Gap").locator(".trip")
    same("Timeline of a gap", strip.get_attribute("aria-label"), "Before we began recording, until Jan 5; [BIG] Big, from Jan 5; No alliance, from Jan 7; [TWO] Two, from Jan 9")
    where = strip.evaluate("""s => { const w = s.clientWidth, i = s.querySelector("i.none"); return [i.offsetLeft / w * 11, (i.offsetWidth + 2) / w * 11].map(x => +x.toFixed(1)); }""")
    same("Where the gap is drawn, in days", where, [6, 2])
    # Nine players left or changed, since Boomerang came back. Twice moved twice.
    same("Moves, heading", page.locator("#mlead").text_content().split(". ")[0], "9 players left or changed alliance, 10 moves in all")
    gains = """() => Object.fromEntries([...document.querySelectorAll("#mnets tr")].map(r => [r.cells[0].textContent.split("]")[0].slice(1), [1, 2, 3].map(i => r.cells[i].textContent)]))"""
    same("Gains and losses", page.evaluate(gains), {
        "TWO": ["2", "1", "+1"],  # Gap and Twice in; Gone out
        "US": ["2", "2", "0"],  # Newcomer and Older in; Straight and Waiting out
        "BIG": ["2", "4", "−2"]})  # Straight and Little in; Gap, Twice, Abroad and Older out
    page.locator("#mspan button").first.click()
    same("Moves in 7 days", sorted(set(got) - set(moved(page))), ["Older"])
    same("Gains in 7 days", page.evaluate(gains), {"TWO": ["2", "1", "+1"], "BIG": ["2", "3", "−1"], "US": ["1", "2", "−1"]})
    page.context.close()


def check_server_time(browser):
    """A period longer than our record says so, because its columns are the same as All time's."""
    page = visit(browser, "servers")
    page.wait_for_selector("#ucolumns .col")
    said = []
    for text in ("30 days", "All time"):
        page.click(f'#uspan button:text-is("{text}")')
        said.append("isn't a full 30 days yet" in page.text_content("#ucount"))
    same("Every server says when a period isn't full", said, [True, False])
    page.context.close()


def check_redraws(browser):
    """The Servers charts are drawn again for a new width, but not a new height, which could swallow a click that was under way."""
    page = visit(browser, "servers")
    page.wait_for_selector("#ranking .col")
    page.wait_for_timeout(200)
    page.evaluate("window.drawn = $('ranking').querySelector('svg')")
    page.evaluate("$('servers').append(Object.assign(document.createElement('div'), { style: 'height: 300px' }))")
    page.wait_for_timeout(200)
    same("Chart kept when the page grows", page.evaluate("window.drawn === $('ranking').querySelector('svg')"), True)
    page.set_viewport_size({"width": 700, "height": 900})
    page.wait_for_timeout(200)
    same("Chart redrawn when the page narrows", page.evaluate("window.drawn === $('ranking').querySelector('svg')"), False)
    page.context.close()


def check_server_changes(browser):
    """Every alliance's changes together, newest first, each with the player's alliance."""
    page = visit(browser, "moves")
    page.wait_for_selector("#slog li")
    page.wait_for_selector("#mlist li")
    rows = lambda: page.eval_on_selector_all("#slog li .brief", "l => l.map(r => [...r.lastChild.children].map(x => x.textContent).join('; '))")
    page.click('#stypes button:has-text("Ops")')
    same("Ops changes", rows(), ["Up [BIG]; Ops 50\u219251", "Old [US]; Ops 40\u219241"])
    page.click('#stypes button:has-text("Names")')
    same("New names", rows(), ["New [US]; was Before"])
    same("Only the highlighted alliance is orange", page.eval_on_selector_all("#slog .tag.ours", "l => l.map(x => x.textContent)"), ["[US]"])
    page.click('#stypes button:has-text("Moves")')
    page.evaluate("sizes.slogmore = 1e9; drawServerLog()")
    # Straight changed alliance between two checks, so it has one row. Gap was seen without an alliance
    # in between, from the 7th to the 9th, so it has a row for each half. Boomerang came back, which isn't a move.
    got = page.evaluate("""() => [...document.querySelectorAll("#slog li")].map(l => `${l.className} ${l.querySelector(".brief .out, .brief b").textContent} ${l.querySelector(".tag").textContent} ${l.querySelector("time").dateTime.slice(8, 10)}`)""")
    same("A move seen in two halves", [x for x in got if " Gap " in x], ["joined Gap [TWO] 09", "left Gap [BIG] 07"])
    same("A move seen as one", [x.split()[0] for x in got if " Straight " in x], ["moved"])
    same("Joining and leaving", [x.split()[0] for x in got if " Newcomer " in x or " Waiting " in x], ["left", "joined"])
    page.context.close()


def check_more_changes(browser):
    """Both lists of changes start with the newest 10, and each press adds the 20 before them."""
    # 37 changes, one an hour: 10, then 10 + 20 = 30, then the last 7. The 13 whose number divides by 3 are names, so 24 are ops.
    for name, view, log, types in (("alliance", "alliance", "#log", "#types"), ("server", "moves", "#slog", "#stypes")):
        page = visit(browser, view)
        page.wait_for_selector("#mlist li" if view == "moves" else "#gains .gain")
        page.wait_for_selector(f"{log} :is(li, .empty)")
        page.evaluate("""() => { events = Array.from({ length: 37 }, (_, i) => ({ time: new Date(Date.now() - (37 - i) * 36e5).toISOString(), type: i % 3 ? "level" : "name", id: "1", name: "P" + i, from: 40, level: 41 }));
          serverEvents = events.map(e => [e.time, e.type, e.id, e.name, e.level, e.from, null, ours]); moveLog = null; drawLog(); drawServerLog(); }""")
        seen = lambda: [page.locator(f"{log} li").count(), page.eval_on_selector_all(f"{log} .steps > *", "l => l.map(x => x.textContent)")]
        same(f"Newest first, {name}", page.locator(f"{log} li .out").first.text_content(), "P36")
        same(f"Changes to begin with, {name}", seen(), [10, ["Show 20 more", "Show all 37", "10 of 37"]])
        page.click(f"{log} .more")
        same(f"Changes after one press, {name}", seen(), [30, ["Show 7 more", "Show fewer", "30 of 37"]])
        page.click(f"{log} .more")
        same(f"Changes after two, {name}", seen(), [37, ["Show fewer", "37 of 37"]])
        same(f"The keyboard stays on the button, {name}", page.evaluate("document.activeElement.textContent"), "Show fewer")
        page.click(f'{types} button:has-text("Ops")')
        same(f"Another type starts again, {name}", seen(), [10, ["Show 14 more", "10 of 24"]])
        page.context.close()


def check_long_lists(browser):
    """Every long list has the same buttons: 20 more, all of them, and back to the start."""
    page = visit(browser, "alliance")
    page.wait_for_selector("#gains .gain")
    page.evaluate("""() => { window.rows = 0; window.host = document.createElement("div"); document.querySelector("main").append(host);
      window.again = total => { const n = Math.min(sizeOf("trial", total), total); rows = n; host.replaceChildren(moreRows("trial", total, n, () => again(total), 10, document.createElement("div"))); }; }""")
    seen = lambda: page.evaluate("[rows, ...[...host.querySelectorAll('button')].map(b => b.textContent)]")
    press = lambda text: page.evaluate("t => [...host.querySelectorAll('button')].find(b => b.textContent === t).click()", text)
    page.evaluate("again(83)")
    same("A long list to begin with", seen(), [10, "Show 20 more", "Show all 83"])
    press("Show 20 more")
    same("After 20 more", seen(), [30, "Show 20 more", "Show all 83", "Show fewer"])
    press("Show all 83")
    same("After all of them", seen(), [83, "Show fewer"])
    press("Show fewer")
    same("Back to the start", seen(), [10, "Show 20 more", "Show all 83"])
    page.evaluate("again(25)")
    same("With 15 left, one button is enough", seen(), [10, "Show 15 more"])
    page.evaluate("again(11)")
    same("No button for a single row", seen(), [11])
    page.evaluate("again(201)")
    same("Past 200 rows, 100 more in place of all", seen(), [10, "Show 20 more", "Show 100 more"])
    press("Show 100 more")
    press("Show 20 more")
    same("After 100 and 20 more", seen(), [130, "Show 20 more", "Show 71 more", "Show fewer"])
    press("Show 71 more")
    same("Every row can still be reached", seen(), [201, "Show fewer"])
    page.evaluate("sizes.trial = Infinity; again(5000)")
    same("A link that asks for all of a list that has grown", seen(), [200, "Show 20 more", "Show 100 more", "Show fewer"])
    page.evaluate("host.remove()")
    loose = page.evaluate("[...document.querySelectorAll('button')].filter(b => /^Show (all|first|top|newest|\\d+ more)/.test(b.textContent) && !b.closest('.steps')).map(b => b.textContent)")
    same("No list with buttons of its own", loose, [])
    page.context.close()


def check_alliance_menu(browser):
    """Phones have one menu of alliances in place of the buttons, and it opens the small ones too. Wider screens keep the buttons."""
    page = visit(browser, "alliance")
    page.wait_for_selector("#teams a")
    options = lambda: page.eval_on_selector_all("#pickalliance option", "l => l.map(o => o.text)")
    page.evaluate("smaller = { 77: { tag: 'TINY', name: 'Tiny', members: { 1: ['A', 20, 5e6, 5e6], 2: ['B', 21, 6e6, 6e6] } } }; drawPicker()")
    names = page.eval_on_selector_all("#teams a", "l => l.map(a => a.getAttribute('aria-label'))")
    same("Alliances in the menu on a wide screen", options(), names)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(100)
    same("Buttons shown on a phone", page.locator("#teams").is_visible(), False)
    same("Alliances in the menu on a phone", options(), names + ["Small alliances\u2026"])
    page.select_option("#pickalliance", "small")
    same("Small alliances open from the menu", [page.locator("#smalls").is_visible(), options()[-1]], [True, "Hide small alliances"])
    same("The menu still names the alliance shown", page.evaluate("$('pickalliance').value === (chosen || ours)"), True)
    page.select_option("#pickalliance", "small")
    same("Small alliances close from the menu", page.locator("#smalls").is_visible(), False)
    page.context.close()


def check_log_words(browser):
    """What each kind of change says in an alliance's list."""
    page = visit(browser, "alliance")
    page.wait_for_selector("#log :is(li, .empty)")
    page.evaluate("""() => { const at = (type, more) => ({ time: new Date().toISOString(), type, id: "1", name: "New", level: 50, ...more });
      events = [at("level", { from: 49 }), at("name", { from: "Before" }), at("rank", { from: RANKS[3], to: RANKS[2] }), at("rank", { from: RANKS[2], to: RANKS[3] }), at("joined"), at("joined", { returning: true }), at("left")]; drawLog(); }""")
    icons = page.evaluate("""() => { const c = q => getComputedStyle(document.querySelector(`#log ${q} svg`)).stroke, i = document.body.appendChild(Object.assign(document.createElement("i"), { style: "color: var(--home)" }));
      const log = document.querySelector("#log ul").appendChild(Object.assign(document.createElement("li"), { className: "moved" })); log.append(changeIcon({ type: "moved" }));
      return [[".level", ".rank:not(.down)", ".joined", ".moved", ".name", ".left", ".rank.down"].map(c), getComputedStyle(i).color]; }""")
    gold, promoted, green, blue, gray, red, demoted = icons[0]
    same("Leaving and a demotion share a color", red, demoted)
    same("Gold, purple, green, blue, gray and red differ, and none is the highlight's orange", len({gold, promoted, green, blue, gray, red, icons[1]}), 7)
    page.evaluate("drawLog()")
    ranks = page.evaluate("RANKS")
    same("Words in an alliance's changes", page.eval_on_selector_all("#log .what", "l => l.map(x => x.textContent)"),
         ["Left at ops 50", "Rejoined at ops 50", "Joined at ops 50", f"Demoted: {ranks[2]}\u2192{ranks[3]}", f"Promoted: {ranks[3]}\u2192{ranks[2]}", "was Before", "Ops 49\u219250"])
    page.context.close()


def check_jumps(browser):
    """The bar reaches a section even where the browser drops the smooth scroll, or changing the address moves the page. Chrome on iPhones didn't get there."""
    drops = "const real = Element.prototype.scrollIntoView; Element.prototype.scrollIntoView = function (o) { if (o?.behavior !== 'smooth') real.call(this, o); };"
    moves = "const put = window.history.replaceState.bind(window.history); window.history.replaceState = (...a) => { const y = scrollY; put(...a); if (window.ready) setTimeout(() => scrollTo({ top: 0, behavior: 'instant' }), 50); };"
    for name, broken in (("as usual", ""), ("smooth scroll dropped", drops), ("moved by the new address", moves), ("both", drops + moves)):
        page = visit(browser, "alliance")
        page.set_viewport_size({"width": 390, "height": 600})
        page.wait_for_selector("#gains .gain")
        page.evaluate(broken + "window.ready = true; 0")
        page.click('#jumps a[data-to="progress"]')
        page.wait_for_timeout(2000)
        same(f"Jump, {name}", page.evaluate("[Math.abs($('progress').getBoundingClientRect().top - $('jump').offsetHeight) < 20, location.hash.split('?')[0]]"), [True, "#progress"])
        page.context.close()


def check_bands(browser):
    """Choosing a band lights it up and names the players under the chart, without moving the page. A second press puts it back."""
    page = visit(browser, "flow")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_selector("#mflow .band")
    page.wait_for_timeout(300)
    state = lambda: page.evaluate("""() => [document.querySelectorAll("#mflow .picked").length, [...document.querySelectorAll("#mband .out")].map(x => x.textContent), $("mlist").querySelectorAll("li:not(.axis)").length]""")
    page.evaluate("$('mflow').scrollIntoView({ block: 'center' })")
    before, every = page.evaluate("scrollY"), state()[2]
    press = lambda: page.evaluate("""() => { const g = [...document.querySelectorAll("#mflow .col")].find(g => g.getAttribute("aria-label").includes("Straight")); g.dispatchEvent(new MouseEvent("click", { bubbles: true })); }""")
    press()
    page.wait_for_timeout(700)
    same("The box leaves out where they went", [t in page.locator("#mband").text_content() for t in ("Ops", "[US]", "[BIG]")], [True, False, False])
    same("A band chosen", state(), [1, ["Straight"], 1])
    same("The page stays where it was", page.evaluate("scrollY"), before)
    press()
    page.wait_for_timeout(300)
    same("The band put back", [state(), page.locator("#mband").is_visible()], [[0, [], every], False])
    # With a mouse still on the band, the second click clears the highlight and the hover box as well.
    page.set_viewport_size({"width": 1240, "height": 900})
    page.wait_for_timeout(500)
    page.evaluate("$('mflow').scrollIntoView({ block: 'center' })")
    page.wait_for_timeout(300)
    x, y = page.evaluate("""() => { const b = document.querySelector("#mflow .band").getBoundingClientRect(); return [b.x + 4, b.y + 6]; }""")
    seen = lambda: page.evaluate("[document.querySelectorAll('#mflow :is(.picked, .on)').length, !$('mband').hidden, !$('tip').hidden]")
    page.mouse.move(x, y)
    page.wait_for_timeout(100)
    same("Pointing at a band", seen(), [1, False, True])
    page.mouse.click(x, y)
    page.wait_for_timeout(200)
    same("A click", seen(), [1, True, False])
    page.mouse.click(x, y)
    page.mouse.move(x + 1, y)
    page.wait_for_timeout(200)
    same("A second click", seen(), [0, False, False])
    page.context.close()


def check_clear_of_finger(browser):
    """After a tap, the box is on the screen and not under the finger or the hand below it."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, timezone_id="UTC", locale="en-US")
    page = context.new_page()
    page.clock.set_fixed_time(NOW)
    page.route("**/*", lambda route: route.abort())
    page.route(BASE + "**", serve)
    page.goto(f"{BASE}#moves")
    for name, box, target, across in (("Balance of power", "tip", "#bchart .own .pt:last-of-type .dot", .5), ("Population", "tip", "#nchart .dot", .5), ("Moves", "mband", "#mflow .band", .02)):
        page.wait_for_selector(target, state="attached")
        page.wait_for_timeout(300)
        for part, height in (("in the middle", .5), ("near the top", .2)):
            x, y = page.evaluate("""([q, across, height]) => { const n = document.querySelector(q), at = () => n.getBoundingClientRect(); scrollTo({ top: scrollY + at().y - innerHeight * height, behavior: "instant" });
              return [at().x + at().width * across, at().y + Math.min(at().height / 2, 5)]; }""", [target, across, height])
            page.wait_for_timeout(200)
            page.touchscreen.tap(x, y)
            page.wait_for_timeout(400)
            left, top, right, bottom = page.evaluate("id => { const b = $(id).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }", box)
            clear = bottom <= y - 40 or top >= y + 60 or right <= x - 40 or left >= x + 40
            same(f"{name}, tapped {part}", [bottom > top, clear, left >= 0 and right <= 390 and top >= 0 and bottom <= 844], [True, True, True])
            page.touchscreen.tap(x, y)
            page.wait_for_timeout(200)
            same(f"{name}, tapped again {part}", page.locator(f"#{box}").is_visible(), False)
    context.close()


def check_balance_label(browser):
    """The highlighted alliance's line, the short line to its name, and the name share one color that no other alliance has."""
    page = visit(browser, "power-balance")
    page.wait_for_selector("#bchart .own")
    colors = page.evaluate("""() => { const c = g => [getComputedStyle(g.querySelector("path")).stroke, getComputedStyle(g.querySelector(".lead1")).stroke, getComputedStyle(g.querySelector("text")).fill];
      return [c(document.querySelector("#bchart .own")), [...document.querySelectorAll("#bchart .lines:not(.own)")].flatMap(c)]; }""")
    same("One color for line, connector and name", len(set(colors[0])), 1)
    same("Nobody else has it", colors[0][0] in colors[1], False)
    same("The way to the name isn't drawn like data", page.evaluate("""() => { const g = document.querySelector("#bchart .own"), w = q => parseFloat(getComputedStyle(g.querySelector(q)).strokeWidth);
      return [w(".lead1") <= w("path") / 2, getComputedStyle(g.querySelector(".lead1")).strokeDasharray !== "none"]; }"""), [True, True])
    page.evaluate("$('bchart').scrollIntoView({ block: 'center', behavior: 'instant' })")
    page.wait_for_timeout(300)
    page.mouse.move(*page.evaluate("""() => { const b = document.querySelector("#bchart .lines:not(.own) .pt:last-of-type .dot").getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }"""))
    page.wait_for_timeout(100)
    lit = page.evaluate("""() => { const g = document.querySelector("#bchart .lines:has(.pt.on)"); return [getComputedStyle(g.querySelector("path")).stroke, getComputedStyle(g.querySelector(".lead1")).stroke, getComputedStyle(g.querySelector("text")).fill]; }""")
    same("Pointing at another line lights its name too", [len(set(lit)), lit[0] == colors[0][0]], [1, False])
    page.context.close()


def check_taps(browser):
    """A finger opens a chart's box and a second tap on the same place closes it. In Balance of power anywhere along a line will do, and its name."""
    tap = """([q, dx, dy]) => { const s = document.querySelector(q), r = s.getBoundingClientRect(), at = { bubbles: true, pointerType: "touch", clientX: r.x + dx, clientY: r.y + dy };
      const on = s.matches(".marks") ? s : s.closest(".marks") || s; on.dispatchEvent(new PointerEvent("pointerdown", at)); on.dispatchEvent(new PointerEvent("pointerup", at)); on.dispatchEvent(new MouseEvent("click", at)); return $("tip").hidden ? "" : $("tip").firstChild.textContent; }"""
    page = visit(browser, "moves")
    page.wait_for_selector("#bchart .own .dot")
    spots = page.evaluate("""() => { const s = document.querySelector("#bchart svg").getBoundingClientRect(), g = document.querySelector("#bchart .own"), [a, b] = [...g.querySelectorAll(".dot")].map(x => x.getBoundingClientRect()).slice(-2), t = g.querySelector("text").getBoundingClientRect();
      return [[(a.x + b.x) / 2 + a.width / 2 - s.x, (a.y + b.y) / 2 + a.height / 2 - s.y], [t.x + 12 - s.x, t.y + t.height / 2 - s.y]]; }""")
    for name, (x, y) in zip(("between two dots", "on its name"), spots):
        first, second = (page.evaluate(tap, ["#bchart svg", x, y]) for _ in range(2))
        same(f"Tap on a line {name}, then again", [first.split(",")[0], second], ["[US] Us", ""])
    page.context.close()
    for view, chart in (("alliance", "#ladder svg"), ("servers", "#opened svg")):
        page = visit(browser, view)
        page.wait_for_selector(chart + ".marks")
        x, y = page.evaluate("""q => { const s = document.querySelector(q).getBoundingClientRect(), c = document.querySelector(q + " .col .hit").getBoundingClientRect(); return [c.x + c.width / 2 - s.x, c.y + c.height / 2 - s.y]; }""", chart)
        first, second = (page.evaluate(tap, [chart, x, y]) for _ in range(2))
        same(f"Tap {chart}, then again", [first != "", second], [True, ""])
        page.context.close()


def check_long_moves(browser):
    """Where a day would be too thin to see, the steps have dates instead of a bar. The year shows only when it isn't this one."""
    page = visit(browser, "move-list")
    page.wait_for_selector("#mlist li")
    seen = lambda: page.evaluate("""() => { const t = [...document.querySelectorAll("#mlist li:not(.axis)")].find(l => l.textContent.includes("Gap")).querySelector(".path"); return [t.textContent.replace(/\\s+/g, " "), document.querySelectorAll("#mlist :is(.trip, .axis)").length]; }""")
    for day, year in (("2027-07-31T12:00:00Z", ""), ("2028-02-01T12:00:00Z", ", 2027")):
        page.clock.set_fixed_time(day)
        page.evaluate("moveSpan = '0'; sizes.mmore = 1e9; drawMoves()")
        page.wait_for_timeout(100)
        same(f"Dates in place of bars on {day[:10]}", seen(), [f"[BIG] Big until Jan 7{year} \u2192 No alliance Jan 7 \u2013 9{year} \u2192 [TWO] Two since Jan 9{year}", 0])
    page.context.close()


def check_underlines(browser):
    """Names in lists have none; words in a sentence that can be tapped keep theirs."""
    marked = """() => [...new Set([...document.querySelectorAll("a, button")].filter(e => e.getClientRects().length && getComputedStyle(e).textDecorationLine === "underline").map(e => e.textContent.trim()))].sort()"""
    footer = ["GoatCounter", "how this project is running", "stfc.pro"]
    for view, ready, more in (("moves", "#mlist li", True), ("alliance", "#gains .gain", False), ("servers", "#srows tr", False)):
        page = visit(browser, view)
        page.wait_for_selector(ready)
        got = page.evaluate(marked)
        same(f"Underlined on {view}", [w for w in got if not re.fullmatch(r"the \d+ US servers?", w)], footer)
        if more:
            same(f"The sentence's link on {view}", sum("US server" in w for w in got), 1)
        page.context.close()


def check_going_back(browser):
    """After a link takes the reader elsewhere, the button and the browser's own Back both return to the very spot they left."""
    page = visit(browser, "moves")
    page.set_viewport_size({"width": 390, "height": 700})
    page.wait_for_selector("#slog a.tag")
    page.wait_for_selector("#mlist .path a")
    page.wait_for_timeout(500)
    top = "q => Math.round([...document.querySelectorAll(q)].at(-1).getBoundingClientRect().top)"
    button = lambda: page.locator("#goback button").first.inner_text().strip() if page.locator("#goback").is_visible() else ""
    for link, name, back in (("#slog a.tag", "Back to Changes", "button"), ("#mlist .path a", "Back to Every move", "browser")):
        page.evaluate("q => [...document.querySelectorAll(q)].at(-1).scrollIntoView({ block: 'center', behavior: 'instant' })", link)
        page.wait_for_timeout(200)
        before = page.evaluate(top, link)
        page.locator(link).last.click()
        page.wait_for_selector("#goback:not([hidden])")
        page.wait_for_timeout(300)
        same(f"Offered after {link}", [button(), page.evaluate("page")], [name, "alliance"])
        page.locator("#goback button").first.click() if back == "button" else page.go_back()
        page.wait_for_selector("#moves:not([hidden])")
        page.wait_for_timeout(500)
        same(f"Back by {back}", [abs(page.evaluate(top, link) - before) <= 1, button()], [True, ""])
    page.locator("#slog a.tag").last.click()
    page.wait_for_timeout(500)
    page.evaluate("document.querySelector('#switch [data-view=servers]').click()")
    page.wait_for_timeout(500)
    same("Choosing a tab offers no way back", button(), "")
    page.context.close()


def check_player_links(browser):
    """A player's name goes to their page on stfc.pro unless it opens something here, or the account is gone."""
    page = visit(browser, "moves")
    page.wait_for_selector("#mlist li")
    page.wait_for_selector("#trows tr")
    lost = page.evaluate("""() => ["#slog .brief", "#trows .who", "#mlist .who", "#vtop .gain > :first-child"].flatMap(q => [...document.querySelectorAll(q)]
      .filter(x => !/^https:\\/\\/stfc\\.pro\\/players\\/[^/]+$/.test(x.querySelector("a.out")?.href || "") && !x.querySelector("b")).map(x => q + " " + x.textContent))""")
    same("Names on the server's tab without a link", lost, [])
    same("Links and plain names", page.evaluate("""() => { former = { players: { 7: { status: "unlisted" } } }; moveLog = { moves: [{ player: 8, end: "unlisted" }, { player: 9, end: "unlisted" }, { player: 9, end: null }] };
      return ["6", "7", "8", "9"].map(id => playerLink(id, "P").getAttribute("href")); }"""), ["https://stfc.pro/players/6", None, None, "https://stfc.pro/players/9"])
    same("Planets", page.evaluate("""() => ["6", "7", "8", "9"].map(id => playerIcon(id, 24).getAttribute("href"))"""), ["https://stfc.pro/players/6", None, None, "https://stfc.pro/players/9"])
    same("A name is only ever text", page.evaluate("playerLink('1', '<i>x</i>').children.length"), 0)
    page.context.close()


def check_server_period(browser):
    """Summary and Population share one period, whichever of them it is changed in."""
    page = visit(browser, "moves")
    page.wait_for_selector("#hometiles div")
    now = lambda: page.evaluate("""() => [$("hspan").value, $("nspan").querySelector("[aria-pressed=true]").textContent, $("hometiles").children[0].lastChild.textContent, $("nlead").textContent.includes("up 5 ("), $("nlead").textContent.includes("up 20 ("), $("homefrom").textContent.trim()]""")
    same("Players in 7 days", now(), ["7", "7 days", "Up 5", True, False, ""])
    page.select_option("#hspan", "0")
    same("All time, chosen in Summary", now(), ["0", "All time", "Up 20", False, True, "(since Dec 20, 2026)"])
    page.click('#nspan button:text-is("30 days")')
    same("30 days, chosen in Population", now(), ["30", "30 days", "Up 20", False, True, "(since Dec 20, 2026)"])
    page.context.close()


def check_phone_menus(browser):
    """Each menu that stands in for buttons on a phone offers the same choices, and choosing one presses its button. Wider screens keep the buttons."""
    for view, ready in (("alliance", "#gains .gain"), ("moves", "#mlist li"), ("servers", "#ucolumns .col")):
        page = visit(browser, view)
        page.wait_for_selector(ready)
        shown = "q => [...document.querySelectorAll(q)].filter(e => e.offsetParent).length"
        same(f"Phone menus on a wide screen, {view}", page.evaluate(shown, ".phonemenu"), 0)
        page.set_viewport_size({"width": 390, "height": 844})
        if view == "alliance":
            page.click('#aview [data-view="daily"]')
        same(f"Buttons left where a phone has menus, {view}", page.evaluate(shown, ".hasmenu"), 0)
        wrong_menus = page.evaluate("""async () => {
          const bad = [], tick = () => new Promise(r => setTimeout(r, 30));
          for (const [id, before] of MENUS) {
            const group = $(id), menu = before ? $(before).previousElementSibling : group.previousElementSibling;
            if (!menu.offsetParent) continue;
            const pressed = () => [...group.querySelectorAll("button")].findIndex(b => b.getAttribute("aria-pressed") === "true"), count = group.querySelectorAll("button").length;
            if (menu.options.length !== count || menu.selectedIndex !== pressed()) bad.push(id + " starts out different");
            for (const n of [count - 1, 0]) {
              if (menu.options[n].disabled) continue;
              menu.selectedIndex = n; menu.dispatchEvent(new Event("change")); await tick();
              if (pressed() !== n || menu.selectedIndex !== n) bad.push(`${id} didn't follow choice ${n}`);
            }
          }
          return bad;
        }""")
        same(f"Phone menus, {view}", wrong_menus, [])
        page.context.close()


def check_highlight(browser):
    """One alliance is orange on our server's tab: the one last chosen, or ours."""
    marked = """() => { const names = q => [...new Set([...document.querySelectorAll(q)].map(n => (n.closest(".gain, tr, .lines") || n).textContent.match(/BIG|US|TWO/)?.[0]))];
      return { menu: document.querySelector("#litpick").selectedOptions[0].textContent, balance: names("#bchart .lines.own"), depth: names("#drows .stack.own"), strongest: names("#tcounts .stack.own"), moves: document.querySelector("#mours").textContent,
        joined: document.querySelector("#awho").selectedOptions[0].textContent } }"""
    want = lambda tag, name: {"menu": f"[{tag}] {name}", "balance": [tag], "depth": [tag], "strongest": [tag], "moves": f"To or from {name}", "joined": f"[{tag}] {name}"}
    page = visit(browser, "moves")
    page.wait_for_selector("#mlist li")
    same("Highlighted at first", page.evaluate(marked), want("US", "Us"))
    page.click('#switch [data-view="alliance"]')
    page.click('#teams a:text-is("BIG")')
    page.wait_for_function("document.title.includes('BIG')")
    page.click('#switch [data-view="moves"]')
    page.wait_for_function("document.querySelector('#mours').textContent.includes('Big')")
    same("Highlighted after looking at Big", page.evaluate(marked), want("BIG", "Big"))
    page.select_option("#litpick", label="[US] Us")
    page.wait_for_function("document.querySelector('#mours').textContent.includes('Us')")
    same("Highlighted after choosing Us in the menu", page.evaluate(marked), want("US", "Us"))
    page.locator("#glist button[data-grade]:not([disabled]), #glist [data-grade] button").first.wait_for()
    for grade in page.evaluate("[...document.querySelectorAll('#glist [data-grade]')].map(b => b.dataset.grade)"):
        page.evaluate("g => { if (gradeOpen !== g) openGrade(g); }", grade)
        got = page.evaluate("[...document.querySelectorAll('#makeup .gain')].map(r => [r.querySelector('a').textContent.includes('[US]'), !!r.querySelector('.gradebar.own')])")
        same(f"Orange in the list for grade {grade}", [own for _, own in got], [us for us, _ in got])
    page.context.close()


def check_activity(browser, zone):
    page = visit(browser, "activity", zone)
    page.wait_for_selector("#slists h3")
    got = page.evaluate("""() => { const out = {}; let title; for (const n of document.querySelector("#slists").children) {
      if (n.tagName === "H3") title = n.textContent.split(":")[0];
      for (const b of n.querySelectorAll(".crew button, button") || []) if (b.querySelector(".figure")) (out[title] ??= {})[b.querySelector("span").textContent] = b.querySelector(".figure").textContent; } return out; }""")
    # Over 7 days, the longest choice offered first. Tracked for 11 days, so someone never seen has been quiet for at least 11.
    same(f"Activity, read from {zone}", got, {
        "Quiet": {"Dipped": "11+", "Powerful": "11+", "Quiet": "11+", "Takenback": "11+", "Early": "8"},
        # The last 7 days end yesterday, or today for anyone seen today. January 6 falls in both, and it might have been a day they played.
        "Some days": {"Evening": "1+ of 7", "Some": "2+ of 7", "Streaky": "5+ of 7"},  # Streaky: January 8 to 12
        "Every day": {"Daily": "11"},  # January 2 to 12. The first reading is only a starting point.
        "Not sure yet": {"Recent": ""}})
    page.click('#pspan button:text-is("7 days")')
    page.click('#gains .gainhead button:text-is("Missions")')
    got = page.eval_on_selector_all("#gains .gain", "rows => rows.map(r => [r.querySelector('button').textContent, r.querySelector('[data-stat=missions] > :nth-child(2)').textContent])")
    same("Missions gained in 7 days", {k: v for k, v in got if v != "0"}, {"Daily": "+7", "Some": "+2", "Evening": "+2", "Streaky": "+1"})  # from January 5 at noon, when Daily had 5
    same("Longest missions bar, and one of 2 out of 7", page.evaluate("""["Daily", "Some"].map(n => [...document.querySelectorAll("#gains .gain")].find(r => r.querySelector("button").textContent === n).querySelector("[data-stat=missions] i").style.width.slice(0, 5))"""), ["100%", "28.57"])
    same("Most missions first", got[0][0], "Daily")
    page.click('#gains .gainhead button:text-matches("Missions")')
    same("Fewest missions first", page.locator("#gains .gain").last.locator("button").text_content(), "Daily")
    # What each day adds. The rise that was taken back and the dip that came back count for nothing.
    days = page.evaluate("""() => { const w = period(), of = id => Object.fromEntries([...dayGains(series(id, "missions", w))].map(([d, v]) => [isoDay(d).slice(8), v])); return Object.fromEntries(["Daily", "Some", "Evening", "Takenback", "Dipped"].map(n => [n, of(n)])); }""")
    same("Missions each day", days, {"Daily": {f"{d:02}": 1 for d in range(6, 13)}, "Some": {"07": 1, "09": 1}, "Evening": {"09": 2}, "Takenback": {}, "Dipped": {}})
    # Dipped is the only one at ops 65, so on its own among G6. Everyone else is G4.
    grades = lambda: page.eval_on_selector_all("#pgrade button", "l => l.map(b => b.textContent + (b.getAttribute('aria-pressed') === 'true' ? '*' : ''))")
    same("Grades", grades(), [f"All ({len(HISTORY)})*", "G6 (1)", f"G4 ({len(HISTORY) - 1})"])
    page.click('#pgrade button:has-text("G6")')
    same("One grade", [grades()[1], page.eval_on_selector_all("#gains .gain button", "l => l.map(b => b.textContent)")], ["G6 (1)*", ["Dipped"]])
    page.click('#pgrade button:has-text("G4")')
    same("The other grade", page.locator("#gains .gain").count(), len(HISTORY) - 1)
    page.click('#pgrade button:has-text("All")')
    # The menus phones have in place of the buttons and headings do the same.
    page.set_viewport_size({"width": 390, "height": 844})
    names = lambda: page.eval_on_selector_all("#gains .gain button", "l => l.map(b => b.textContent)")
    same("Buttons on a phone", [page.locator(q).is_visible() for q in ("#pspan", "#pgrade", "#gains .gainhead", "#ppicks")], [False, False, False, True])
    page.select_option("#psort", "missions low")
    same("Fewest missions first, by menu", names()[-1], "Daily")
    page.select_option("#psort", "missions")
    same("Most missions first, by menu", names()[0], "Daily")
    page.select_option("#pgradepick", "6")
    same("One grade, by menu", names(), ["Dipped"])
    page.select_option("#ptime", "1")
    same("The menus and the buttons agree", page.evaluate("[$('ptime').value, $('pgradepick').value, $('psort').value, $('pspan').querySelector('[aria-pressed=true]').textContent, $('pgrade').querySelector('[aria-pressed=true]').textContent]"), ["1", "6", "missions", "24 hours", "G6 (1)"])
    page.select_option("#ptime", "7")
    page.select_option("#pgradepick", "")
    page.set_viewport_size({"width": 1240, "height": 900})
    page.click('#gains button:text-is("Some")')
    same("Bars behind a name", page.locator("#gains .bars").first.evaluate("s => [s.querySelectorAll('g').length, s.querySelectorAll('rect:not(.hit)').length]"), [8, 2])
    page.context.close()


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("CHECK_BROWSER"))
        zones = ("UTC", "America/Los_Angeles", "Pacific/Auckland")  # the same days for every reader
        for part, *more in ((check_depth,), (check_grades,), (check_balance,), (check_moves,), (check_highlight,), (check_phone_menus,), (check_server_time,), (check_server_period,), (check_server_changes,), (check_more_changes,), (check_long_lists,), (check_alliance_menu,), (check_log_words,), (check_jumps,), (check_player_links,), (check_going_back,), (check_underlines,), (check_bands,), (check_clear_of_finger,), (check_balance_label,), (check_taps,), (check_long_moves,), (check_redraws,), *((check_activity, z) for z in zones)):
            try:
                part(browser, *more)
            except Error as e:  # something it reads is missing
                wrong.append(f"{part.__name__} couldn't finish: {str(e).splitlines()[0]}")
        browser.close()
    for w in wrong:
        print("FAIL", w)
        if os.environ.get("GITHUB_ACTIONS"):
            print("::error title=Wrong number on the page::" + w.splitlines()[0])
    print(f"{right} right, {len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
