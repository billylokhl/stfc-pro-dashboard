"""Open the page at many screen sizes and report anything that runs off the page or is clipped.

Not part of the automatic tests, because it needs a browser:
  pip install playwright && playwright install chromium

With an address, it checks that published page instead, at one phone and one desktop size, and
also reports files that didn't load. The Track roster workflow does this after publishing:
  python tests/check_layout.py https://billylokhl.github.io/stfc-pro-dashboard/
"""
import functools
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import track  # noqa: E402

SIZES = [(360, 740), (390, 844), (430, 932), (600, 960), (820, 1180), (844, 390), (1024, 768), (1280, 720), (1440, 900), (1920, 1080)]
PROBLEMS = """() => {
  const seen = e => e.offsetParent !== null, W = document.documentElement.clientWidth, out = [];
  if (document.documentElement.scrollWidth > W) out.push("the page scrolls sideways");
  for (const e of document.querySelectorAll("button, select, input, h1, h2, p, .gain, .mini")) {
    const r = e.getBoundingClientRect();
    if (seen(e) && !e.closest(".scroll") && (r.right > W + 1 || r.left < -1)) out.push("off the page: " + (e.id || e.textContent.slice(0, 30)));
  }
  for (const e of document.querySelectorAll(".panel select, .panel input, .panel button")) {
    if (seen(e) && !e.closest(".scroll") && e.getBoundingClientRect().right > e.closest(".panel").getBoundingClientRect().right - 8) out.push("pokes out of its panel: " + (e.id || e.textContent.slice(0, 30)));
  }
  for (const l of document.querySelectorAll(".link")) {
    if (!seen(l)) continue;
    const i = l.querySelector("svg").getBoundingClientRect(), b = l.getBoundingClientRect();
    if (Math.abs(i.top + i.bottom - b.top - b.bottom) > 2) out.push("Share icon off centre in " + l.closest("section").id);
  }
  for (const c of document.querySelectorAll(".card, .moves")) {
    if (seen(c) && c.getBoundingClientRect().right > c.closest(".scroll").getBoundingClientRect().right + 1) out.push("clipped details: " + c.className);
  }
  for (const b of document.querySelectorAll(".name button, .name a, .gain button")) {
    if (seen(b) && b.offsetHeight > 90) out.push("squashed name: " + b.textContent);
  }
  for (const s of document.querySelectorAll("section[id]:not(#soon)")) {
    if (seen(s) && !document.querySelector(`#jumps a[data-to="${s.id}"]`)) out.push("not on the section bar: " + s.id);
  }
  // Columns of numbers can take all the width and leave the bars with none.
  for (const b of document.querySelectorAll(".gain .stack, .gain .gradebar")) {
    const room = (b.matches(".stack") ? b : b.parentElement).clientWidth;
    if (seen(b) && room < 40) out.push(`no room for the bars in ${b.closest("section").id}: ${room} pixels`);
  }
  // Two elements with one id: the script fills the first and the other stays empty.
  const ids = [...document.querySelectorAll("[id]")].map(e => e.id);
  for (const id of ids.filter((id, i) => ids.indexOf(id) !== i)) out.push("id used twice: " + id);
  for (const t of document.querySelectorAll("table")) {
    if (seen(t) && t.tBodies[0] && !t.tBodies[0].rows.length && ![...t.closest("section").querySelectorAll(".empty")].some(seen)) out.push("a table with no rows: " + t.closest("section").id);
  }
  return [...new Set(out)];
}"""


# The small alliance with the most members, if any has been read.
SMALLER = ROOT / "data" / "smaller.json"
LISTS = json.loads(SMALLER.read_text())["alliances"] if SMALLER.exists() else {}
SMALL = [f"alliance?a={max(LISTS, key=lambda a: len(LISTS[a]['members']))}"] if LISTS else []


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(browser, base, view, width, height):
    """Open one view at one size, open what can be opened, and list what's wrong."""
    page = browser.new_page(viewport={"width": width, "height": height})
    problems, asked = [], set()
    page.on("request", lambda r: asked.add(r.url.split("?")[0].split("/data/")[1].removesuffix(".json")) if "/data/" in r.url and r.url.startswith(base) else None)
    page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    page.on("response", lambda r: problems.append(f"didn't load ({r.status}): {r.url.split('?')[0]}") if r.status >= 400 and r.url.startswith(base) else None)
    page.route("**/*fonts.g*/**", lambda route: route.abort())  # same result with or without a network
    if view == "alliance":  # a connection that drops once mustn't leave an empty page
        page.route("**/data/state.json*", lambda route: route.abort(), times=1)
    page.route("https://gc.zgo.at/**", lambda route: route.abort())  # our own checks aren't visits
    try:
        page.goto(f"{base}?check={time.time():.0f}#{view}")
        page.wait_for_selector("#main:not([hidden])")
        page.wait_for_timeout(200)
        tab = {"alliance": "Alliances", "moves": "Server 63", "servers": "Servers"}.get(view)
        page.wait_for_load_state("networkidle")
        if tab and asked != set(track.TABS[tab]):  # operations.html adds up the sizes of these
            problems.append(f"{tab} downloads other files than TABS in track.py says: {sorted(asked ^ set(track.TABS[tab]))}")
        if view in SMALL and page.locator("#smalls button").count():  # every small alliance in the second row
            page.locator("#smalls button").first.click()
        if view == "servers":  # a row picks out its bar, and a bar its row
            page.locator("#srows tr").nth(1).locator("td").nth(1).click()
            if page.locator("#ranking .picked").count() != 1:
                problems.append("picking a row didn't highlight its bar")
            # By position, because the chart may be redrawn between finding a bar and clicking it.
            x, y = page.evaluate("""() => {
              const last = () => [...document.querySelectorAll("#ranking .col")].at(-1);
              last().scrollIntoView({ block: "center" });
              const r = last().getBoundingClientRect();
              return [r.left + r.width / 2, r.bottom - 5];
            }""")
            page.mouse.click(x, y)
            if page.locator("#srows .picked").count() != 1 or page.locator("#srows .picked .pickrow").get_attribute("data-id") != str(page.evaluate("ranked(rankBy).at(-1).id")):
                problems.append("picking a bar didn't highlight its row")
        if view == "alliance":  # open one of everything
            if page.locator("#ptime").is_visible():  # phones have menus here
                page.select_option("#ptime", "custom")
            else:
                page.click("#pspan button:last-child")
            page.click("#add")
            for part in ("#slists button", "#aview button:last-child"):  # both views of Activity
                page.locator(part).first.click()
                problems += page.evaluate(PROBLEMS)
            for part in ("#gains .gain", "#rows", "#frows"):
                if page.locator(f"{part} button").count():
                    page.locator(f"{part} button").first.click()
        problems += page.evaluate(PROBLEMS)
    except Error as e:
        problems.append("couldn't finish: " + str(e).splitlines()[0])
    page.close()
    return list(dict.fromkeys(problems))


def check_operations(browser, base, view, width, height):
    """The page about the project itself."""
    page, problems = browser.new_page(viewport={"width": width, "height": height}), []
    page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    page.route("**/*fonts.g*/**", lambda route: route.abort())
    try:
        page.goto(f"{base}{view}.html?check={time.time():.0f}")
        page.wait_for_selector("#main:not([hidden])", timeout=15000)
        if page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"):
            problems.append("the page scrolls sideways")
        if not page.locator("#pages svg").count() or not page.locator("#size svg rect").count() or not page.locator("#runs .run").count() or not page.locator("#clock circle").count() or page.locator(".meter").count() < 8:
            problems.append("something wasn't drawn")
        # The run list's buttons, as the log is now and after a year.
        said = page.evaluate("""() => { const text = () => [...$("more").children].map(x => x.textContent), one = log.runs[0], press = t => [...$("more").querySelectorAll("button")].find(b => b.textContent === t).click();
          log.runs = Array(3000).fill(one); kind = "all"; size = 20; drawRuns(); press("Show 100 more"); const long = text();
          log.runs = Array(50).fill(one); size = 20; drawRuns(); press("Show all 50"); return [long, text()]; }""")
        if said != [["Show 20 more", "Show 100 more", "Show fewer", "120 of 3,000"], ["Show fewer", "50 of 50"]]:
            problems.append(f"the run list's buttons say {said}")
    except Error as e:
        problems.append("couldn't finish: " + str(e).splitlines()[0])
    page.close()
    return problems


def run(browser, base, sizes, tries=1):
    failed = 0
    for width, height in sizes:
        for view in ("alliance", "servers", "moves", *SMALL, "operations"):
            look = check_operations if view == "operations" else check
            problems = look(browser, base, view, width, height)
            for _ in range(tries - 1):  # a passing network problem isn't worth an email
                if problems:
                    time.sleep(20)
                    problems = look(browser, base, view, width, height)
            failed += bool(problems)
            print(f"{'FAIL' if problems else 'ok  '} {width}x{height} {view} {'; '.join(problems)}")
            if problems and os.environ.get("GITHUB_ACTIONS"):  # shown at the top of the run's page
                print(f"::error title=Problem on the page::{view} at {width}x{height}: {'; '.join(problems)}")
    return failed


def main():
    if len(sys.argv) > 1:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=os.environ.get("CHECK_BROWSER"))
            return 1 if run(browser, sys.argv[1], [(390, 844), (1440, 900)], tries=3) else 0
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "site", folder, dirs_exist_ok=True)
    shutil.copytree(ROOT / "data", folder / "data")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not (folder / "data" / "runs.json").exists():  # a new copy has no log yet
        track.DATA, track.RUNS, track.THIS_JOB, track.US = folder / "data", folder / "data" / "runs.json", folder / "data" / "job.json", folder / "data" / "us"
        track.record_run(track.iso(datetime.now(timezone.utc)), "main")
    (folder / "data" / "status.json").write_text(json.dumps({"checked_at": now}))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        failed = run(p.chromium.launch(channel=os.environ.get("CHECK_BROWSER")), f"http://127.0.0.1:{server.server_port}/", SIZES)
    shutil.rmtree(folder)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
