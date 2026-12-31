#!/usr/bin/env python3
"""Track an STFC alliance roster from stfc.pro. Standard library only.

  track.py check          fetch the roster, record changes in data/
  track.py servers        refresh the US server comparison, at most once a day
  track.py former         look up where former members are now
  track.py past           read new members' earlier max power, once each
  track.py alliances      record the other alliances on our server, and who moves between them
  track.py us             read some of the other US servers' lists of alliances, each once a day
  track.py overview       put everyone in one file and count the day's totals; reads nothing
  track.py visits         read how often each tab was opened, from GoatCounter; reads nothing from stfc.pro
  track.py log            add what this job read, and the size of the data, to data/runs.json; reads nothing
  track.py health         fail if rosters or server lists are overdue, or something is past its limit; reads nothing
  track.py notify         post the changes from the last check to Discord
  track.py test-discord   post a test message to Discord
"""
import gzip
import http.client
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ALLIANCE_ID = int(os.environ.get("ALLIANCE_ID") or 1057081481)
URL = f"https://stfc.pro/alliances/{ALLIANCE_ID}"
DATA = Path(os.environ.get("DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
STATE, EVENTS = DATA / "state.json", DATA / "events.json"
SERVERS, SERVER_HISTORY = DATA / "servers.json", DATA / "server_history.json"
FORMER, HISTORY = DATA / "former.json", DATA / "history.json"
PAST = DATA / "past_power.json"
STATUS, PENDING = DATA / "status.json", DATA / "pending.json"  # both git-ignored
PLAYER_URL = "https://stfc.pro/players/"
SERVERS_URL, REGION = "https://stfc.pro/servers", "US"
USER_AGENT = "stfc-roster-tracker/1.0 (alliance roster check)"
# A record this far behind the others was skipped by the site's latest refresh.
STALE_AFTER = timedelta(hours=3)
RANKS = ("Agent", "Operative", "Premier", "Commodore", "Admiral")  # lowest first
# Someone missing from the list has left only if a refresh at least this much later agrees.
CONFIRM_AFTER = timedelta(hours=1)
# Stats worth following over time. Rankings are left out: they move when other people do.
TRACKED = ("level", "power", "max_power", "arena", "assessment", "missions", "prestige", "ships_destroyed",
           "player_damage", "power_destroyed", "hostiles_destroyed", "hostile_damage", "mined", "raided",
           "helps", "rss_contributed", "iso_contributed")
KEEP_ALL = timedelta(days=14)  # older history is thinned to one point a day
DAY_ZONE = ZoneInfo("America/Los_Angeles")  # must match the days on the page's Activity section
RETRY_WAIT = 10  # seconds
LOOKUP_LIMIT, LOOKUP_PAUSE = 40, 2  # former members per run, and seconds between them
# Every alliance on our server is listed on one page, which is read each time. One with this many
# members is followed from then on, even if it later shrinks or merges away: that is when its
# history matters most. OTHERS is where we started, in December 2026.
FOLLOW_FROM, FOLLOW_MOST = 20, 30
OTHERS = {
    2056120703: "TNG", 512403193: "EGH", 1882289855: "QC", 3073575872: "XFWD", 1800252084: "AMP", 1179286229: "DMN",
    1101238762: "FAZE", 4011314167: "AVJ", 606443120: "RGNT", 1543009273: "TRA", 2892370856: "TOG",
}
# Every US server's list of alliances, kept for the day the page covers more than our server.
US = DATA / "us"  # days/<Pacific day>.json and names/<server>.json; not published
US_LIMIT, US_EVERY = 25, timedelta(hours=20)  # servers per run; how often each
US_OPS = DATA / "us_ops.json"  # {server: {day: how many players at each ops level}}
US_TRIED = US / "tried.json"  # {server: day} for those read but not saved, so they too wait a week
US_OPS_LIMIT, US_OPS_DAY = 75, 10  # alliance pages per run, and servers per day
EMPTY_POWER = 10_000  # an alliance averaging less than this per member looks abandoned: Server 13 lists dozens at about 1,000
DIRECTORY = DATA / "directory.json"  # the whole list, by ID
ALLIANCES, MOVES = DATA / "alliances.json", DATA / "moves.json"
OPS = DATA / "ops.json"  # how many people in our server's alliances are at each ops level, a day at a time
OPS_BASE, OPS_WHO = DATA / "ops_base.json", timedelta(days=90)  # everyone's [level, alliance, name] at the end of the day before, and now (not published); how long names are kept
CHANGES = DATA / "changes.json"  # every alliance's changes of ops level, rank and name, together; rebuilt each run, not committed
OVERVIEW = DATA / "overview.json"  # everyone in the alliances we read; rebuilt each run, not committed
PVP, PVP_DAYS, PVP_RECENT = DATA / "pvp.json", 90, timedelta(days=5)  # who destroyed player ships or did player damage each Pacific day; rebuilt each run, not committed
SMALLER = DATA / "smaller.json"  # who is in the alliances too small to follow, as of their last daily reading
BALANCE = DATA / "balance.json"  # {Pacific day: {alliance: [members, power, max power]}}
JOINED = DATA / "joined.json"  # {alliance: {date: how many current members joined then}}
ALLIANCE_PAUSE, ALLIANCE_EVERY = 5, timedelta(hours=1.9)  # seconds between pages; how often to read each
# A list that suddenly shrinks or vanishes may be a site fault or a real merger. It is believed once
# it has lasted this long; until then the last good roster stands.
BELIEVE_AFTER = timedelta(hours=12)
MOVE_LIMIT, MOVE_EVERY = 15, timedelta(hours=2.5)  # leavers looked up per run, and how often each
SETTLED_AFTER = timedelta(days=3)  # people often spend a while between alliances
SMALL_LIMIT, SMALL_EVERY = 35, timedelta(hours=20)  # alliances too small to follow: read per run, and how often each
PAST_LIMIT = 5  # new members per run whose earlier max power is read

# Our name for each stat -> the site's field.
STATS = {
    "max_power": "max_power", "global_rank": "global_rank", "region_rank": "region_rank",
    "server_rank": "server_rank", "level_rank": "level_rank", "level_percentile": "level_percentile",
    "arena": "arr", "assessment": "ass", "missions": "mcomplete", "prestige": "prestige",
    "kd": "kdr", "ships_destroyed": "pdestroyed", "player_damage": "pdamage", "power_destroyed": "pd",
    "hostiles_destroyed": "hdestroyed", "hostile_damage": "hdamage",
    "mined": "rssmined", "raided": "rss",
    "helps": "ahelps", "rss_contributed": "acontrib", "iso_contributed": "aisocontrib",
    "streak": "consecutive_days_active",
}


class CheckError(Exception):
    """The page can't be trusted; saved data must be left alone."""


class NotFound(CheckError):
    """stfc.pro has no such page."""


def parse_time(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def embedded(html, key):
    """Yield the objects starting with `key` in the page's embedded Next.js data."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\s*\]\)', html)
    payload = "".join(json.loads(c) for c in chunks)
    decoder = json.JSONDecoder()
    for match in re.finditer(r'\{"%s":' % key, payload):
        try:
            yield decoder.raw_decode(payload, match.start())[0]
        except json.JSONDecodeError:
            continue


def parse_players(html, alliance_id):
    players = {}
    for p in embedded(html, "playerid"):
        # A damaged record is skipped, which record() treats as "missing", not as a change.
        if p.get("allianceid") != alliance_id or not isinstance(p.get("owner"), str) or not p["owner"] \
                or type(p.get("level")) is not int or p["level"] < 1:
            continue
        i = str(p["playerid"])
        if i not in players or (p.get("lastmodified") or "") > (players[i].get("lastmodified") or ""):
            players[i] = p
    return players


def number(value):
    return value if type(value) in (int, float) else None


def build_state(players, trust_count=False):
    if not players:
        raise CheckError("No players found. The page layout may have changed, or the request was blocked.")
    first = next(iter(players.values()))
    reported = statistics.mode(number(p.get("alliance_totalplayers")) or 0 for p in players.values())
    if len(players) < reported * 0.9 and not trust_count:
        raise CheckError(f"Found {len(players)} players but the site reports {reported}; the list looks incomplete.")

    seen = {i: parse_time(p["lastmodified"]) for i, p in players.items() if p.get("lastmodified")}
    typical = statistics.median_low(list(seen.values())) if seen else None
    members = {}
    for i, p in sorted(players.items(), key=lambda kv: int(kv[0])):
        members[i] = {
            "name": p["owner"][1:] if p["owner"].startswith("$$") else p["owner"],  # Next.js escapes a leading $
            "level": p["level"],
            "rank": p.get("rankdesc") or "",
            "power": number(p.get("power")) or 0,
            "joined": (p.get("ajoined") or "")[:10],
            "stale": bool(typical and i in seen and typical - seen[i] > STALE_AFTER),
            "title": p.get("playertitle") or "",
            "stats": {key: number(p.get(field)) for key, field in STATS.items()},
        }
    return {
        "alliance": {"id": first["allianceid"], "name": first.get("name"), "tag": first.get("tag"),
                     "server": first.get("server"), "url": f"https://stfc.pro/alliances/{first['allianceid']}"},
        "data_as_of": iso(typical) if typical else None,
        "members": members,
    }


def diff(old, new, now):
    events = []

    def add(kind, i, m, **extra):
        events.append({"time": now, "type": kind, "id": i, "name": m["name"], "level": m["level"], **extra})

    for i, m in new.items():
        if i not in old:
            add("joined", i, m)
            continue
        before = old[i]
        if m["name"] != before["name"]:
            add("name", i, m, **{"from": before["name"]})
        if m["rank"] != before["rank"] and m["rank"] and before["rank"]:  # blank means the site didn't say
            add("rank", i, m, **{"from": before["rank"], "to": m["rank"]})
        if m["level"] != before["level"]:
            add("level", i, m, **{"from": before["level"]})
    for i, m in old.items():
        if i not in new:
            add("left", i, m, power=m.get("power"))
    return events


def keep_unconfirmed(previous, state, now):
    """Hold on to members who vanished until a later site refresh agrees they left."""
    seen_at = state["data_as_of"] or now
    for i, m in previous["members"].items():
        if i in state["members"]:
            continue
        missing_at = m.get("missing_at", seen_at)
        if parse_time(seen_at) - parse_time(missing_at) < CONFIRM_AFTER:
            state["members"][i] = {**m, "missing_at": missing_at}


def load(path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def save(path, value, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, **({"separators": (",", ":")} if compact else {"indent": 1})) + "\n", "utf-8")
    tmp.replace(path)


def record(html, now, allow_big_drop=False):
    """Compare a fetched page with the saved roster and save the result."""
    state = build_state(parse_players(html, ALLIANCE_ID), trust_count=allow_big_drop)
    previous, events = load(STATE, None), load(EVENTS, [])
    new_events = []
    if previous:
        before, after = len(previous["members"]), len(state["members"])
        if after < before * 0.7 and not allow_big_drop:
            raise CheckError(f"Roster fell from {before} to {after} in one check, which looks like a site fault. "
                             "If it is real, run the workflow by hand with 'Accept a large drop' ticked.")
        if not allow_big_drop:
            keep_unconfirmed(previous, state, now)
        new_events = diff(previous["members"], state["members"], now)
        gone_before = {e["id"] for e in events if e["type"] == "left"}
        for e in new_events:
            if e["type"] == "joined" and e["id"] in gone_before:
                e["returning"] = True
    state["tracking_since"] = previous["tracking_since"] if previous else now
    save(EVENTS, events + new_events)
    save(HISTORY, extend_history(load(HISTORY, {"times": [], "members": {}}), state), compact=True)
    save(STATE, state)
    save(STATUS, {"checked_at": now})
    save(PENDING, new_events)
    return state, new_events


def last_check(now):
    """When our own page was last read, if that was too recent to read it again. Otherwise None.

    Every push starts a run, so without this a busy evening of changes would keep asking for the same page.
    The time comes from ALLIANCES, which is committed; STATUS isn't, so each run starts without it."""
    at = load(ALLIANCES, {}).get(str(ALLIANCE_ID), {}).get("checked_at")
    return at if at and STATE.exists() and parse_time(now) - parse_time(at) <= ALLIANCE_EVERY else None


def extend_history(history, state):
    """Add this refresh. Each stat is stored as [time index, value] pairs, only when it changes."""
    times, members, now = history["times"], history["members"], state["data_as_of"]
    if not now or (times and now <= times[-1]):
        return history
    times.append(now)
    for i, m in state["members"].items():
        # "fresh" is only kept for members whose record is sometimes missing or out of date, so
        # the page can say "no data" for that time instead of calling them quiet.
        fresh = int("missing_at" not in m and not m.get("stale"))
        known = members.get(i, {})
        if not fresh or "fresh" in known:
            points = members.setdefault(i, {}).setdefault("fresh", [])
            if not points or points[-1][1] != fresh:
                points.append([len(times) - 1, fresh])
        if "missing_at" in m:
            continue
        for key in TRACKED:
            value = m[key] if key in m else m["stats"].get(key)
            if value is None:
                continue
            value = float(f"{value:.9g}") if abs(value) >= 1e9 else value  # plenty of precision, less space
            points = members.setdefault(i, {}).setdefault(key, [])
            if not points or points[-1][1] != value:
                points.append([len(times) - 1, value])
    return thin_history(history)


def thin_history(history):
    times = history["times"]
    days = [parse_time(t).astimezone(DAY_ZONE).date() for t in times]
    cutoff = parse_time(times[-1]) - KEEP_ALL
    last_of_day = {day: n for n, day in enumerate(days)}
    keep = [n for n, t in enumerate(times) if n == 0 or parse_time(t) >= cutoff or last_of_day[days[n]] == n]
    if len(keep) == len(times):
        return history
    # A dropped point's value moves to the next kept time, unless a later value replaces it there.
    moved = {old: next(new for new, k in enumerate(keep) if k >= old) for old in range(len(times))}
    for stats in history["members"].values():
        for key, points in stats.items():
            merged = {}
            for n, value in points:
                merged[moved[n]] = value
            out = []
            for n, value in sorted(merged.items()):
                if not out or out[-1][1] != value:
                    out.append([n, value])
            stats[key] = out
    history["times"] = [times[k] for k in keep]
    return history


def build_servers(html, now):
    servers = {}
    for s in embedded(html, "serverid"):
        if s.get("region") == REGION and s.get("name") and s.get("players"):
            servers[str(s["serverid"])] = {
                "name": s["name"], "players": s["players"], "avg_level": s.get("avglevel"),
                "max_level": s.get("maxlevel"), "total_power": s.get("totalpower"),
                "wins": s.get("incwins") or 0, "losses": s.get("incloss") or 0,
                "opened": (s.get("created") or "").removeprefix("$D")[:10],
                "as_of": (s.get("lastmodified") or "").removeprefix("$D"),
            }
    if not servers:
        raise CheckError("No servers found. The servers page may have changed.")
    times = [parse_time(s.pop("as_of") or now) for s in servers.values()]
    return {"region": REGION, "data_as_of": iso(max(times)), "fetched_at": now,
            "servers": dict(sorted(servers.items(), key=lambda kv: int(kv[0])))}


def record_servers(html, now):
    """Save the current servers, plus one compact snapshot per day for comparisons."""
    current, previous = build_servers(html, now), load(SERVERS, None)
    if previous and len(current["servers"]) < len(previous["servers"]) * 0.95 \
            and parse_time(now) - parse_time(previous["fetched_at"]) < timedelta(days=3):  # after that, believe it (mergers)
        raise CheckError("Several servers are missing from the page; keeping the saved data.")
    date = current["data_as_of"][:10]
    history = [h for h in load(SERVER_HISTORY, []) if h["date"] != date]
    history.append({"date": date, "servers": {
        i: [s["players"], s["avg_level"], s["total_power"], s["wins"], s["losses"]] for i, s in current["servers"].items()}})
    save(SERVER_HISTORY, sorted(history, key=lambda h: h["date"]), compact=True)
    save(SERVERS, current)
    return current


def servers_due(now):
    saved = load(SERVERS, None)
    return not saved or parse_time(now) - parse_time(saved["fetched_at"]) > timedelta(hours=20)


def follow_events(former, events):
    """Start following people who left, and close the chapter when they come back."""
    players = former["players"]
    for e in events:
        if e["time"] <= former["through"]:
            continue
        i = e["id"]
        if e["type"] == "left":
            f = players.setdefault(i, {"moves": []})
            f.update(name=e["name"], left=e["time"], left_level=e["level"], left_power=e.get("power"),
                     level=e["level"], power=e.get("power"), status="waiting", alliance=None, checked_at=None)
            f.pop("unlisted_since", None)
            f["moves"].append({"time": e["time"], "type": "left"})
        elif e["type"] == "joined" and i in players:
            players[i].update(name=e["name"], level=e["level"], status="returned", alliance=None)
            players[i].pop("unlisted_since", None)
            players[i]["moves"].append({"time": e["time"], "type": "returned"})
    if events:
        former["through"] = max(former["through"], max(e["time"] for e in events))


def update_former(f, page, player_id, now, came_from=ALLIANCE_ID):
    """Apply one player's page. `page` is None when stfc.pro has no page for them."""
    f["checked_at"] = now
    if page is None:  # maybe a deleted account, maybe a glitch: keep the last known details for good
        f["status"] = "unlisted"
        f.setdefault("unlisted_since", now)
        return
    p = next((p for p in embedded(page, "playerid") if str(p.get("playerid")) == player_id
              and isinstance(p.get("owner"), str) and type(p.get("level")) is int), None)
    if p is None:
        raise CheckError(f"No player data on the page of {f['name']}.")
    f.pop("unlisted_since", None)
    if p.get("allianceid") == came_from:
        if f["status"] == "unlisted":
            f["status"] = "waiting"
        return  # their page hasn't caught up; the roster decides who is a member
    f.update(name=p["owner"].removeprefix("$") if p["owner"].startswith("$$") else p["owner"],
             level=p["level"], power=number(p.get("power")), server=p.get("server"), as_of=p.get("lastmodified"))
    before = f["alliance"]
    if p.get("allianceid") and (p.get("name") or p.get("tag")):
        after = {"id": p["allianceid"], "tag": p.get("tag") or "", "name": p.get("name") or "", "server": p.get("server")}
        if not before or before["id"] != after["id"]:
            f["moves"].append({"time": now, "type": "joined", "alliance": after})
        f.update(status="alliance", alliance=after)
    else:
        if before:
            f["moves"].append({"time": now, "type": "unallied", "alliance": before})
        f.update(status="none", alliance=None)


def lookup_due(f, now):
    if f["status"] == "returned":
        return False
    wait = timedelta(hours=2.5)
    if f["status"] == "unlisted":  # daily at first, then weekly: a deleted account won't be back
        gone = parse_time(now) - parse_time(f["unlisted_since"])
        wait = timedelta(hours=20) if gone < timedelta(days=30) else timedelta(days=7)
    return not f["checked_at"] or parse_time(now) - parse_time(f["checked_at"]) > wait


def record_former(now, get=None):
    former = load(FORMER, {"through": "", "players": {}})
    follow_events(former, load(EVENTS, []))
    due = sorted((i for i, f in former["players"].items() if lookup_due(f, now)),
                 key=lambda i: former["players"][i]["checked_at"] or "")[:LOOKUP_LIMIT]
    problem = None
    for n, i in enumerate(due):
        if n:
            time.sleep(LOOKUP_PAUSE)
        try:
            try:
                page = (get or fetch)(PLAYER_URL + i)
                page = None if "Player Not Found" in page and '\\"playerid\\":' + i not in page else page
            except NotFound:
                page = None
            update_former(former["players"][i], page, i, now)
        except CheckError as e:  # stop rather than keep knocking; the rest are tried next time
            problem = e
            break
    save(FORMER, former)
    if problem:
        raise problem
    return former, len(due)


# What this command has asked stfc.pro for: pages by purpose, and what went wrong.
READS, PURPOSE = Counter(), ""


def purpose(url):
    return "other servers" if PURPOSE == "us" else "players" if url.startswith(PLAYER_URL) else "server lists" if url.startswith(SERVERS_URL) else "alliances"


def fetch(url=URL):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    for attempt in range(3):
        READS[purpose(url)] += 1
        try:
            with urllib.request.urlopen(request, timeout=45) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound("stfc.pro has no such page.") from e
            if e.code < 500:  # refused, not a hiccup: don't hammer the site
                READS["refused"] += 1
                raise CheckError(f"stfc.pro answered HTTP {e.code}.") from e
            error = e
        except (OSError, http.client.HTTPException) as e:
            error = e
        READS["errors"] += 1
        if attempt < 2:
            time.sleep(10 * (attempt + 1))
    raise CheckError(f"Could not reach stfc.pro: {error}")


def past_power(html, player_id):
    """Max power 90, 30 and 7 days ago, from a player's own page. None if the page doesn't say."""
    for p in embedded(html, "playerid"):
        if str(p["playerid"]) == player_id and "cur_max_power" in p:
            values = [str(p.get(f"{days}d_hist_max_power")) for days in (90, 30, 7)]  # sent as text
            return [int(v) or None if v.isdecimal() else None for v in values]  # 0: no record then
    return None


def record_past(now, get=None):
    """Read the earlier max power of members we haven't looked up yet, once each."""
    past, members = load(PAST, {}), load(STATE, {"members": {}})["members"]
    due = [i for i, m in members.items() if i not in past and not m.get("missing_at")][:PAST_LIMIT]
    try:
        for n, i in enumerate(due):
            if n:
                time.sleep(LOOKUP_PAUSE)
            try:
                values = past_power((get or fetch)(PLAYER_URL + i), i)
            except NotFound:
                values = None
            past[i] = {"at": now, "max_power": values or [None] * 3}
    finally:  # keep what was read before any problem
        save(PAST, past, compact=True)
    return len(due)


def folder(alliance_id):
    return DATA / "alliances" / str(alliance_id)


def record_other(html, alliance_id, known, now):
    """Save another alliance's roster. Returns its entry for alliances.json."""
    where = folder(alliance_id)
    previous, events = load(where / "state.json", None), load(where / "events.json", [])
    players = parse_players(html, alliance_id)
    if not players and "Alliance Not Found" not in html:
        raise CheckError("no players on the page")
    if not players and not previous:
        raise CheckError("stfc.pro has no such alliance")
    if players:
        state = build_state(players, trust_count=True)
        counts = [number(p.get("alliance_totalplayers")) or 0 for p in players.values()]
        reported = statistics.mode(counts)
    else:  # disbanded, if it lasts
        state, reported = {**previous, "members": {}, "data_as_of": now}, 0
    had, has = sum("missing_at" not in m for m in previous["members"].values()) if previous else 0, len(state["members"])
    entry = {**known, "checked_at": now}
    if has < had * 0.7 or has < reported * 0.9 and has < had or not previous and has < reported * 0.8:
        since = entry.setdefault("doubt_since", now)
        if parse_time(now) - parse_time(since) < BELIEVE_AFTER:
            return entry
    entry.pop("doubt_since", None)
    save_roster(where, state, previous, events, now, bool(players))
    return {**renamed(entry, state, now), **summary(state)}


def save_roster(where, state, previous, events, now, found=True):
    """Save a roster with what changed since the last one. `found` is False for an alliance with nobody left."""
    new_events = []
    if previous:
        if found:
            keep_unconfirmed(previous, state, now)
        new_events = diff(previous["members"], state["members"], now)
    state["tracking_since"] = previous["tracking_since"] if previous else now
    save(where / "events.json", events + new_events, compact=True)
    if found:
        save(where / "history.json", extend_history(load(where / "history.json", {"times": [], "members": {}}), state), compact=True)
    save(where / "state.json", state, compact=True)


def grown(alliance_id, now):
    """A small alliance is big enough to follow. Its daily readings are too far apart for Activity, so that starts afresh."""
    where = folder(alliance_id)
    state = load(where / "state.json", None)
    if state:
        save(where / "state.json", {**state, "tracking_since": now}, compact=True)
        if (where / "history.json").exists():
            (where / "history.json").replace(where / "daily.json")


def renamed(entry, state, now):
    """Note an alliance's old name or tag when it changes. Its ID never does."""
    a, was = state["alliance"], (entry.get("tag"), entry.get("name"))
    if entry.get("name") and was != (a["tag"], a["name"]):
        entry = {**entry, "formerly": [*entry.get("formerly", []), {"tag": was[0], "name": was[1], "until": now}]}
    return entry


def rosters(alliance_id):
    path = STATE if alliance_id == ALLIANCE_ID else folder(alliance_id) / "state.json"
    return load(path, {"members": {}})["members"].values()


def summary(state):
    a, present = state["alliance"], state["members"].values()
    return {"tag": a["tag"], "name": a["name"], "server": a["server"], "members": len(present),
            "power": sum(m["power"] for m in present), "tracking_since": state["tracking_since"], "data_as_of": state["data_as_of"]}


def read_directory(html, server, expect=str(ALLIANCE_ID)):
    """{ID: tag, name, members, power} for every alliance on the server's page."""
    found = {str(a["id"]): {"tag": a.get("tag") or "", "name": a.get("name") or "", "members": a["players"], "power": number(a.get("power")) or 0}
             for a in embedded(html, "id") if a.get("server") == server and type(a.get("players")) is int}
    if not found or expect and expect not in found:
        raise CheckError("the server's list of alliances looks incomplete")
    return found


def record_us(now, get=None):
    """Save who is on other US servers' lists of alliances, one page each, those waiting longest first.

    A day's file has {server: {at, alliances: {ID: [members, power]}}}. Names are kept apart, because they rarely change."""
    servers, home = load(SERVERS, {"servers": {}})["servers"], load(STATE, {"alliance": {"server": None}})["alliance"]["server"]
    directory = load(DIRECTORY, {"alliances": {}})
    path = US / "days" / f"{parse_time(now).astimezone(DAY_ZONE).date()}.json"
    today, latest = load(path, {}), {}
    for f in sorted((US / "days").glob("*.json"))[-4:]:
        latest.update(load(f, {}))
    if str(home) in servers and directory["alliances"] and str(home) not in today:  # already read by our own check
        keep_list(today, latest, str(home), directory["alliances"], directory["checked_at"])
    due = sorted((i for i in servers if i != str(home) and (i not in latest or parse_time(now) - parse_time(latest[i]["at"]) > US_EVERY)),
                 key=lambda i: (latest.get(i, {}).get("at", ""), int(i)))[:US_LIMIT]
    done, problems = [], []
    for n, i in enumerate(due):
        if n:
            time.sleep(ALLIANCE_PAUSE)
        try:
            html = (get or fetch)(f"{SERVERS_URL}/{i}")
        except NotFound:
            problems.append(f"server {i}: no page")
            continue
        except CheckError as e:  # down or refusing: stop, and leave the rest for the next run
            problems.append(str(e))
            break
        try:
            listed, before = read_directory(html, int(i), expect=None), latest.get(i, {}).get("alliances", {})
            if len(listed) < len(before) * 0.7:  # kept only if it is still so once the last good list is a few days old
                raise CheckError(f"its list fell from {len(before)} alliances to {len(listed)}")
            keep_list(today, latest, i, listed, now)
            done.append(i)
        except CheckError as e:
            problems.append(f"server {i}: {e}")
    if today:
        save(path, dict(sorted(today.items(), key=lambda kv: int(kv[0]))), compact=True)
    return done, problems


def record_us_ops(now, get=None):
    """Count players at each ops level on other US servers, each about once a week. Only the counts are kept, never who.

    It reads the alliances with FOLLOW_FROM members or more. A server is saved only once all of them have been
    read, and only US_OPS_DAY servers are read in a day, so the week's reading stays spread out."""
    saved, today, latest = load(US_OPS, {}), str(parse_time(now).astimezone(DAY_ZONE).date()), {}
    servers, home = load(SERVERS, {"servers": {}})["servers"], str(load(STATE, {"alliance": {"server": None}})["alliance"]["server"])
    for f in sorted((US / "days").glob("*.json"))[-4:]:
        latest.update(load(f, {}))
    big = lambda i: [a for a, (n, power) in latest[i]["alliances"].items() if n >= FOLLOW_FROM and power >= n * EMPTY_POWER]
    empty = lambda i: sum(n >= FOLLOW_FROM and power < n * EMPTY_POWER for n, power in latest[i]["alliances"].values())
    old = lambda i: (parse_time(now).astimezone(DAY_ZONE).date() - datetime.fromisoformat(max(saved[i])).date()).days if saved.get(i) else 999
    keep = lambda i, levels, n, bare=0: saved.setdefault(i, {}).update({today: {"levels": {str(l): k for l, k in sorted(Counter(levels).items())}, "alliances": n, "empty": empty(i) + bare}})
    tried = load(US_TRIED, {})
    waiting = lambda i: i in tried and (parse_time(now).astimezone(DAY_ZONE).date() - datetime.fromisoformat(tried[i]).date()).days < 7
    if home in servers and home in latest and old(home) >= 7:  # our own check has these already
        paths = {a: STATE if int(a) == ALLIANCE_ID else folder(int(a)) / "state.json" for a in big(home)}
        rosters = {a: load(p, {"members": {}})["members"] for a, p in paths.items()}
        if rosters and all(rosters.values()):
            keep(home, {i: m["level"] for r in rosters.values() for i, m in r.items()}.values(), len(rosters))
    left, done, problems = US_OPS_DAY - sum(today in d for i, d in saved.items() if i != home) - sum(day == today for day in tried.values()), [], []
    due, pages = sorted((i for i in servers if i != home and i in latest and big(i) and old(i) >= 7 and not waiting(i)), key=lambda i: (-old(i), int(i))), 0
    for i in due[:max(0, left)]:
        if pages and pages + len(big(i)) > US_OPS_LIMIT:
            break
        levels, bare = {}, []
        for a in big(i):
            time.sleep(ALLIANCE_PAUSE)
            pages += 1
            try:
                players = parse_players((get or fetch)(f"https://stfc.pro/alliances/{a}"), int(a))
            except NotFound:  # closed since the list was read
                players = {}
            except CheckError as e:  # down or refusing: stop; this server starts again next time
                save(US_OPS, saved, compact=True)
                return done, problems + [str(e)]
            bare += [] if players else [a]
            levels.update({p: v["level"] for p, v in players.items()})
        # A page can list nobody although the server's list gives the alliance members. That is fine unless they matter.
        power = {a: latest[i]["alliances"][a][1] for a in big(i)}
        if not levels or sum(power[a] for a in bare) > sum(power.values()) * 0.02:
            tried[i] = today
            problems.append(f"server {i}: {len(bare)} of {len(big(i))} alliances had no players on their page: {', '.join(bare)}")
        else:
            tried.pop(i, None)
            keep(i, levels.values(), len(big(i)) - len(bare), len(bare))
            done.append(i)
    save(US_TRIED, tried, compact=True)
    save(US_OPS, saved, compact=True)
    return done, problems


def keep_list(today, latest, server, listed, at):
    today[server] = latest[server] = {"at": at, "alliances": {a: [v["members"], v["power"]] for a, v in listed.items()}}
    path = US / "names" / f"{server}.json"
    names = load(path, {})
    changed = {a: [v["tag"], v["name"], at[:10]] for a, v in listed.items() if [v["tag"], v["name"]] != (names.get(a) or [[]])[-1][:2]}
    for a, name in changed.items():
        names.setdefault(a, []).append(name)
    if changed:
        save(path, names, compact=True)


def followed(index, listed):
    """The other alliances to read: those we began with, any followed before, and any big enough now."""
    ids = {str(i) for i in OTHERS} | set(index) - {str(ALLIANCE_ID)}
    big = sorted((i for i, a in listed.items() if a["members"] >= FOLLOW_FROM and i != str(ALLIANCE_ID)), key=lambda i: -listed[i]["members"])
    for i in big:
        if len(ids) < FOLLOW_MOST:
            ids.add(i)
    # One that has gone for good is left alone unless it comes back.
    return [int(i) for i in ids if not (index.get(i, {}).get("members") == 0 and listed and i not in listed)]


def record_alliances(now, get=None):
    """Read the other alliances, then work out who moved. One bad page doesn't hold up the rest."""
    index, problems, read, down = load(ALLIANCES, {}), [], 0, False
    directory, ours, old = load(DIRECTORY, {"alliances": {}}), load(STATE, None), "2000-01-01T00:00:00Z"
    if ours and parse_time(now) - parse_time(directory.get("checked_at", old)) > ALLIANCE_EVERY:
        server = ours["alliance"]["server"]
        try:
            directory = {"checked_at": now, "alliances": read_directory((get or fetch)(f"{SERVERS_URL}/{server}"), server)}
            save(DIRECTORY, directory, compact=True)
            read += 1
        except CheckError as e:
            if not isinstance(e, NotFound) and "incomplete" not in str(e):  # down or refusing: ask nothing more
                return index, load(MOVES, {"alliances": {}, "places": {}, "moves": []}), [str(e)]
            problems.append(str(e))
    due = [i for i in followed(index, directory["alliances"]) if parse_time(now) - parse_time(index.get(str(i), {}).get("checked_at") or old) > ALLIANCE_EVERY]
    for i in sorted(due, key=lambda i: index.get(str(i), {}).get("checked_at", "")):
        if read:
            time.sleep(ALLIANCE_PAUSE)
        read += 1
        try:
            html = (get or fetch)(f"https://stfc.pro/alliances/{i}")
        except NotFound:
            html = "Alliance Not Found"
        except CheckError as e:  # the site is down or refusing: stop rather than keep knocking
            problems.append(str(e))
            down = True
            break
        if str(i) not in index and "Alliance Not Found" not in html:
            grown(i, now)
        try:
            index[str(i)] = record_other(html, i, index.get(str(i), {}), now)
        except CheckError as e:
            problems.append(f"{index.get(str(i), {}).get('tag') or OTHERS.get(i, i)}: {e}")
    if ours:
        index[str(ALLIANCE_ID)] = {**renamed(index.get(str(ALLIANCE_ID), {}), ours, now), "ours": True, "checked_at": load(STATUS, {}).get("checked_at", now), **summary(ours)}
    save(ALLIANCES, index)
    save(JOINED, {i: dict(sorted(Counter(m["joined"] for m in rosters(int(i)) if m["joined"]).items())) for i in index}, compact=True)
    log = record_moves(now, index)
    for i, a in log["alliances"].items():  # keep the names of smaller ones current too
        a.update({k: directory["alliances"].get(i, a)[k] for k in ("tag", "name")})
    try:
        follow_moves(log, now, get)
    except CheckError as e:
        problems.append(str(e))
        down = True
    save(MOVES, log, compact=True)
    # After the moves, so someone who has just joined us is still on their old alliance's list.
    if ours and not down:
        try:
            record_small(now, directory["alliances"], index, ours["alliance"]["server"], get)
        except CheckError as e:
            problems.append(str(e))
    return index, log, problems


def record_small(now, listed, index, server, get=None):
    """Read who is in the alliances too small to follow, a share of them each run and each about once a day.
    Each has its own folder like the ones we follow, except that its history has one point a day at most.

    `gone` remembers people who dropped off a list, as [alliance, last seen there, noticed], for as
    long as a move takes to settle: they may turn up in an alliance we follow."""
    small = load(SMALLER, {"alliances": {}, "gone": {}})
    known, gone, old = small["alliances"], small["gone"], "2000-01-01T00:00:00Z"
    wanted = {i: a for i, a in listed.items() if i not in index and a["members"] and i != str(ALLIANCE_ID)}

    def let_go(a, staying=()):
        for i in [i for i in a["members"] if i not in staying]:
            del a["members"][i]
            gone[i] = [a["id"], a["checked_at"], now]

    for i, a in list(known.items()):
        if i in index:  # big enough to follow now
            del known[i]
        elif listed and i not in wanted:
            let_go(a)
    due = sorted((i for i in wanted if not (folder(int(i)) / "state.json").exists() or parse_time(now) - parse_time(known.get(i, {}).get("checked_at", old)) > SMALL_EVERY),
                 key=lambda i: (known.get(i, {}).get("checked_at", old), -wanted[i]["power"]))[:SMALL_LIMIT]
    empty, problem = 0, None
    for i in due:
        time.sleep(ALLIANCE_PAUSE)
        try:
            html = (get or fetch)(f"https://stfc.pro/alliances/{i}")
        except NotFound:
            html = ""
        except CheckError as e:  # stop rather than keep knocking; the rest are read next time
            problem = e
            break
        players = parse_players(html, int(i))
        a = known.setdefault(i, {"id": int(i), "members": {}, "checked_at": now})
        if players:
            state, where = build_state(players, trust_count=True), folder(int(i))
            members = dict(state["members"])
            save_roster(where, state, load(where / "state.json", None), load(where / "events.json", []), now)
            # Some pages always list fewer people than they count. There, someone is gone once a later reading agrees.
            whole = len(players) >= max(number(p.get("alliance_totalplayers")) or 0 for p in players.values())
            let_go(a, members if whole else state["members"])
            for m in members:
                gone.pop(m, None)
                for other in known.values():
                    other["members"].pop(m, None)
            a["members"].update({m: [v["name"], v["level"], v["power"], v["stats"].get("max_power") or v["power"]] for m, v in members.items()})
        else:  # a slip, or it has just closed: the server's list decides that
            empty += 1
        a["checked_at"] = now
    if empty > 2 and empty == len(due):
        raise CheckError("none of the smaller alliances' pages had any players")
    for i in [i for i, g in gone.items() if parse_time(now) - parse_time(g[2]) > SETTLED_AFTER]:
        del gone[i]
    for i, a in known.items():  # their names come from the server's list
        a.update({k: listed[i][k] for k in ("tag", "name") if i in listed}, server=server)
    kept = {g[0] for g in gone.values()}
    small["alliances"] = {i: a for i, a in known.items() if i in wanted or int(i) in kept}
    small["listed"] = len(wanted)
    save(SMALLER, small, compact=True)
    if problem:
        raise problem


def small_places():
    """{player: (alliance, when last seen there)} for the alliances too small to follow, and their names."""
    small = load(SMALLER, {"alliances": {}, "gone": {}})
    where = {i: (g[0], g[1]) for i, g in small["gone"].items()}
    where.update({i: (a["id"], a["checked_at"]) for a in small["alliances"].values() for i in a["members"]})
    return where, {i: {k: a.get(k, "") for k in ("tag", "name", "server")} for i, a in small["alliances"].items()}


# Career totals the Depth card adds up, in this order after each player's alliance.
CAREER = ("hostiles_destroyed", "ships_destroyed", "mined", "raided")


def record_overview(now):
    """Everyone on the server that we can see, in one small file, and each alliance's totals for the day."""
    index, places, players, totals = load(ALLIANCES, {}), load(MOVES, {}).get("places", {}), [], {}
    if not index:
        return players
    for a in index:
        path = STATE if int(a) == ALLIANCE_ID else folder(int(a)) / "state.json"
        totals[a] = [0, 0, 0]
        for i, m in load(path, {"members": {}})["members"].items():
            if places.get(i, int(a)) not in (int(a), None):  # two pages can both list someone who has just moved
                continue
            top = m["stats"].get("max_power") or m["power"]
            players.append([i, m["name"], m["level"], m["power"], top, int(a), *(m["stats"].get(k) for k in CAREER)])
            totals[a] = [n + v for n, v in zip(totals[a], (1, m["power"], top))]
    save(OVERVIEW, players, compact=True)
    # The last check of each day stands for that day.
    save(BALANCE, {**load(BALANCE, {}), str(parse_time(now).astimezone(DAY_ZONE).date()): totals}, compact=True)
    return players


def record_changes(now, days=90):
    """Changes of ops level, rank and name in every alliance we read, in one file. Moves have a log of their own."""
    since, found = iso(parse_time(now) - timedelta(days=days)), []
    for path in [STATE, *sorted((DATA / "alliances").glob("*/state.json"))]:
        events = [e for e in load(path.with_name("events.json"), []) if e["type"] in ("level", "rank", "name") and e["time"] >= since]
        a = events and load(path, {})["alliance"]["id"]
        found += [[e["time"], e["type"], e["id"], e["name"], e["level"], e["from"], e.get("to"), a] for e in events]
    save(CHANGES, sorted(found, key=lambda e: e[0]), compact=True)
    return found


def record_ops(now, players):
    """Count everyone in an alliance on our server by ops level, and what changed since the day before.

    Levels are kept rather than grades, so the page can change where a grade begins. Nothing is saved until
    every small alliance has been read once: a trend must count the same alliances throughout.
    `who` names the people behind each change: [player, name, level before, level now, alliance]."""
    small, day = load(SMALLER, {}), str(parse_time(now).astimezone(DAY_ZONE).date())
    if not players or not small.get("listed") or len(small["alliances"]) < small["listed"]:
        return None
    people = {m: [v[1], int(a), v[0]] for a, x in small["alliances"].items() for m, v in x["members"].items()}
    people.update({p[0]: [p[2], int(p[5]), p[1]] for p in players})  # read more often, so it wins
    seen = {i: v[0] for i, v in people.items()}
    base = load(OPS_BASE, None)
    known = None if not base else base["now"] if base["day"] != day else base["before"]
    known = known and {i: v if isinstance(v, list) else [v, None, None] for i, v in known.items()}  # only levels were kept at first
    before = known and {i: v[0] for i, v in known.items()}
    count = lambda levels: {str(n): k for n, k in sorted(Counter(levels).items())}
    row = {"levels": count(seen.values())}
    if before:
        row["joined"] = count(v for i, v in seen.items() if i not in before)
        row["left"] = count(v for i, v in before.items() if i not in seen)
        row["moved"] = dict(sorted(Counter(f"{before[i]}>{v}" for i, v in seen.items() if before.get(i, v) != v).items()))
        row["who"] = [[i, (people.get(i) or known[i])[2], before.get(i), seen.get(i), (people.get(i) or known[i])[1]]
                      for i in sorted(before.keys() | seen.keys()) if before.get(i) != seen.get(i)]
    days, oldest = {**load(OPS, {}), day: row}, str((parse_time(now) - OPS_WHO).astimezone(DAY_ZONE).date())
    save(OPS, {d: r if d >= oldest else {k: v for k, v in r.items() if k != "who"} for d, r in days.items()}, compact=True)
    save(OPS_BASE, {"day": day, "before": known, "now": people}, compact=True)
    return row


def rises(points):
    """[(time, amount)] for each rise of a running total. The same rule as rises() on the page: one that
    is taken back, or a dip that returns, doesn't count."""
    out, best = [], points[0][1] if points else None
    for n in range(1, len(points)):
        t, v = points[n]
        after = points[n + 1][1] if n + 1 < len(points) else None
        later = points[n + 2][1] if n + 2 < len(points) else None
        if v > best:
            if after is None or after >= v or (later is not None and later >= v):
                out.append((t, v - best))
                best = v
        elif after is not None and after < best:
            best = v  # the lower number stuck
    return out


def update_times(checked):
    """When stfc.pro refreshed everyone's totals, about three times a day, as the first check that showed each one.

    `checked` has (check before, check) for each time many of an alliance's members moved at once, so a refresh fell
    between the two. All alliances refresh together: take the fewest times that explain every pair."""
    times = []
    for before, t in sorted(checked, key=lambda c: c[1]):
        if not times or times[-1] <= before:
            times.append(t)
    return times


def record_pvp(now):
    """{since: {alliance: first check}, names: {player: name}, days: {day: [[player, alliance, ships, damage]]},
    updates: [{after, end, rows}]}: the last few days again, one entry for each time stfc.pro refreshed these totals."""
    first, points, names, since, checked = str((parse_time(now) - timedelta(days=PVP_DAYS)).astimezone(DAY_ZONE).date()), {}, {}, {}, []
    for a in load(ALLIANCES, {}):
        base = DATA if int(a) == ALLIANCE_ID else folder(int(a))
        history, state = load(base / "history.json", None), load(base / "state.json", None)
        if not history or not history["times"] or not state:
            continue
        since[a] = history["times"][0]
        moved = {}  # how many members' hostiles or damage rose at each check: they refresh with ships destroyed, and more often move
        for stats in history["members"].values():
            for n in {n for k in ("hostiles_destroyed", "player_damage") for n, _ in stats.get(k, [])[1:]}:
                moved[n] = moved.get(n, 0) + 1
        checked += [(history["times"][n - 1], history["times"][n]) for n, count in moved.items()
                    if n and count >= 3 and parse_time(now) - parse_time(history["times"][n]) <= PVP_RECENT]
        for i, m in state["members"].items():
            names[i] = m["name"]
        for i, stats in history["members"].items():
            for k in ("ships_destroyed", "player_damage"):
                for n, v in stats.get(k, []):
                    if v is not None:
                        points.setdefault((i, k), {}).setdefault(history["times"][n], (v, int(a)))
    days, recent = {}, []
    for (i, k), found in points.items():  # one line per player, even if they changed alliance
        for t, amount in rises([(t, found[t][0]) for t in sorted(found)]):
            day = str(parse_time(t).astimezone(DAY_ZONE).date())
            if day >= first:
                row = days.setdefault(day, {}).setdefault(i, [i, found[t][1], 0, 0])
                row[2 if k == "ships_destroyed" else 3] += int(amount)
            if parse_time(now) - parse_time(t) <= PVP_RECENT:
                recent.append((t, i, found[t][1], 2 if k == "ships_destroyed" else 3, int(amount)))
    # A fight belongs to the last update at or before the check that showed it, however late that check was.
    rounds = update_times(checked)
    updates = [{"after": rounds[n - 1] if n else None, "end": t, "rows": {}} for n, t in enumerate(rounds)]
    for t, i, a, column, amount in recent:
        n = sum(r <= t for r in rounds) - 1
        if n >= 0:
            updates[n]["rows"].setdefault(i, [i, a, 0, 0])[column] += amount
    updates = [{**u, "rows": list(u["rows"].values())} for u in updates]
    kept = {r for day in days.values() for r in day}
    past = {f: p.get("name") for f, p in load(FORMER, {"players": {}})["players"].items()} | {m["player"]: m["name"] for m in load(MOVES, {}).get("moves", [])}
    result = {"since": since, "names": {i: names.get(i) or past.get(i) or "Unknown" for i in sorted(kept)}, "days": {d: list(days[d].values()) for d in sorted(days)}, "updates": updates}
    save(PVP, result, compact=True)
    return result


def record_moves(now, index):
    """Compare where everyone is now with where they were, across all the alliances we read.

    `places` is each player's last known alliance: 0 for none, null while we are finding out. In a
    move, `from` is null when we hadn't seen them in any alliance on the server.
    """
    first_time, everyone = not MOVES.exists(), [ALLIANCE_ID, *(int(i) for i in index if int(i) != ALLIANCE_ID)]
    log = load(MOVES, {"alliances": {}, "places": {}, "moves": []})
    log.setdefault("since", min((a["tracking_since"] for i, a in index.items() if int(i) != ALLIANCE_ID and "tracking_since" in a), default=now))
    places, moves, started = log["places"], log["moves"], set(log.setdefault("started", []))
    if first_time:  # people who left us before this log began
        for i, f in load(FORMER, {"players": {}})["players"].items():
            if f["status"] != "returned":
                places[i] = None
                moves.append({"time": f["left"], "player": i, "name": f["name"], "level": f["left_level"], "power": f["left_power"],
                              "from": ALLIANCE_ID, "to": None, "status": "waiting"})
    seen, unsure = {}, set()
    for a in everyone:
        state = load(STATE if a == ALLIANCE_ID else folder(a) / "state.json", None)
        if not state:
            continue
        log["alliances"][str(a)] = {k: state["alliance"][k] for k in ("tag", "name", "server")}
        for i, m in state["members"].items():
            if "missing_at" in m:
                unsure.add(i)
            else:
                seen.setdefault(i, []).append((m["joined"], places.get(i) == a, a, m))
    waiting = {m["player"]: m for m in moves if m.get("status")}
    moved, (small, small_names) = {m["player"]: m["time"] for m in moves}, small_places()
    for i, options in seen.items():
        # Two pages can both list someone while one is behind: the newer joining date wins, or where they were.
        _, _, a, m = max(options, key=lambda o: o[:2])
        if i in places and places[i] == a:
            continue
        if i in waiting:
            finish(waiting[i], a, now)
        elif i in places or a in started:
            before = places.get(i)
            # A smaller alliance they were seen in since their last move is where they came from.
            if before not in everyone and i in small and small[i][0] != a and small[i][1] > moved.get(i, ""):
                before = small[i][0]
                log["alliances"].setdefault(str(before), small_names[str(before)])
            moves.append({"time": now, "player": i, "name": m["name"], "level": m["level"], "power": m["power"], "from": before, "to": a})
        places[i] = a
    ours, latest = set(everyone), {m["player"]: m["time"] for m in moves}
    for i, a in list(places.items()):
        if a in ours and i not in seen and i not in unsure:
            m = last_seen(i, a)
            if not m or m["time"] <= latest.get(i, ""):  # their own page got there before the alliance's list
                continue
            places[i] = None
            moves.append({"time": now, "player": i, "name": m.get("name", ""), "level": m.get("level"), "power": m.get("power"),
                          "from": a, "to": None, "status": "waiting"})
    log["started"] = sorted({a for options in seen.values() for _, _, a, _ in options} | started)
    return log


def last_seen(player_id, alliance_id):
    events = load(EVENTS if alliance_id == ALLIANCE_ID else folder(alliance_id) / "events.json", [])
    return next((e for e in reversed(events) if e["id"] == player_id and e["type"] == "left"), {})


def finish(move, alliance_id, now):
    move["to"] = alliance_id
    if alliance_id:
        move["arrived"] = now
        move.pop("end", None)
    move.pop("status", None), move.pop("checked_at", None)


def follow_moves(log, now, get=None):
    """Look up people who left and haven't turned up in an alliance we read.

    `status` says a move is still open; `to` stays null with an `end` when we never found out.
    An open move also has an `end` for what stfc.pro says so far: `none` for no alliance, `unlisted` for no page.
    `none_at` is when we first saw them without an alliance and `arrived` when we saw them in the next one. Both
    stay for good, so time spent between alliances isn't lost once they join one.
    """
    places, former = log["places"], load(FORMER, {"players": {}})["players"]
    due = [m for m in log["moves"] if m.get("status") and (not m.get("checked_at") or parse_time(now) - parse_time(m["checked_at"]) > MOVE_EVERY)]
    looked = 0
    for m in sorted(due, key=lambda m: m.get("checked_at", "")):
        i, f = m["player"], former.get(m["player"])
        if f and f["status"] == "returned":
            f = None
        if not f:
            if looked == MOVE_LIMIT:
                break
            if looked:
                time.sleep(LOOKUP_PAUSE)
            looked += 1
            f = {"name": m["name"], "status": "waiting", "alliance": None, "moves": []}
            try:
                page = (get or fetch)(PLAYER_URL + i)
                page = None if "Player Not Found" in page and '\\"playerid\\":' + i not in page else page
            except NotFound:
                page = None
            update_former(f, page, i, now, came_from=m["from"])
        m["checked_at"] = now
        if f["status"] == "none":
            m.setdefault("none_at", now)
        if f["status"] == "alliance":
            a = f["alliance"]
            log["alliances"].setdefault(str(a["id"]), {k: a[k] for k in ("tag", "name", "server")})
            finish(m, a["id"], now)
            places[i] = a["id"]
        elif parse_time(now) - parse_time(m["time"]) > SETTLED_AFTER:
            finish(m, 0 if f["status"] == "none" else None, now)
            places[i] = m["to"]
            m.pop("end", None)
            if m["to"] is None:
                m["end"] = "unlisted" if f["status"] == "unlisted" else "unknown"
        elif f["status"] in ("none", "unlisted"):
            m["end"] = f["status"]
        else:
            m.pop("end", None)


def rank_change(e):
    if e["from"] in RANKS and e["to"] in RANKS:
        verb = "promoted" if RANKS.index(e["to"]) > RANKS.index(e["from"]) else "demoted"
    else:
        verb = "moved"
    return f"{verb} from {e['from']} to {e['to']}"


def discord_messages(events, link=""):
    def clean(name):
        return re.sub(r"([\\*_~`|>\[\]()#<:@-])", r"\\\1", name)

    lines = []
    for kind in ("joined", "left", "rank", "level", "name"):
        for e in (e for e in events if e["type"] == kind):
            name = f"**{clean(e['name'])}**"
            lines.append({"joined": f"🟢 {name} {'rejoined' if e.get('returning') else 'joined'} (ops {e['level']})",
                          "left": f"🔴 {name} left (ops {e['level']})",
                          "rank": f"🎖️ {name} {rank_change(e)}" if kind == "rank" else "",
                          "name": f"✏️ {clean(str(e.get('from')))} is now {name}",
                          "level": f"🔷 {name} ops {e.get('from')} → {e['level']}"}[kind])
    if lines and link:
        lines.append(f"<{link}>")
    messages, current = [], ""
    for line in lines:  # Discord's limit is 2000 characters
        if current and len(current) + len(line) + 1 > 1900:
            messages.append(current)
            current = ""
        current += ("\n" if current else "") + line
    return messages + ([current] if current else [])


def post_discord(webhook, content):
    body = json.dumps({"content": content, "allowed_mentions": {"parse": []}}).encode()
    try:
        request = urllib.request.Request(webhook.strip(), data=body, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": USER_AGENT})
    except ValueError:
        raise CheckError("The DISCORD_WEBHOOK_URL secret isn't a valid address.") from None
    for attempt in range(3):
        try:
            urllib.request.urlopen(request, timeout=30).close()
            return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(min(float(e.headers.get("Retry-After") or 2), 60))
                continue
            if e.code >= 500 and attempt < 2:
                time.sleep(RETRY_WAIT * (attempt + 1))
                continue
            if e.code >= 500:
                raise CheckError(f"Discord is having problems (HTTP {e.code}); this alert was not sent.") from None
            # Never print the webhook URL: anyone holding it can post.
            raise CheckError(f"Discord answered HTTP {e.code}. Check the DISCORD_WEBHOOK_URL secret.") from None
        except http.client.InvalidURL:
            raise CheckError("The DISCORD_WEBHOOK_URL secret isn't a valid address.") from None
        except (OSError, http.client.HTTPException) as e:
            if attempt == 2:
                raise CheckError(f"Could not reach Discord ({type(e).__name__}); this alert was not sent.") from None
            time.sleep(RETRY_WAIT * (attempt + 1))


# ---- The project's own workings, for site/operations.html ----
RUNS, THIS_JOB = DATA / "runs.json", DATA / "job.json"  # the second is git-ignored: what one job has read so far
PURPOSES = ("alliances", "players", "server lists", "other servers")
KEEP_RUNS = timedelta(days=365)  # days are kept for good
# Data files each tab downloads when it opens. The page checks compare this with what really happens.
ALWAYS = ("alliances", "status", "smaller", "us_ops", "state", "servers", "server_history")
TABS = {"Alliances": (*ALWAYS, "events", "former", "history", "past_power"),
        "Server 63": (*ALWAYS, "overview", "balance", "pvp", "ops", "changes", "moves", "joined"), "Servers": ALWAYS}
VISITS, COUNTER = DATA / "visits.json", "https://stfc-s63.goatcounter.com/counter/"  # needs "Allow adding visitor counts" in GoatCounter's settings
COUNTED = {"Alliances": "/alliance", "Server 63": "/our-server", "Servers": "/servers"}  # as countVisit in index.html names them
GOATCOUNTER, DETAIL_DAYS = "https://stfc-s63.goatcounter.com/api/v0/", 28  # needs a key that can read statistics
VISITS_SINCE, SETTLED = date(2026, 12, 27), timedelta(hours=5)  # GoatCounter's answers can be four hours old
# Past these, something is wrong or needs a decision. Well above normal, so that an email means something.
LIMITS = {"pages": 900, "errors": 5, "main": 10 * 60, "others": 16 * 60, "saved": 500_000_000, "grown": 20_000_000, "download": 1_000_000}


def note_reads(now):
    """Add this command's reads to the job's. Each step is a process of its own, so they meet in a file."""
    job = load(THIS_JOB, {"at": now, "reads": {}})
    job["reads"] = dict(Counter(job["reads"]) + READS)
    save(THIS_JOB, job, compact=True)


def record_run(now, name):
    """Add this job to the log, and to its day's totals. A job that found nothing to do is left out, except the main one."""
    log, job = load(RUNS, {"since": now, "runs": [], "days": {}}), load(THIS_JOB, {"at": now, "reads": {}})
    THIS_JOB.unlink(missing_ok=True)
    reads, day = job["reads"], log["days"].setdefault(str(parse_time(now).astimezone(DAY_ZONE).date()), {"runs": 0, "pages": {}, "refused": 0, "errors": 0})
    if name == "main" or reads:
        pages = {p: reads[p] for p in PURPOSES if reads.get(p)}
        found = sum(e[0] >= job["at"] for e in load(CHANGES, [])) + sum(m["time"] >= job["at"] for m in load(MOVES, {}).get("moves", [])) if pages.get("alliances") else None
        log["runs"].append({"at": job["at"], "job": name, "why": os.environ.get("GITHUB_EVENT_NAME", ""), "found": found, "seconds": round((parse_time(now) - parse_time(job["at"])).total_seconds()),
                            "pages": pages, "refused": reads.get("refused", 0), "errors": reads.get("errors", 0)})
        day["runs"] += name == "main"
        day["pages"] = {p: n for p in PURPOSES if (n := day["pages"].get(p, 0) + pages.get(p, 0))}
        for k in ("refused", "errors"):
            day[k] += reads.get(k, 0)
    log["runs"] = [r for r in log["runs"] if parse_time(now) - parse_time(r["at"]) <= KEEP_RUNS]
    if name == "main":
        files = {p: p.stat().st_size for p in DATA.rglob("*.json") if p != RUNS}
        packed = lambda f: len(gzip.compress((DATA / f"{f}.json").read_bytes())) if (DATA / f"{f}.json").exists() else 0
        day["saved"], day["other_servers"] = sum(files.values()), sum(n for p, n in files.items() if US in p.parents)
        day["download"] = {tab: sum(map(packed, names)) for tab, names in TABS.items()}
    log["limits"], log["problems"] = LIMITS, strain(log, now)
    log["read"] = {k: [at, round(OVERDUE[k] / timedelta(hours=1))] for k, at in last_read(log).items() if at}
    save(RUNS, log, compact=True)
    return log


def strain(log, now):
    """What is past its limit. Looks at everything since the main job before last, so each problem is reported once or twice, not for days."""
    found, runs, days = [], log.get("runs", []), log.get("days", {})
    mains = [r["at"] for r in runs if r["job"] == "main"]
    recent = [r for r in runs if len(mains) < 2 or r["at"] > mains[-2]]
    pages = sum(sum(r["pages"].values()) for r in runs if parse_time(now) - parse_time(r["at"]) <= timedelta(days=1))
    if pages > LIMITS["pages"]:
        found.append(f"{pages} pages were read from stfc.pro in 24 hours; the limit is {LIMITS['pages']}")
    if refused := sum(r["refused"] for r in recent):
        found.append(f"stfc.pro refused {refused} time{'s' * (refused > 1)}")
    if (errors := sum(r["errors"] for r in recent)) >= LIMITS["errors"]:
        found.append(f"{errors} tries to reach stfc.pro failed")
    for r in recent:
        if r["seconds"] > LIMITS[r["job"]]:
            found.append(f"the {r['job']} job that began at {r['at']} took {r['seconds'] // 60} minutes; the limit is {LIMITS[r['job']] // 60}")
    sized = [d for d in sorted(days) if "saved" in days[d]]
    if sized:
        now_, before = days[sized[-1]], days[sized[-2]] if len(sized) > 1 else None
        if now_["saved"] > LIMITS["saved"]:
            found.append(f"the saved data is {now_['saved'] / 1e6:.0f} MB; the limit is {LIMITS['saved'] / 1e6:.0f}")
        if before and now_["saved"] - before["saved"] > LIMITS["grown"]:
            found.append(f"the saved data grew by {(now_['saved'] - before['saved']) / 1e6:.0f} MB since {sized[-2]}")
        found += [f"opening {tab} downloads {n / 1e6:.1f} MB of data; the limit is {LIMITS['download'] / 1e6:.0f}" for tab, n in now_["download"].items() if n > LIMITS["download"]]
    return found


# How long each kind of data can go unread before something must be wrong. GitHub skips many runs, so
# each allows for several missed turns.
OVERDUE = {"alliances": timedelta(days=1), "one alliance": timedelta(days=2), "small alliances": timedelta(days=3),
           "servers": timedelta(days=2), "other servers": timedelta(days=3)}


def count_visits(path, start, end=None):
    """Visits to one tab from the start of a UTC day, through the first hour of the last one."""
    request = urllib.request.Request(f"{COUNTER}{quote(path, safe='')}.json?start={start}" + (f"&end={end}" if end else ""), headers={"User-Agent": USER_AGENT})
    time.sleep(1)
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return int(re.sub(r"\D", "", json.load(r)["count"]))
    except urllib.error.HTTPError as e:
        if e.code == 404:  # nobody yet
            return 0
        raise CheckError(f"GoatCounter answered HTTP {e.code}") from None
    except (OSError, ValueError, KeyError) as e:
        raise CheckError(f"GoatCounter's counts couldn't be read ({type(e).__name__})") from None


def record_visits(now):
    """Visits to each tab, by UTC day. A finished day is read once more after its count has settled, then kept."""
    log = load(VISITS, {"read_at": "", "settled": "", "days": {}})
    if log["read_at"] and parse_time(now) - parse_time(log["read_at"]) < timedelta(hours=3):
        return log
    today, day = parse_time(now).date(), max(VISITS_SINCE, date.fromisoformat(log["settled"]) + timedelta(days=1)) if log["settled"] else VISITS_SINCE
    while day <= today:
        after = day + timedelta(days=1)
        if day == today:
            log["days"][str(day)] = {tab: count_visits(path, day) for tab, path in COUNTED.items()}
        else:  # an end date counts that day's first hour too, so take it off again
            log["days"][str(day)] = {tab: max(0, count_visits(path, day, after) - count_visits(path, after, after)) for tab, path in COUNTED.items()}
            if parse_time(now) - datetime.combine(after, datetime.min.time(), timezone.utc) >= SETTLED:
                log["settled"] = str(day)
        day = after
    log["read_at"] = now
    save(VISITS, log, compact=True)
    return log


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key is for GoatCounter alone, so it never follows a redirect somewhere else."""
    def redirect_request(self, *args):
        return None


def ask_goatcounter(what, key):
    request = urllib.request.Request(GOATCOUNTER + what, headers={"User-Agent": USER_AGENT, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    time.sleep(1)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise CheckError(f"GoatCounter answered HTTP {e.code} to {what.split('?')[0]}") from None
    except (OSError, ValueError) as e:  # the kind of error only, because its text could hold the key
        raise CheckError(f"GoatCounter's details couldn't be read ({type(e).__name__})") from None


def find_offset(local, days):
    """How far the account's time zone is from UTC. GoatCounter gives hours in that zone without naming it, so this
    finds the one where the hours add up to the visits already counted for each finished UTC day."""
    def wrong(offset):
        found = {d: [0] * len(n) for d, n in days.items()}
        for at, tab, n in local:
            if (day := f"{at - timedelta(hours=offset):%Y-%m-%d}") in found:
                found[day][tab] += n
        return sum(abs(a - b) for d in days for a, b in zip(days[d], found[d]))
    best, second = sorted((wrong(h), abs(h), h) for h in range(-12, 15))[:2]
    if best[0] == second[0] or best[0] > sum(map(sum, days.values())) / 20:
        raise CheckError("GoatCounter's hours don't match its days, so their time zone isn't known")
    return timedelta(hours=best[2])


def record_visit_details(now, key):
    """Visits to each tab by hour, and over four weeks the sizes of screen and the number of page errors."""
    log = load(VISITS, {"read_at": "", "settled": "", "days": {}})
    old = log.get("detail") or {"read_at": "", "hours": {}}
    if old["read_at"] and parse_time(now) - parse_time(old["read_at"]) < timedelta(hours=3):
        return old
    today, tabs = parse_time(now).date(), list(COUNTED.values())
    since = max(VISITS_SINCE, today - timedelta(days=DETAIL_DAYS - 1))
    fresh = min(since, parse_time(old["read_at"]).date() - timedelta(days=1)) if old["read_at"] else VISITS_SINCE  # earlier hours stay as they are
    fresh = max(VISITS_SINCE, fresh)
    try:
        hits, local, errors = ask_goatcounter(f"stats/hits?start={fresh}&limit=100", key)["hits"], [], 0
        for hit in hits:
            if hit["event"] and hit["path"].startswith("error: ") and "ResizeObserver loop" not in hit["path"]:  # that one is harmless
                errors += sum(day["daily"] for day in hit["stats"] if day["day"] >= str(since))
            elif hit["path"] in tabs:
                local += [(datetime.fromisoformat(day["day"]) + timedelta(hours=hour), tabs.index(hit["path"]), n) for day in hit["stats"] for hour, n in enumerate(day["hourly"]) if n]
        offset = find_offset(local, {d: list(n.values()) for d, n in log["days"].items() if str(fresh) <= d <= log["settled"]})
        hours = {h: n for h, n in old["hours"].items() if h < str(fresh)}
        for at, tab, n in local:
            hours.setdefault(f"{at - offset:%Y-%m-%dT%H}", [0] * len(tabs))[tab] += n
        by_size = {s["id"]: s["count"] for s in ask_goatcounter(f"stats/sizes?start={since}&path_by_name=true&include_paths={quote(','.join(tabs), safe='')}", key)["stats"]}
        detail = {"read_at": now, "since": str(since), "errors": errors,
                  "sizes": {"phone": by_size["phone"], "tablet": by_size["tablet"], "computer": by_size["desktop"] + by_size["desktophd"], "unknown": by_size["unknown"]},
                  "tabs": list(COUNTED), "hours": dict(sorted(hours.items()))}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise CheckError(f"GoatCounter's details weren't as expected ({type(e).__name__})") from None
    log["detail"] = detail
    save(VISITS, log, compact=True)
    return detail


def last_read(log):
    """When each kind of data was last read, for the operations page."""
    read = {i: a["checked_at"] for i, a in load(ALLIANCES, {}).items() if a.get("members") and a.get("checked_at")}
    return {"alliances": read.get(str(ALLIANCE_ID), ""), "one alliance": min((at for i, at in read.items() if int(i) != ALLIANCE_ID), default=""),
            "small alliances": max((a["checked_at"] for a in load(SMALLER, {}).get("alliances", {}).values()), default=""),
            "servers": load(SERVERS, {}).get("fetched_at", ""), "other servers": max((r["at"] for r in log["runs"] if r["pages"].get("other servers")), default="")}


def health(now):
    """What has stopped being read. Each step can fail without failing the run, so something has to notice."""
    def late(at, kind):
        return bool(at) and parse_time(now) - parse_time(at) > OVERDUE[kind]
    found, read = [], {i: a for i, a in load(ALLIANCES, {}).items() if a.get("members") and a.get("checked_at")}
    others = [a for i, a in read.items() if int(i) != ALLIANCE_ID]
    ours, newest = read.get(str(ALLIANCE_ID), {}).get("checked_at"), max((a["checked_at"] for a in others), default="")
    if late(ours, "alliances"):
        found.append(f"our roster was last read at {ours}")
    if late(newest, "alliances"):
        found.append(f"the other alliances were last read at {newest}")
    else:
        found += [f"{a['tag']} was last read at {a['checked_at']}" for a in others if late(a["checked_at"], "one alliance")]
    small = max((a["checked_at"] for a in load(SMALLER, {}).get("alliances", {}).values()), default="")
    if late(small, "small alliances"):
        found.append(f"the small alliances were last read at {small}")
    servers = load(SERVERS, {}).get("fetched_at")
    if late(servers, "servers"):
        found.append(f"the list of servers was last read at {servers}")
    day = max((p.stem for p in (US / "days").glob("*.json")), default="")
    if day and late(day + "T00:00:00Z", "other servers"):
        found.append(f"the other servers' alliances were last read on {day}")
    return found


def main(command):
    if command == "check":
        now, big_drop = iso(datetime.now(timezone.utc)), os.environ.get("ALLOW_BIG_DROP") == "true"
        recent = None if big_drop else last_check(now)
        if recent:
            save(STATUS, {"checked_at": recent})  # the page and the later steps go by the real check
            save(PENDING, [])
            print(f"Our roster was read at {recent}, less than two hours ago; not asking again.")
            return
        state, events = record(fetch(), now, big_drop)
        print(f"{len(state['members'])} members, {len(events)} change(s), site data as of {state['data_as_of']}")
        for e in events:
            print(" ", e["type"], e["name"], e.get("from", ""), e["level"])
        return
    if command == "servers":
        now = iso(datetime.now(timezone.utc))
        if not servers_due(now):
            print("Server data is less than a day old; nothing to do.")
            return
        print(f"{len(record_servers(fetch(SERVERS_URL), now)['servers'])} servers saved")
        return
    if command == "former":
        former, looked_up = record_former(iso(datetime.now(timezone.utc)))
        print(f"{len(former['players'])} former member(s), {looked_up} looked up")
        for f in former["players"].values():
            print(" ", f["name"], f["status"], (f["alliance"] or {}).get("tag", ""))
        return
    if command == "past":
        print(f"{record_past(iso(datetime.now(timezone.utc)))} member(s) looked up for earlier max power")
        return
    if command == "alliances":
        index, log, problems = record_alliances(iso(datetime.now(timezone.utc)))
        for a in index.values():
            print(f"  {a.get('tag')}: {a.get('members')} members, data as of {a.get('data_as_of')}" + (", list in doubt" if "doubt_since" in a else ""))
        print(f"{len(log['places'])} players, {len(log['moves'])} move(s), {sum('status' in m for m in log['moves'])} being followed")
        if problems:
            raise CheckError("; ".join(problems))
        return
    if command == "us":
        done, problems = record_us(iso(datetime.now(timezone.utc)))
        print(f"{len(done)} servers read: {', '.join(done) or 'none'}", *problems, sep="\n")
        if problems and not done:
            raise CheckError("no server could be read")
        if not problems:  # after any trouble, leave stfc.pro alone until next time
            done, problems = record_us_ops(iso(datetime.now(timezone.utc)))
            print(f"{len(done)} servers counted by ops level: {', '.join(done) or 'none'}", *problems, sep="\n")
        return
    if command == "log":
        log = record_run(iso(datetime.now(timezone.utc)), "others" if os.environ.get("GITHUB_JOB") == "others" else "main")
        print(f"{len(log['runs'])} jobs in the log", *log["problems"], sep="\n")
        return
    if command == "visits":
        days = record_visits(iso(datetime.now(timezone.utc)))["days"]
        print(f"{sum(sum(d.values()) for d in days.values())} visits to the tabs in {len(days)} days")
        key = os.environ.get("GOATCOUNTER_TOKEN", "").strip()
        if key:  # without one, only the counts above are read
            detail = record_visit_details(iso(datetime.now(timezone.utc)), key)
            print(f"since {detail['since']}: {sum(sum(n) for n in detail['hours'].values())} visits by hour in all, {sum(detail['sizes'].values())} by screen size, {detail['errors']} page errors")
        else:
            print("no GoatCounter key, so no details")
        return
    if command == "health":
        now = iso(datetime.now(timezone.utc))
        overdue, past_limit = health(now), strain(load(RUNS, {}), now)
        for title, found in (("Data is overdue", overdue), ("Past a limit", past_limit)):
            for f in found:
                print(f"::error title={title}::{f}")
        if overdue or past_limit:
            raise CheckError("; ".join(overdue + past_limit))
        print("Everything has been read recently, and nothing is past its limit.")
        return
    if command == "overview":
        now = iso(datetime.now(timezone.utc))
        everyone = record_overview(now)
        record_ops(now, everyone)
        record_changes(now)
        print(f"{len(everyone)} players across the alliances we follow, {len(record_pvp(now)['names'])} seen in PvP")
        return
    webhook = os.environ.get("DISCORD_WEBHOOK_URL")
    if command == "notify":
        if not webhook:
            print("No DISCORD_WEBHOOK_URL secret set; skipping Discord.")
            return
        for message in discord_messages(load(PENDING, []), os.environ.get("DASHBOARD_URL", "")):
            post_discord(webhook, message)
    elif command == "test-discord":
        if not webhook:
            raise CheckError("Set the DISCORD_WEBHOOK_URL secret first.")
        post_discord(webhook, "Roster tracker is connected. Joins, departures, and changes of rank, ops level or name will appear here.")
    else:
        raise CheckError(__doc__)


if __name__ == "__main__":
    try:
        PURPOSE, started = sys.argv[1] if len(sys.argv) > 1 else "", iso(datetime.now(timezone.utc))
        main(PURPOSE)
    except CheckError as e:
        sys.exit(f"error: {e}")
    finally:
        if READS or PURPOSE == "check":  # the first step, which is when the job's clock starts
            note_reads(started)
