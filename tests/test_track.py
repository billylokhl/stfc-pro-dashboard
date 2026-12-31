import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import track  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def player(i, name=None, level=50, seen="2026-01-02T12:00:00Z", total=10, alliance=track.ALLIANCE_ID):
    return {"playerid": i, "owner": name or f"P{i}", "level": level, "rankdesc": "Agent", "allianceid": alliance,
            "tag": "ØØ", "name": "Test", "ajoined": "2025-05-05T01:00:00", "server": 1, "power": 5,
            "alliance_totalplayers": total, "lastmodified": seen}


def page(players):
    """Mimic the site: JSON in script chunks, cut at arbitrary points."""
    text = '5:["$","div",null,' + json.dumps({"rows": players}, ensure_ascii=False, separators=(",", ":")) + "]"
    parts = [text[i:i + 97] for i in range(0, len(text), 97)]
    return "".join(f"<script>self.__next_f.push([1,{json.dumps(p, ensure_ascii=False)}])</script>" for p in parts)


def page_of(key, items):
    return f"<script>self.__next_f.push([1,{json.dumps(json.dumps({'rows': items}, separators=(',', ':')))}])</script>"


class Tracker(unittest.TestCase):
    def setUp(self):
        # This deletes everything in the data folder. If something loaded the tracker before DATA_DIR was set, that is the real history.
        if track.DATA != Path(os.environ["DATA_DIR"]) or track.DATA == ROOT / "data":
            raise SystemExit("These tests were about to delete the real data folder. Nothing was touched.")
        for f in track.DATA.rglob("*.json"):
            f.unlink()

    def test_parses_awkward_names_and_ignores_other_alliances(self):
        got = track.parse_players(page([player(1, 'a"b\\c}{'), player(2, "ßlyana"), player(3, alliance=9)]), track.ALLIANCE_ID)
        self.assertEqual({k: v["owner"] for k, v in got.items()}, {"1": 'a"b\\c}{', "2": "ßlyana"})

    def test_first_run_is_a_silent_baseline_then_changes_are_found(self):
        _, ev = track.record(page([player(i) for i in range(10)]), "t1")
        self.assertEqual(ev, [])
        after = [player(i) for i in range(1, 10)] + [player(99, "New")]
        after[0]["level"], after[1]["owner"] = 51, "Renamed"
        _, ev = track.record(page(after), "t2")
        self.assertEqual({(e["type"], e["id"]) for e in ev}, {("joined", "99"), ("level", "1"), ("name", "2")})
        self.assertEqual(next(e for e in ev if e["type"] == "level")["from"], 50)
        _, ev = track.record(page(after), "t3")
        self.assertEqual(ev, [])
        self.assertEqual(len(track.load(track.EVENTS, [])), 3)
        self.assertEqual(track.load(track.STATE, {})["tracking_since"], "t1")

    def test_our_page_is_not_read_twice_in_two_hours(self):
        def run(at, big_drop="false"):  # a run in Actions starts without the files that aren't committed
            for f in (track.STATUS, track.PENDING):
                f.unlink(missing_ok=True)
            with patch.object(track, "datetime", wraps=datetime) as clock, patch.object(track, "fetch", return_value=page([player(i) for i in range(10)])) as fetch, \
                    patch.dict(os.environ, ALLOW_BIG_DROP=big_drop), patch("builtins.print"):
                clock.now.return_value = datetime.fromisoformat(at + "+00:00")
                track.main("check")
            track.save(track.DIRECTORY, {"checked_at": "2099-01-01T00:00:00Z", "alliances": {}})
            with patch.object(track, "followed", return_value=[]):
                track.record_alliances(at + "Z", get=lambda url: self.fail(url))
            return fetch.call_count, track.load(track.STATUS, {})["checked_at"], track.load(track.PENDING, None), track.load(track.ALLIANCES, {})[str(track.ALLIANCE_ID)]["checked_at"]
        first, later = "2026-01-02T12:00:00Z", "2026-01-02T14:00:00Z"
        self.assertEqual(run("2026-01-02T12:00:00"), (1, first, [], first))
        self.assertEqual(run("2026-01-02T12:20:00"), (0, first, [], first))
        self.assertEqual(run("2026-01-02T13:50:00"), (0, first, [], first))  # skipping doesn't restart the clock
        self.assertEqual(run("2026-01-02T14:00:00"), (1, later, [], later))
        self.assertEqual(run("2026-01-02T14:05:00", "true")[0], 1)  # accepting a drop always reads

    def test_bad_pages_never_touch_saved_data(self):
        track.record(page([player(i) for i in range(10)]), "t1")
        saved = track.STATE.read_text("utf-8")
        for html in ("<html>Just a moment...</html>",
                     page([player(i) for i in range(5)]),
                     page([player(i, total=5) for i in range(5)])):
            with self.assertRaises(track.CheckError):
                track.record(html, "t2")
        self.assertEqual(track.STATE.read_text("utf-8"), saved)
        _, ev = track.record(page([player(i, total=5) for i in range(5)]), "t2", allow_big_drop=True)
        self.assertEqual([e["type"] for e in ev], ["left"] * 5)

    def later(self, players, hours):
        return page([{**p, "lastmodified": f"2026-01-02T{12 + hours}:00:00Z"} for p in players])

    def test_departure_needs_a_later_refresh_to_agree(self):
        everyone = [player(i) for i in range(20)]
        track.record(self.later(everyone, 0), "t1")
        for t in ("t2", "t3", "t4"):  # the same page, read hourly
            state, ev = track.record(self.later(everyone[1:], 3), t)
            self.assertEqual(ev, [])
            self.assertIn("missing_at", state["members"]["0"])
        state, ev = track.record(self.later(everyone[1:], 6), "t5")
        self.assertEqual([(e["type"], e["id"], e["time"]) for e in ev], [("left", "0", "t5")])
        self.assertNotIn("0", state["members"])
        self.assertEqual(track.record(self.later(everyone[1:], 9), "t6")[1], [])

    def test_a_glitch_leaves_no_trace_but_keeps_a_level_up(self):
        everyone = [player(i) for i in range(20)]
        track.record(self.later(everyone, 0), "t1")
        broken = [dict(p) for p in everyone[2:]]
        broken[0]["level"], broken[1]["owner"], broken[2]["level"] = None, None, "50"
        self.assertEqual(track.record(self.later([everyone[1]] + broken, 3), "t2")[1], [])
        everyone[0]["level"] = 51
        state, ev = track.record(self.later(everyone, 6), "t3")
        self.assertEqual([(e["type"], e["id"], e["from"], e["level"]) for e in ev], [("level", "0", 50, 51)])
        self.assertFalse(any("missing_at" in m for m in state["members"].values()))

    def test_duplicates_use_the_newest_record(self):
        old, new = player(1, level=49, seen="2026-01-02T09:00:00Z"), player(1)
        for rows in ([old, new], [new, old]):
            self.assertEqual(track.parse_players(page(rows), track.ALLIANCE_ID)["1"]["level"], 50)

    def test_bad_stats_become_blank(self):
        self.assertIsNone(track.build_state({"1": {**player(1, total=1), "kdr": "$undefined"}})["members"]["1"]["stats"]["kd"])

    def test_accepting_a_drop_ignores_the_sites_old_total(self):
        track.record(page([player(i, total=20) for i in range(20)]), "t1")
        _, ev = track.record(page([player(i, total=20) for i in range(12)]), "t2", allow_big_drop=True)
        self.assertEqual(len(ev), 8)

    def test_discord_is_retried_and_never_leaks_the_address(self):
        hits = []

        class Flaky(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                hits.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(503 if len(hits) < 3 else 204)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Flaky)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        os.environ["no_proxy"], track.RETRY_WAIT = "127.0.0.1", 0
        track.post_discord(f"http://127.0.0.1:{server.server_port}/hook", "hi")
        server.shutdown()
        server.server_close()
        self.assertEqual(len(hits), 3)
        for bad in ("not-a-url", "https://127.0.0.1/api/SECR ET", f"http://127.0.0.1:{server.server_port}/SECRET"):
            with self.assertRaises(track.CheckError) as caught:
                track.post_discord(bad, "hi")
            self.assertNotIn("SECR", str(caught.exception))

    def test_flags_records_missed_by_latest_refresh(self):
        rows = [player(i) for i in range(9)] + [player(9, seen="2026-01-02T07:00:00Z")]
        state, _ = track.record(page(rows), "t1")
        self.assertEqual([i for i, m in state["members"].items() if m["stale"]], ["9"])

    def test_stats_are_saved_and_do_not_count_as_changes(self):
        rows = [player(i) for i in range(10)]
        rows[0].update(kdr=3.35, arr=0)
        state, _ = track.record(page(rows), "t1")
        stats = state["members"]["0"]["stats"]
        self.assertEqual((stats["kd"], stats["arena"], stats["mined"]), (3.35, 0, None))
        rows[0]["kdr"] = 4
        _, ev = track.record(page(rows), "t2")
        self.assertEqual(ev, [])

    def test_servers_keep_one_snapshot_a_day(self):
        def html(players, day, n=5, region="US"):
            rows = [{"serverid": i, "name": f"S{i}", "region": region, "players": players, "avglevel": 40.5, "maxlevel": 70,
                     "totalpower": 9, "incwins": 1, "incloss": 2, "created": "2020-01-01T00:00:00",
                     "lastmodified": f"2026-01-0{day}T05:00:00Z"} for i in range(1, n + 1)]
            return page(rows + [{**rows[0], "serverid": 99, "region": "EU"}])
        self.assertTrue(track.servers_due("2026-01-01T06:00:00Z"))
        track.record_servers(html(10, 1), "2026-01-01T06:00:00Z")
        self.assertFalse(track.servers_due("2026-01-01T09:00:00Z"))
        track.record_servers(html(11, 1), "2026-01-01T20:00:00Z")
        track.record_servers(html(12, 2), "2026-01-02T20:00:00Z")
        history = track.load(track.SERVER_HISTORY, [])
        self.assertEqual([(h["date"], h["servers"]["1"][0]) for h in history], [("2026-01-01", 11), ("2026-01-02", 12)])
        self.assertNotIn("99", track.load(track.SERVERS, {})["servers"])
        for bad in ("<html></html>", html(9, 3, n=4)):
            with self.assertRaises(track.CheckError):
                track.record_servers(bad, "2026-01-03T20:00:00Z")

    def test_former_member_is_followed_until_they_return(self):
        def who(alliance=None, level=50, name="Al", **more):
            p = player(7, name, level=level, alliance=alliance)
            p.update({"name": f"Alliance {alliance}", "tag": f"T{alliance}"} if alliance else {"name": None, "tag": None}, **more)
            return page([p, player(8, "Someone else")])
        event = {"id": "7", "name": "Al", "level": 50}
        track.save(track.EVENTS, [{"time": "2026-01-01T00:00:00Z", "type": "left", "power": 5, **event}])
        asked = []

        def check(now, answer):
            def get(url):
                asked.append(url)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return track.record_former(now, get)[0]["players"]["7"]
        moves = lambda f: [m["type"] for m in f["moves"]]  # noqa: E731

        f = check("2026-01-01T00:01:00Z", who(track.ALLIANCE_ID))  # their page still shows us
        self.assertEqual((f["status"], moves(f)), ("waiting", ["left"]))
        f = check("2026-01-01T04:00:00Z", who())
        self.assertEqual((f["status"], moves(f)), ("none", ["left"]))
        count = len(asked)
        check("2026-01-01T05:00:00Z", who())
        self.assertEqual(len(asked), count)  # too soon to ask again
        f = check("2026-01-01T08:00:00Z", who(11, level=52))
        self.assertEqual((f["status"], f["alliance"]["tag"], f["level"], f["left_level"]), ("alliance", "T11", 52, 50))
        f = check("2026-01-01T12:00:00Z", track.NotFound("gone"))
        self.assertEqual((f["status"], f["alliance"]["tag"], f["level"]), ("unlisted", "T11", 52))
        f = check("2026-01-02T12:00:00Z", who(11))  # back in view, same alliance: not a move
        self.assertEqual(moves(f), ["left", "joined"])
        check("2026-01-02T16:00:00Z", who())
        f = check("2026-01-02T20:00:00Z", who(12))
        self.assertEqual(moves(f), ["left", "joined", "unallied", "joined"])
        with self.assertRaises(track.CheckError):
            check("2026-01-03T00:00:00Z", "<html>Just a moment...</html>")
        self.assertEqual(track.load(track.FORMER, {})["players"]["7"]["alliance"]["tag"], "T12")

        events = track.load(track.EVENTS, [])
        track.save(track.EVENTS, events + [{"time": "2026-01-04T00:00:00Z", "type": "joined", "returning": True, **event}])
        count = len(asked)
        f = check("2026-01-04T00:01:00Z", who())
        self.assertEqual((f["status"], len(asked)), ("returned", count))
        track.save(track.EVENTS, track.load(track.EVENTS, []) + [{"time": "2026-01-09T00:00:00Z", "type": "left", **event}])
        f = check("2026-01-09T00:01:00Z", who())
        self.assertEqual((f["status"], f["left"]), ("none", "2026-01-09T00:00:00Z"))
        self.assertEqual(moves(f), ["left", "joined", "unallied", "joined", "returned", "left"])

    def test_deleted_account_keeps_its_details_and_is_checked_less_often(self):
        track.save(track.EVENTS, [{"time": "2026-01-01T00:00:00Z", "type": "left", "id": "7", "name": "Al", "level": 50, "power": 5}])
        asked = []

        def get(url):
            asked.append(url)
            raise track.NotFound("gone")
        for now in ("2026-01-01T00:01:00Z", "2026-01-01T12:00:00Z", "2026-01-02T00:00:00Z", "2026-02-05T00:00:00Z",
                    "2026-02-07T00:00:00Z", "2026-02-13T00:00:00Z"):
            f = track.record_former(now, get)[0]["players"]["7"]
        self.assertEqual(len(asked), 4)  # not after 12 hours, and not 2 days later once it's weekly
        self.assertEqual((f["status"], f["unlisted_since"], f["level"], f["power"]), ("unlisted", "2026-01-01T00:01:00Z", 50, 5))
        back = page([{**player(7, "Al", alliance=11), "name": "New home", "tag": "NH"}])
        f = track.record_former("2026-02-21T00:00:00Z", lambda url: back)[0]["players"]["7"]
        self.assertEqual((f["status"], f["alliance"]["tag"], "unlisted_since" in f), ("alliance", "NH", False))

    def test_rank_and_name_changes(self):
        rows = [player(i) for i in range(10)]
        track.record(page(rows), "t1")
        rows[0]["rankdesc"], rows[1]["rankdesc"], rows[2]["rankdesc"] = "Admiral", None, "Cadet"
        rows[0]["owner"], rows[0]["level"] = "New_name", 51
        _, ev = track.record(page(rows), "t2")
        self.assertEqual([(e["type"], e["id"], e["from"]) for e in ev],
                         [("name", "0", "P0"), ("rank", "0", "Agent"), ("level", "0", 50), ("rank", "2", "Agent")])
        text = track.discord_messages(ev)[0]
        self.assertIn(r"**New\_name** promoted from Agent to Admiral", text)
        self.assertIn("**P2** moved from Agent to Cadet", text)
        self.assertIn(r"P0 is now **New\_name**", text)
        rows[1]["rankdesc"], rows[0]["rankdesc"] = "Agent", "Premier"  # a blank rank coming back is not a change
        _, ev = track.record(page(rows), "t3")
        self.assertEqual([(e["type"], track.rank_change(e)) for e in ev], [("rank", "demoted from Admiral to Premier")])

    def test_rejoining_is_marked_in_the_change_log(self):
        rows = [{**player(i), "lastmodified": "2026-01-02T12:00:00Z"} for i in range(10)]
        track.record(page(rows), "2026-01-02T12:10:00Z")
        for hour in (15, 18):
            track.record(page([{**p, "lastmodified": f"2026-01-02T{hour}:00:00Z"} for p in rows[1:]]), f"2026-01-02T{hour}:10:00Z")
        _, ev = track.record(page([{**p, "lastmodified": "2026-01-02T21:00:00Z"} for p in rows]), "2026-01-02T21:10:00Z")
        self.assertEqual([(e["type"], e.get("returning")) for e in ev], [("joined", True)])
        self.assertIn("rejoined", track.discord_messages(ev)[0])

    def test_history_keeps_changes_and_thins_to_one_a_day(self):
        def state(when, mined, **extra):
            stats = {k: None for k in track.STATS} | {"mined": mined}
            return {"data_as_of": when, "members": {"1": {"level": 5, "power": 7, "stats": stats, **extra}}}
        h = {"times": [], "members": {}}
        for day in range(1, 21):
            for hour in (6, 18):
                h = track.extend_history(h, state(f"2026-01-{day:02}T{hour:02}:00:00Z", day * 100 + hour))
        again = json.dumps(h)
        self.assertEqual(json.dumps(track.extend_history(h, state(h["times"][-1], 9))), again)  # same refresh twice
        self.assertEqual(h["members"]["1"]["level"], [[0, 5]])
        self.assertNotIn("kd", h["members"]["1"])
        old = [t for t in h["times"] if t < "2026-01-06"]  # 06:00 UTC is still the evening before in the US
        self.assertEqual(old, [f"2026-01-{d:02}T06:00:00Z" for d in range(1, 6)])
        seen = {h["times"][n]: v for n, v in h["members"]["1"]["mined"]}
        self.assertEqual((seen["2026-01-01T06:00:00Z"], seen["2026-01-03T06:00:00Z"], seen["2026-01-20T18:00:00Z"]), (106, 306, 2018))
        h = track.extend_history(h, state("2026-01-21T06:00:00Z", 1, missing_at="x"))
        self.assertEqual(h["members"]["1"]["mined"][-1][1], 2018)  # someone missing gets no new points
        self.assertEqual(h["members"]["1"]["fresh"], [[len(h["times"]) - 1, 0]])
        h = track.extend_history(h, state("2026-01-21T18:00:00Z", 3000, stale=False))
        self.assertEqual([v for _, v in h["members"]["1"]["fresh"]], [0, 1])

    def test_earlier_max_power_is_read_once_per_member(self):
        track.save(track.STATE, {"members": {"1": {}, "2": {}, "3": {"missing_at": "x"}}})
        def get(url):
            asked.append(url)
            i = url.rsplit("/", 1)[1]
            if i == "2":
                raise track.NotFound("gone")
            old = {"playerid": 1, "cur_max_power": "90", "7d_hist_max_power": "80", "30d_hist_max_power": "70", "90d_hist_max_power": None}
            return page([player(1)]) + page([old])
        asked, wait, track.LOOKUP_PAUSE = [], track.LOOKUP_PAUSE, 0
        self.addCleanup(setattr, track, "LOOKUP_PAUSE", wait)
        track.record_past("2026-01-01T00:00:00Z", get)
        track.record_past("2026-01-02T00:00:00Z", get)
        self.assertEqual(len(asked), 2)
        saved = json.loads(track.PAST.read_text())
        self.assertEqual(saved["1"], {"at": "2026-01-01T00:00:00Z", "max_power": [None, 70, 80]})
        self.assertEqual(saved["2"]["max_power"], [None] * 3)

    def test_overview_counts_everyone_once(self):
        def member(power, top=None):
            return {"name": "x", "level": 9, "power": power, "stats": {"max_power": top}}
        us = track.ALLIANCE_ID
        self.assertEqual(track.record_overview("2026-01-02T05:00:00Z"), [])  # nothing recorded yet
        track.save(track.ALLIANCES, {str(us): {}, "7": {}})
        track.save(track.STATE, {"members": {"1": {**member(5, 9), "stats": {"max_power": 9, "hostiles_destroyed": 40, "raided": 7}}, "2": member(6)}})
        track.save(track.folder(7) / "state.json", {"members": {"2": member(6), "3": member(1, 1)}})
        track.save(track.MOVES, {"places": {"1": us, "2": 7, "3": 7}})  # 2 has moved but our page still lists them
        track.record_overview("2026-01-02T05:00:00Z")  # still January 1 in the US
        track.record_overview("2026-01-02T07:00:00Z")
        track.record_overview("2026-01-02T09:00:00Z")
        self.assertEqual([p[0] for p in track.load(track.OVERVIEW, [])], ["1", "2", "3"])
        self.assertEqual(track.load(track.OVERVIEW, [])[0], ["1", "x", 9, 5, 9, us, 40, None, None, 7])  # ends with the career totals
        saved = track.load(track.BALANCE, {})
        self.assertEqual(list(saved), ["2026-01-01", "2026-01-02"])
        self.assertEqual(saved["2026-01-02"], {str(us): [1, 5, 9], "7": [2, 7, 7]})

    def test_changes_from_every_alliance_go_in_one_file(self):
        def event(day, kind, **more):
            return {"time": f"2026-06-{day:02}T00:00:00Z", "type": kind, "id": "1", "name": "x", "level": 9, **more}
        track.save(track.STATE, {"alliance": {"id": 5}, "members": {}})
        track.save(track.STATE.with_name("events.json"), [event(1, "name", **{"from": "w"}), event(20, "joined")])  # moves have their own log
        track.save(track.folder(7) / "state.json", {"alliance": {"id": 7}, "members": {}})
        track.save(track.folder(7) / "events.json", [{**event(1, "level", **{"from": 1}), "time": "2026-01-01T00:00:00Z"}, event(3, "rank", **{"from": "Agent", "to": "Premier"})])
        track.record_changes("2026-06-30T00:00:00Z")  # the one from January is too old
        self.assertEqual(track.load(track.CHANGES, []), [["2026-06-01T00:00:00Z", "name", "1", "x", 9, "w", None, 5], ["2026-06-03T00:00:00Z", "rank", "1", "x", 9, "Agent", "Premier", 7]])

    def test_pvp_days(self):
        self.assertEqual(track.rises([(1, 5), (2, 9), (3, 9)]), [(2, 4)])
        self.assertEqual(track.rises([(1, 5), (2, 90), (3, 6), (4, 7)]), [(3, 1), (4, 1)])  # a spike taken back
        self.assertEqual(track.rises([(1, 50), (2, 3), (3, 52)]), [(3, 2)])  # a dip that returned
        us = track.ALLIANCE_ID
        def at(*values):
            return {"ships_destroyed": [[n, v] for n, v in enumerate(values)], "player_damage": [[0, 7]]}
        track.save(track.ALLIANCES, {str(us): {}, "7": {}})
        # 1 moves from us to 7 with a kill in between; 2 only defends; days turn at 08:00 UTC.
        track.save(track.HISTORY, {"times": ["2026-01-02T05:00:00Z", "2026-01-02T07:00:00Z"], "members": {"1": at(1, 3), "2": {"ships_destroyed": [[0, 4]], "player_damage": [[0, 1], [1, 6]]}}})
        track.save(track.STATE, {"members": {"2": {"name": "Two"}}})
        track.save(track.folder(7) / "history.json", {"times": ["2026-01-02T09:00:00Z"], "members": {"1": at(8)}})
        track.save(track.folder(7) / "state.json", {"members": {"1": {"name": "One"}}})
        got = track.record_pvp("2026-01-03T00:00:00Z")
        self.assertEqual(got["days"], {"2026-01-01": [["1", us, 2, 0], ["2", us, 0, 5]], "2026-01-02": [["1", 7, 5, 0]]})
        self.assertEqual(got["names"], {"1": "One", "2": "Two"})

    def test_pvp_updates_ignore_when_we_looked(self):
        # Refreshes near hours 3 and 11. The second alliance is read late, so its first rise shows up at hour 9.
        self.assertEqual(track.update_times([(0, 4), (2, 9), (8, 12), (9, 14)]), [4, 12])
        us, crew = track.ALLIANCE_ID, "1234"
        def roster(times, kills):
            members = {i + str(us)[0] if times[1] == 4 else i: {"ships_destroyed": [[n, v] for n, v in enumerate(kills)], "hostiles_destroyed": [[n, v] for n, v in enumerate(kills)]} for i in crew}
            return {"times": [f"2026-01-02T{t:02}:00:00Z" for t in times], "members": members}
        track.save(track.ALLIANCES, {str(us): {}, "7": {}})
        track.save(track.HISTORY, roster([0, 4, 12], [1, 2, 4]))
        track.save(track.STATE, {"members": {}})
        track.save(track.folder(7) / "history.json", roster([2, 9, 14], [1, 11, 31]))
        track.save(track.folder(7) / "state.json", {"members": {}})
        got = track.record_pvp("2026-01-03T00:00:00Z")["updates"]
        self.assertEqual([(u["after"], u["end"], sum(r[2] for r in u["rows"])) for u in got],
                         [(None, "2026-01-02T04:00:00Z", 44), ("2026-01-02T04:00:00Z", "2026-01-02T12:00:00Z", 88)])
        self.assertEqual(track.record_pvp("2026-02-03T00:00:00Z")["updates"], [])

    def alliances(self, hours, rosters, players=None, broken=(), down=False, names=None):
        """Run one check `hours` after the start. Rosters: {alliance: [(player, joined), ...]}."""
        now = track.iso(datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hours))
        def listing(a):
            return page([{**player(i, seen=now, total=len(rosters[a]), alliance=a), "name": (names or {}).get(a, "Test"), "ajoined": f"{joined}T00:00:00"} for i, joined in rosters[a]])
        def get(url):
            self.asked.append(url)
            kind, i = url.rsplit("/", 2)[1:]
            if down:
                raise track.CheckError("down")
            if kind == "servers":
                return page_of("id", [{"id": a, "server": 1, "tag": f"T{a}", "name": (names or {}).get(a, f"N{a}"), "players": len(m), "power": 5} for a, m in {**{track.ALLIANCE_ID: [1]}, **rosters}.items() if m])
            if kind == "players":
                a = (players or {}).get(int(i), "gone")
                if a == "gone":
                    return "Player Not Found"
                return page([{**player(int(i), alliance=a or None), "name": "X" if a else None, "tag": "X" if a else None}])
            if int(i) in broken:
                return "oops"
            return listing(int(i)) if rosters.get(int(i)) else "Alliance Not Found"
        self.asked = []
        if rosters.get(track.ALLIANCE_ID):
            track.record(listing(track.ALLIANCE_ID), now, allow_big_drop=True)
        with patch.object(track, "ALLIANCE_PAUSE", 0), patch.object(track, "LOOKUP_PAUSE", 0), patch.object(track, "OTHERS", {7: "A", 8: "B"}), patch.object(track, "FOLLOW_FROM", 8):
            index, log, problems = track.record_alliances(now, get)
        return index, [(m["player"], m["from"], m["to"], m.get("status"), m.get("end")) for m in log["moves"]], problems

    def test_moves_between_alliances(self):
        us, old = track.ALLIANCE_ID, "2025-01-01"
        base = {us: [(i, old) for i in range(1, 11)], 7: [(i, old) for i in range(11, 21)], 8: [(i, old) for i in range(21, 31)]}
        def change(drop=(), add=None):
            return {a: [x for x in r if x[0] not in drop] + (add or {}).get(a, []) for a, r in base.items()}
        self.assertEqual(self.alliances(0, base)[1:], ([], []))  # the first look is a silent baseline
        self.assertEqual(self.alliances(1, base)[1], [])
        self.assertEqual(self.asked, [])  # read less than two hours ago
        self.assertEqual(json.loads(track.JOINED.read_text())["7"], {old: 10})
        # 11 moves A to us. A's page is behind and still lists them: one move, not two.
        both = change(add={us: [(11, "2026-01-01")]})
        self.assertEqual(self.alliances(5, both)[1], [("11", 7, us, None, None)])
        self.assertEqual(self.alliances(10, both)[1], [("11", 7, us, None, None)])
        moved = change(drop=[11], add={us: [(11, "2026-01-01")]})
        for h in (15, 20, 25):
            self.assertEqual(self.alliances(h, moved)[1], [("11", 7, us, None, None)])
        # 21 leaves B for an alliance we don't read, 22 for none, 23's account goes. 99 arrives from elsewhere.
        base = moved
        gone, where = change(drop=[21, 22, 23], add={7: [(99, "2026-01-02")]}), {21: 555, 22: 0}
        self.assertEqual(self.alliances(30, gone, where)[1][1:], [("99", None, 7, None, None)])  # not confirmed yet
        after = self.alliances(35, gone, where)[1][2:]
        self.assertEqual(after, [("21", 8, 555, None, None), ("22", 8, None, "waiting", "none"), ("23", 8, None, "waiting", "unlisted")])
        self.alliances(38, gone, {21: 555, 22: 0})
        end = self.alliances(120, gone, {22: 0})[1][2:]
        self.assertEqual(end, [("21", 8, 555, None, None), ("22", 8, 0, None, None), ("23", 8, None, None, "unlisted")])
        # 22 turns up in A after having none, and 21 comes back to B.
        base = gone
        last = self.alliances(125, change(add={7: [(22, "2026-01-06")], 8: [(21, "2026-01-06")]}))[1][5:]
        self.assertEqual(sorted(last), [("21", 555, 8, None, None), ("22", 0, 7, None, None)])

    def test_smaller_alliances_are_read_daily_and_name_where_people_came_from(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        base = {us: [(1, old)], 7: [(i, old) for i in range(11, 21)], 8: [(i, old) for i in range(21, 31)], 50: [(51, old), (52, old)], 60: [(61, old)]}
        small = lambda: json.loads(track.SMALLER.read_text())
        self.alliances(0, base)
        self.assertEqual({i: sorted(a["members"]) for i, a in small()["alliances"].items()}, {"50": ["51", "52"], "60": ["61"]})
        self.assertEqual(small()["listed"], 2)
        self.assertNotIn("50", json.loads(track.ALLIANCES.read_text()))  # read, but not followed
        self.alliances(5, base)
        self.assertFalse([u for u in self.asked if u.endswith(("/50", "/60"))])  # once a day is enough
        # 51 joins A before their old alliance is read again. 61 leaves and their alliance closes, then they join B.
        now = {**base, 7: base[7] + [(51, "2026-01-01")], 50: [(52, old)], 60: []}
        self.assertEqual(self.alliances(10, now)[1], [("51", 50, 7, None, None)])
        self.assertEqual(small()["gone"]["61"][0], 60)
        now[8] = base[8] + [(61, "2026-01-02")]
        self.assertEqual(self.alliances(25, now)[1][1:], [("61", 60, 8, None, None)])
        self.assertEqual(sorted(small()["alliances"]["50"]["members"]), ["52"])
        self.assertEqual(json.loads(track.MOVES.read_text())["alliances"]["60"]["name"], "N60")
        # 61 leaves for no alliance, later joins A: the old reading of 60 is out of date by then.
        now[8] = base[8]
        for h in (30, 35, 110):
            last = self.alliances(h, now, {61: 0})[1][-1]
        self.assertEqual(last, ("61", 8, 0, None, None))
        self.assertNotIn("61", small()["gone"])
        now[7] = now[7] + [(61, "2026-01-05")]
        self.assertEqual(self.alliances(115, now)[1][-1], ("61", 0, 7, None, None))

    def test_small_alliances_keep_a_daily_history_until_they_grow(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        base = {us: [(1, old)], 7: [(i, old) for i in range(11, 21)], 8: [(i, old) for i in range(21, 31)], 50: [(51, old), (52, old), (53, old)]}
        read = lambda f: json.loads((track.folder(50) / f).read_text())
        self.alliances(0, base)
        self.assertEqual((len(read("state.json")["members"]), read("events.json"), len(read("history.json")["times"])), (3, [], 1))
        self.alliances(25, {**base, 50: base[50][:2]})
        self.assertEqual(read("events.json"), [])  # one reading isn't enough to say they left
        self.alliances(50, {**base, 50: base[50][:2]})
        self.assertEqual([(e["type"], e["id"]) for e in read("events.json")], [("left", "53")])
        self.assertEqual(len(read("history.json")["times"]), 3)
        big = {**base, 50: base[50][:2] + [(i, old) for i in range(60, 68)]}
        index, moves, _ = self.alliances(75, big)
        self.assertEqual((index["50"]["members"], moves), (10, []))  # nobody moved: we had not been watching them
        self.assertEqual((len(read("history.json")["times"]), len(read("daily.json")["times"])), (1, 3))
        self.assertEqual(read("state.json")["tracking_since"], "2026-01-04T03:00:00Z")
        self.assertNotIn("50", json.loads(track.SMALLER.read_text())["alliances"])

    def test_an_outage_leaves_smaller_alliances_alone(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        base = {us: [(1, old)], 7: [(i, old) for i in range(11, 21)], 8: [(i, old) for i in range(21, 31)], 50: [(51, old)]}
        self.alliances(0, base)
        before = track.SMALLER.read_text()
        self.alliances(30, base, down=True)
        self.assertEqual(track.SMALLER.read_text(), before)
        self.alliances(31, base, broken=(50,))  # a page with nobody on it: keep who we had
        self.assertEqual(list(json.loads(track.SMALLER.read_text())["alliances"]["50"]["members"]), ["51"])

    def test_other_servers_are_read_once_a_day(self):
        start, asked = datetime(2026, 1, 1, 12, tzinfo=timezone.utc), []
        lists = {2: {5: ("A", 10), 6: ("B", 3), 7: ("C", 1), 8: ("D", 1)}, 3: {9: ("E", 4)}, 4: {4: ("F", 2)}}
        def get(url):
            i = int(url.rsplit("/", 1)[1]); asked.append(i)
            if i in down:
                raise track.CheckError("down")
            return page_of("id", [{"id": a, "server": i, "tag": t, "name": t, "players": n, "power": n * 10} for a, (t, n) in lists[i].items()])
        def run(hours):
            asked.clear()
            with patch.object(track, "ALLIANCE_PAUSE", 0), patch.object(track, "US_LIMIT", 2):
                return track.record_us(track.iso(start + timedelta(hours=hours)), get)
        down = []
        track.save(track.SERVERS, {"servers": {i: {} for i in "1234"}})
        track.save(track.STATE, {"alliance": {"server": 1}})
        track.save(track.DIRECTORY, {"checked_at": track.iso(start), "alliances": {"77": {"tag": "US", "name": "Us", "members": 9, "power": 90}}})
        self.assertEqual(run(1)[0], ["2", "3"])
        self.assertEqual(run(2)[0], ["4"])  # the rest, and nobody twice
        self.assertEqual((run(3)[0], asked), ([], []))
        day = json.loads((track.US / "days" / "2026-01-01.json").read_text())
        self.assertEqual((list(day), day["1"]["alliances"], day["2"]["alliances"]["5"]), (["1", "2", "3", "4"], {"77": [9, 90]}, [10, 100]))
        # Next day: a renamed alliance, a list that shrinks suspiciously, and an outage.
        lists[3][9] = ("E2", 4)
        lists[2] = {5: ("A", 10)}
        done, problems = run(25)
        self.assertEqual((done, len(problems)), (["3"], 1))
        self.assertEqual([n[:2] for n in json.loads((track.US / "names" / "3.json").read_text())["9"]], [["E", "E"], ["E2", "E2"]])
        down.append(2)
        self.assertEqual((run(27)[0], asked), ([], [2]))  # it stops at the first refusal

    def test_ops_levels_are_counted_by_day_with_the_reasons_for_change(self):
        P = lambda **levels: [[i, i, n, 0, 0, 1] for i, n in levels.items()]
        def small(listed, **levels):
            track.save(track.SMALLER, {"listed": listed, "alliances": {"5": {"members": {i: [i, n, 0, 0] for i, n in levels.items()}}}})
        small(2, z=20)
        self.assertIsNone(track.record_ops("2026-01-01T20:00:00Z", P(a=50, b=60)))  # not every small alliance has been read
        small(1, z=20, b=59)
        self.assertEqual(track.record_ops("2026-01-01T20:00:00Z", P(a=50, b=60)), {"levels": {"20": 1, "50": 1, "60": 1}})
        track.record_ops("2026-01-02T20:00:00Z", P(a=51, b=60, c=30))
        small(1)
        row = track.record_ops("2026-01-02T23:00:00Z", P(a=52, b=60, c=30))  # later that day: still compared with the day before
        self.assertEqual(row, {"levels": {"30": 1, "52": 1, "60": 1}, "joined": {"30": 1}, "left": {"20": 1}, "moved": {"50>52": 1},
                               "who": [["a", "a", 50, 52, 1], ["c", "c", None, 30, 1], ["z", "z", 20, None, 5]]})  # who, and which alliance they are in or left
        self.assertEqual(track.record_ops("2026-01-03T20:00:00Z", P(a=52, b=60, c=30))["moved"], {})
        self.assertEqual(list(track.load(track.OPS, {})), ["2026-01-01", "2026-01-02", "2026-01-03"])
        track.save(track.OPS_BASE, {"day": "2026-01-03", "before": None, "now": {"a": 52, "y": 9}})  # as it was before names were kept
        self.assertEqual(track.record_ops("2026-01-04T20:00:00Z", P(a=53, b=60))["who"], [["a", "a", 52, 53, 1], ["b", "b", None, 60, 1], ["y", None, 9, None, None]])
        track.record_ops("2026-04-20T20:00:00Z", P(a=53, b=60))
        self.assertEqual([d for d, r in track.load(track.OPS, {}).items() if "who" in r], ["2026-04-20"])  # names are dropped after 90 days, counts are kept

    def test_other_servers_are_counted_by_ops_level_once_a_week_without_names(self):
        asked, down = [], []
        rosters = {21: [50, 50, 61], 22: [71], 31: [12, 40]}
        def get(url):
            a = int(url.rsplit("/", 1)[1]); asked.append(a)
            if a in down:
                raise track.CheckError("down")
            return page([{**player(a * 100 + n, f"Secret{n}", alliance=a), "level": l} for n, l in enumerate(rosters[a])])
        def run(day):
            asked.clear()
            track.save(track.US / "days" / f"2026-01-{day:02}.json", {"2": {"at": "", "alliances": {"21": [30, 9e8], "22": [20, 9e8], "23": [19, 9e8], "24": [50, 50000]}}, "3": {"at": "", "alliances": {"31": [25, 9e8]}}})
            with patch.object(track, "ALLIANCE_PAUSE", 0), patch.object(track, "US_OPS_LIMIT", 2):
                return track.record_us_ops(f"2026-01-{day:02}T20:00:00Z", get)
        track.save(track.SERVERS, {"servers": {"2": {}, "3": {}}})
        track.save(track.STATE, {"alliance": {"server": 1}})
        down.append(22)
        self.assertEqual((run(1)[0], asked), ([], [21, 22]))  # half a server is never saved
        self.assertEqual(track.load(track.US_OPS, None), {})
        down.clear()
        self.assertEqual((run(1)[0], asked), (["2"], [21, 22]))  # a small alliance and an abandoned one are left out; server 3 waits
        self.assertEqual((run(2)[0], asked), (["3"], [31]))
        self.assertEqual((run(3)[0], asked), ([], []))
        self.assertEqual(run(8)[0], ["2"])
        text = track.US_OPS.read_text()
        self.assertEqual(json.loads(text)["2"]["2026-01-01"], {"levels": {"50": 2, "61": 1, "71": 1}, "alliances": 2, "empty": 1})
        self.assertNotIn("Secret", text)
        with patch.object(track, "US_OPS_DAY", 0):
            self.assertEqual((run(20)[0], asked), ([], []))
        # Pages that list nobody: a week's wait if a big alliance is missing, no matter if it's a dormant one.
        full, rosters[22] = rosters[22], []
        self.assertEqual((run(21)[0], asked), (["3"], [31]))
        done, problems = run(22)
        self.assertEqual((done, asked, len(problems)), ([], [21, 22], 1))
        self.assertEqual((run(23)[0], asked), ([], []))
        rosters[22] = full
        self.assertEqual((run(29)[0], asked), (["2"], [21, 22]))
        self.assertEqual(track.load(track.US_TRIED, None), {})

    def test_dormant_alliances_with_empty_pages_do_not_hold_a_server_back(self):
        track.save(track.SERVERS, {"servers": {"2": {}}})
        track.save(track.STATE, {"alliance": {"server": 1}})
        track.save(track.US / "days" / "2026-01-01.json", {"2": {"at": "", "alliances": {"21": [30, 9e9], "22": [20, 3e5], "23": [20, 3e5], "24": [20, 3e5]}}})
        get = lambda url: page([player(1, alliance=21)] if url.endswith("/21") else [])
        with patch.object(track, "ALLIANCE_PAUSE", 0):
            self.assertEqual(track.record_us_ops("2026-01-01T20:00:00Z", get), (["2"], []))
        row = track.load(track.US_OPS, {})["2"]["2026-01-01"]
        self.assertEqual((row["alliances"], row["empty"]), (1, 3))

    def test_health_notices_what_has_stopped(self):
        now = lambda h: track.iso(datetime(2026, 1, 10, tzinfo=timezone.utc) + timedelta(hours=h))
        def saved(ours=0, a=0, b=0, small=0, servers=0, day="2026-01-10"):
            member = {"members": 20}
            track.save(track.ALLIANCES, {str(track.ALLIANCE_ID): {**member, "tag": "US", "checked_at": now(ours)}, "7": {**member, "tag": "A", "checked_at": now(a)},
                                         "8": {**member, "tag": "B", "checked_at": now(b)}, "9": {"members": 0, "tag": "GONE", "checked_at": now(-900)}})
            track.save(track.SMALLER, {"alliances": {"5": {"checked_at": now(small)}}})
            track.save(track.SERVERS, {"fetched_at": now(servers)})
            for p in (track.US / "days").glob("*.json"):
                p.unlink()
            track.save(track.US / "days" / f"{day}.json", {})
            return track.health(now(12))
        self.assertEqual(track.health(now(0)), [])  # a new copy has nothing to be late
        self.assertEqual(saved(), [])
        self.assertEqual(saved(b=-20), [])  # one that missed a day or so, while the others are fine
        for late, words in ((dict(ours=-20), "our roster"), (dict(a=-20, b=-30), "the other alliances"), (dict(b=-40), "B was"),
                            (dict(small=-70), "small alliances"), (dict(servers=-40), "list of servers"), (dict(day="2026-01-07"), "other servers'")):
            found = saved(**late)
            self.assertEqual(len(found), 1, found)
            self.assertIn(words, found[0])

    def test_the_log_counts_reads_and_notices_strain(self):
        at = lambda h: track.iso(datetime(2026, 1, 10, 12, tzinfo=timezone.utc) + timedelta(hours=h))
        def job(h, name="main", seconds=60, **reads):
            track.save(track.THIS_JOB, {"at": at(h), "reads": reads})
            return track.record_run(track.iso(track.parse_time(at(h)) + timedelta(seconds=seconds)), name)
        log = job(0, alliances=15, players=2)
        self.assertEqual((log["runs"][0]["pages"], log["runs"][0]["seconds"], log["problems"]), ({"alliances": 15, "players": 2}, 60, []))
        self.assertFalse(track.THIS_JOB.exists())  # the next job starts from nothing
        self.assertEqual(log["runs"][0]["found"], 0)  # it read our server and nothing had changed
        self.assertEqual(len(job(1, "others")["runs"]), 1)  # nothing to do, nothing to say
        track.save(track.CHANGES, [[at(0), "level", "1", "A", 41, 40, None, 1], [at(2), "level", "1", "A", 42, 41, None, 1]])
        track.save(track.MOVES, {"moves": [{"time": at(2)}, {"time": at(-9)}], "places": {}})
        log = job(2)
        self.assertEqual((len(log["runs"]), log["runs"][1]["found"]), (2, None))  # the main job always shows that it ran, though it only published
        self.assertEqual(job(2, alliances=1)["runs"].pop()["found"], 2)  # one change and one move since it began
        track.save(track.RUNS, log)
        self.assertIn("refused 1 time", job(3, "others", refused=1)["problems"][0])
        self.assertIn("refused", job(4)["problems"][0])  # the main job's health check sees the others job a run later
        self.assertEqual(job(5)["problems"], [])
        self.assertEqual(job(6, errors=4)["problems"], [])
        self.assertIn("tries to reach", job(8, errors=5)["problems"][0])
        self.assertIn("took 20 minutes", job(14, seconds=1200)["problems"][0])
        self.assertIn("pages were read", job(16, alliances=900)["problems"][-1])
        self.assertIn("pages were read", job(20)["problems"][-1])
        log = job(45)
        self.assertEqual(log["problems"], [])
        self.assertEqual(log["days"]["2026-01-10"]["pages"]["alliances"], 915)
        self.assertEqual(sum(d["runs"] for d in log["days"].values()), 10)
        track.save(track.HISTORY, {"x": "y" * 21_000_000}, compact=True)
        self.assertIn("grew by 21 MB", job(60)["problems"][0])
        self.assertEqual(len(job(24 * 400)["runs"]), 1)  # single runs go after a year
        self.assertIn("2026-01-10", track.load(track.RUNS, {})["days"])  # days stay

    def test_visits_are_counted_by_day(self):
        asked, hits = [], {"2026-12-27": 17, "2026-12-28": 40, "2026-12-29": 9}  # visits to each tab, one of them in the day's first hour
        def count(path, start, end=None):
            asked.append(str(start))
            return sum(n for d, n in hits.items() if d >= str(start) and (not end or d < str(end))) + (1 if end and str(end) in hits else 0)
        real, track.count_visits = track.count_visits, count
        try:
            first = track.record_visits("2026-12-29T02:00:00Z")
            self.assertEqual({d: v["Servers"] for d, v in first["days"].items()}, hits)
            self.assertEqual(first["settled"], "2026-12-27")  # the 28th ended two hours ago, so it is read again
            asked.clear()
            track.record_visits("2026-12-29T04:00:00Z")
            self.assertEqual(asked, [])  # not again so soon
            hits["2026-12-28"] = 41
            again = track.record_visits("2026-12-29T08:00:00Z")
            self.assertEqual((again["days"]["2026-12-28"]["Alliances"], again["settled"]), (41, "2026-12-28"))
            self.assertNotIn("2026-12-27", asked)
        finally:
            track.count_visits = real

    def test_visit_details(self):
        day = lambda d, **hours: {"day": d, "hourly": [hours.get(f"h{h}", 0) for h in range(24)]}
        # The account is in New York, five hours behind UTC, which only the finished days give away.
        tabs = [{"path": "/alliance", "event": False, "count": 13, "stats": [day("2026-12-29", h18=6, h19=1), day("2026-12-30", h23=3), day("2026-12-31", h15=4)]},
                {"path": "/servers", "event": False, "count": 2, "stats": [day("2026-12-31", h15=2)]}, {"path": "/made-up", "event": False, "count": 50, "stats": [day("2026-12-31", h9=50)]},
                {"path": "error: x (line 3)", "event": True, "count": 2, "stats": [{**day("2026-12-30"), "daily": 2}]}, {"path": "error: ResizeObserver loop completed (line 0)", "event": True, "count": 7, "stats": [{**day("2026-12-30"), "daily": 7}]}, {"path": "other", "event": True, "count": 9, "stats": []}]
        sizes = {"stats": [{"id": k, "count": n} for k, n in (("phone", 5), ("tablet", 1), ("desktop", 2), ("desktophd", 1), ("unknown", 0))]}
        track.save(track.VISITS, {"read_at": "2026-12-31T21:00:00Z", "settled": "2026-12-30", "days": {d: {"Alliances": n, "Server 63": 0, "Servers": 0} for d, n in (("2026-12-29", 6), ("2026-12-30", 1))}})
        asked, real = [], track.ask_goatcounter
        track.ask_goatcounter = lambda what, key: asked.append(what) or (sizes if what.startswith("stats/sizes") else {"hits": tabs})
        try:
            detail = track.record_visit_details("2026-12-31T21:00:00Z", "k")
            hours = {"2026-12-29T23": [6, 0, 0], "2026-12-30T00": [1, 0, 0], "2026-12-31T04": [3, 0, 0], "2026-12-31T20": [4, 0, 2]}
            self.assertEqual(detail["hours"], hours)
            self.assertEqual((detail["sizes"], detail["errors"]), ({"phone": 5, "tablet": 1, "computer": 3, "unknown": 0}, 2))
            self.assertNotIn("x (line", track.VISITS.read_text())  # what an error said stays private
            asked.clear()
            track.record_visit_details("2026-12-31T22:00:00Z", "k")
            self.assertEqual(asked, [])  # not again so soon
            self.assertEqual(track.record_visit_details("2027-01-02T01:00:00Z", "k")["hours"], hours)  # nothing is added twice
            tabs[0]["stats"] = [day("2026-12-29", h12=7)]  # hours that no time zone makes fit
            with self.assertRaises(track.CheckError):
                track.record_visit_details("2027-01-03T22:00:00Z", "k")
            self.assertEqual(track.load(track.VISITS, {})["detail"]["hours"], hours)  # the last good ones stay
        finally:
            track.ask_goatcounter = real

    def test_the_key_stays_out_of_errors(self):
        real, track.time.sleep = track.time.sleep, lambda s: None
        try:
            with self.assertRaises(track.CheckError) as caught:
                track.ask_goatcounter("me", "secret\nkey")
            self.assertNotIn("secret", str(caught.exception))
        finally:
            track.time.sleep = real

    def test_every_request_is_counted(self):
        real, track.PURPOSE = track.urllib.request.urlopen, "alliances"
        def refuse(request, timeout):
            raise track.urllib.error.HTTPError(request.full_url, 403, "no", {}, None)
        track.READS.clear()
        track.urllib.request.urlopen = refuse
        try:
            for url in ("https://stfc.pro/alliances/1", "https://stfc.pro/servers/63", track.PLAYER_URL + "5"):
                with self.assertRaises(track.CheckError):
                    track.fetch(url)
        finally:
            track.urllib.request.urlopen, track.PURPOSE = real, ""
        self.assertEqual(dict(track.READS), {"alliances": 1, "server lists": 1, "players": 1, "refused": 3})
        track.READS.clear()

    def test_time_between_alliances_is_kept(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        b = [(i, old) for i in range(21, 31)]
        start = {us: [(1, old)], 7: [(i, old) for i in range(11, 21)], 8: b}
        gone = {**start, 8: b[2:]}
        self.alliances(0, start)
        for h in (5, 10, 15):  # 21 has no alliance for a while; 22's page already shows A
            self.alliances(h, gone, {21: 0, 22: 7})
        self.alliances(30, {**gone, 7: start[7] + [(21, "2026-01-02"), (22, "2026-01-01")]}, {21: 7, 22: 7})
        moves = {m["player"]: m for m in track.load(track.MOVES, {})["moves"]}
        at = lambda h: track.iso(datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=h))
        self.assertEqual({k: moves["21"].get(k) for k in ("from", "to", "none_at", "arrived", "end", "status")}, {"from": 8, "to": 7, "none_at": at(10), "arrived": at(30), "end": None, "status": None})
        self.assertEqual((moves["22"]["to"], moves["22"]["arrived"], "none_at" in moves["22"]), (7, at(10), False))

    def test_player_page_ahead_of_the_alliance_list(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        a, b = [(i, old) for i in range(11, 21)], [(i, old) for i in range(21, 31)]
        rest = {us: [(1, old)], 7: a[1:], 8: b}
        self.alliances(0, {**rest, 7: a})
        self.alliances(5, rest, {11: 8})
        for h in (10, 15, 20):  # their page says B; B's list takes a while to agree
            self.assertEqual(self.alliances(h, rest, {11: 8})[1], [("11", 7, 8, None, None)])
        self.assertEqual(self.alliances(25, {**rest, 8: b + [(11, "2026-01-01")]})[1], [("11", 7, 8, None, None)])

    def test_a_merger_is_believed_and_a_glitch_is_not(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        a, b = [(i, old) for i in range(11, 21)], [(i, old) for i in range(21, 31)]
        start = {us: [(1, old)], 7: a, 8: b}
        self.alliances(0, start)
        index, moves, problems = self.alliances(3, {**start, 7: a[:2]})  # a short list, then back to normal
        self.assertIn("doubt_since", index["7"])
        self.assertEqual((moves, index["7"]["members"]), ([], 10))
        index, moves, _ = self.alliances(6, start)
        self.assertNotIn("doubt_since", index["7"])
        merged = {us: [(1, old)], 8: b + [(i, "2026-01-02") for i, _ in a]}  # A disbands into B
        moves = self.alliances(10, merged)[1]
        self.assertEqual(sorted(moves), [(str(i), 7, 8, None, None) for i, _ in a])
        for h in (15, 23, 28, 33):
            index, moves, problems = self.alliances(h, merged)
        self.assertEqual((len(moves), index["7"]["members"], index["8"]["members"], problems), (10, 0, 20, []))
        self.assertTrue(json.loads((track.folder(7) / "history.json").read_text())["members"])  # kept for good

    def test_new_renamed_and_vanished_alliances(self):
        old, us = "2025-01-01", track.ALLIANCE_ID
        a, b = [(i, old) for i in range(11, 21)], [(i, old) for i in range(21, 31)]
        start = {us: [(1, old)], 7: a, 8: b, 5: [(50, old)]}
        index = self.alliances(0, start)[0]
        self.assertEqual(sorted(index), sorted([str(us), "7", "8"]))  # 5 is listed but too small to follow
        self.assertEqual(json.loads(track.DIRECTORY.read_text())["alliances"]["5"]["members"], 1)
        # Everyone in A leaves to found a new alliance, 9: found, followed and logged without help.
        new = {us: [(1, old)], 8: b, 9: [(i, "2026-01-01") for i, _ in a] + [(60, "2026-01-01")]}
        index, moves, problems = self.alliances(5, new)
        self.assertEqual((index["9"]["members"], problems), (11, []))
        self.assertEqual(sorted(moves), [(str(i), 7, 9, None, None) for i, _ in a])
        for h in (10, 18, 24):
            index, moves, _ = self.alliances(h, new)
        self.assertEqual((index["7"]["members"], len(moves)), (0, 10))
        self.alliances(30, new)
        self.assertFalse([u for u in self.asked if u.endswith("/alliances/7")])  # gone: not asked for again
        # It shrinks below the limit but stays followed, and a new name changes nothing else.
        few = {**new, 9: new[9][:3]}
        for h in (35, 40, 48, 55):
            index, moves, _ = self.alliances(h, few)
        self.assertIn("https://stfc.pro/alliances/9", self.asked)
        self.assertEqual(index["9"]["members"], 3)
        moved = len(moves)
        index, moves, _ = self.alliances(60, few, names={9: "Renamed"})
        self.assertEqual((index["9"]["name"], index["9"]["formerly"][0]["name"], len(moves)), ("Renamed", "Test", moved))

    def test_one_bad_alliance_does_not_stop_the_rest(self):
        us, old = track.ALLIANCE_ID, "2025-01-01"
        rosters = {us: [(1, old)], 7: [(11, old)], 8: [(21, old)]}
        index, _, problems = self.alliances(0, rosters, broken=[7])
        self.assertEqual((len(problems), sorted(index)), (1, sorted([str(us), "8"])))
        self.assertEqual(self.alliances(5, rosters)[1:], ([], []))  # A's first look is still silent
        self.assertEqual(len(self.alliances(10, rosters, down=True)[2]), 1)
        self.assertEqual(len(self.asked), 1)  # stops at the first refusal
        self.assertEqual(json.loads(track.PENDING.read_text()), [])  # nothing about others reaches Discord

    def test_discord_messages_are_split_and_escaped(self):
        ev = [{"type": "level", "name": "_x_*" * 5, "from": 1, "level": 2}] * 120
        out = track.discord_messages(ev, "https://example.com")
        self.assertGreater(len(out), 1)
        self.assertTrue(all(len(m) <= 2000 for m in out))
        self.assertIn(r"\_x\_\*", out[0])
        self.assertEqual(track.discord_messages([], "https://example.com"), [])


if __name__ == "__main__":
    unittest.main()
