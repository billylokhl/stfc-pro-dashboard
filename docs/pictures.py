"""Take the README's pictures again, from the data saved in the project.

  pip install playwright && playwright install chromium
  python scripts/track.py overview
  python docs/pictures.py

Each picture is taken in dark and light mode, and GitHub shows the one that matches the reader's.
Only pictures that name no players are used, because these stay in the project's history for good.
"""
import base64
import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
sys.path.insert(0, str(ROOT / "tests"))
from check_layout import Quiet  # noqa: E402

# name: (tab, what to photograph, width of the page)
SECTIONS = {
    "grades": ("moves", "#glist", 780),
    "moves": ("moves", "#flow [role=group][aria-label='Moves between alliances']", 700),
    "change": ("servers", "#server-population [role=group][aria-label='Change in players on every US server']", 470),
    "compare": ("servers", "#compare-servers [role=group][aria-label$='against Players']", 620),
}

# Every member of our alliance as their planet, stacked by ops level: the first chart on the page.
BANNER = """() => {
  const css = getComputedStyle(document.documentElement), W = 1280, H = 380, size = 21, from = 14;
  const out = document.createElement("div"); out.id = "banner";
  out.style.cssText = `position:fixed;inset:0 auto auto 0;z-index:99;width:${W}px;height:${H}px;background:var(--bg);overflow:hidden`;
  const stacks = {};
  for (const [id, m] of Object.entries(MEMBERS)) {
    const n = stacks[m.level] = (stacks[m.level] || 0) + 1, i = planetImg(id, size);
    i.style.cssText = `position:absolute;left:${(m.level - from) * 20.2}px;bottom:${18 + (n - 1) * (size + 2)}px`; out.append(i);
  }
  const words = document.createElement("div"); words.style.cssText = "position:absolute;left:52px;top:52px";
  const h = document.createElement("h1"); h.textContent = "STFC dashboard"; h.style.fontSize = "76px";
  const p = document.createElement("p"); p.textContent = "How alliances and servers change over time"; p.style.cssText = "font-size:27px;margin:14px 0 0;color:var(--muted)";
  words.append(h, p); out.append(words); document.body.append(out);
}"""

HERO = """<style>body{margin:0;background:transparent}div{position:relative;width:1240px;height:700px}
img{position:absolute;display:block;border:1px solid %s;box-shadow:0 10px 30px #0005}
.desk{left:20px;top:20px;width:960px;border-radius:10px}.phone{right:20px;top:50px;width:300px;border-radius:26px;border-width:5px}</style>
<div><img class="desk" src="data:image/png;base64,%s"><img class="phone" src="data:image/png;base64,%s"></div>"""


def main():
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "site", folder, dirs_exist_ok=True)
    shutil.copytree(ROOT / "data", folder / "data")
    (folder / "data" / "status.json").write_text(json.dumps({"checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
    members = {i: {"level": m["level"]} for i, m in json.loads((ROOT / "data" / "state.json").read_text())["members"].items()}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for mode in ("dark", "light"):
            def view(name, width, height, scale=2):
                """One tab, tall enough that nothing has to scroll under the bar at the top."""
                context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                              locale="en-US", timezone_id="America/Los_Angeles")
                context.add_init_script(f"localStorage.setItem('theme', '{mode}')")
                page = context.new_page()
                page.goto(f"{base}#{name}")
                page.wait_for_selector("#main:not([hidden])")
                page.wait_for_timeout(600)
                return page

            for name, (tab, what, width) in SECTIONS.items():
                page = view(tab, width, 12000)
                box = page.locator(what).bounding_box()
                pad = 14
                page.screenshot(path=OUT / f"{name}-{mode}.png", clip={
                    "x": box["x"] - pad, "y": box["y"] - pad, "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad})
                page.context.close()

            page = view("alliance", 1280, 380)
            page.evaluate(BANNER.replace("MEMBERS", json.dumps(members)))
            page.wait_for_timeout(200)
            page.locator("#banner").screenshot(path=OUT / f"banner-{mode}.png")
            page.context.close()

            shots = []
            for tab, width, height in (("servers", 1200, 800), ("alliance", 390, 800)):
                page = view(tab, width, height)
                shots.append(base64.b64encode(page.screenshot()).decode())
                page.context.close()
            page = browser.new_page(viewport={"width": 1240, "height": 700}, device_scale_factor=1.5)
            page.set_content(HERO % ("#294152" if mode == "dark" else "#cbd7df", *shots))
            page.wait_for_timeout(300)
            page.screenshot(path=OUT / f"dashboard-{mode}.png", omit_background=True)
            page.close()
    shutil.rmtree(folder)


if __name__ == "__main__":
    main()
