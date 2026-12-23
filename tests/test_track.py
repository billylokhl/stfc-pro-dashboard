import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import track  # noqa: E402


def player(i, name=None, level=50, seen="2026-01-02T12:00:00Z", total=10, alliance=track.ALLIANCE_ID):
    return {"playerid": i, "owner": name or f"P{i}", "level": level, "rankdesc": "Agent", "allianceid": alliance,
            "tag": "ØØ", "name": "Test", "ajoined": "2025-05-05T01:00:00", "server": 1, "power": 5,
            "alliance_totalplayers": total, "lastmodified": seen}


def page(players):
    """Mimic the site: JSON in script chunks, cut at arbitrary points."""
    text = '5:["$","div",null,' + json.dumps({"rows": players}, ensure_ascii=False, separators=(",", ":")) + "]"
    parts = [text[i:i + 97] for i in range(0, len(text), 97)]
    return "".join(f"<script>self.__next_f.push([1,{json.dumps(p, ensure_ascii=False)}])</script>" for p in parts)


class Tracker(unittest.TestCase):
    def setUp(self):
        for f in track.DATA.glob("*.json"):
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
        self.assertEqual({(e["type"], e["id"]) for e in ev}, {("joined", "99"), ("level", "1")})
        self.assertEqual(next(e for e in ev if e["type"] == "level")["from"], 50)
        _, ev = track.record(page(after), "t3")
        self.assertEqual(ev, [])
        self.assertEqual(len(track.load(track.EVENTS, [])), 2)
        self.assertEqual(track.load(track.STATE, {})["tracking_since"], "t1")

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

    def test_discord_messages_are_split_and_escaped(self):
        ev = [{"type": "level", "name": "_x_*" * 5, "from": 1, "level": 2}] * 120
        out = track.discord_messages(ev, "https://example.com")
        self.assertGreater(len(out), 1)
        self.assertTrue(all(len(m) <= 2000 for m in out))
        self.assertIn(r"\_x\_\*", out[0])
        self.assertEqual(track.discord_messages([], "https://example.com"), [])


if __name__ == "__main__":
    unittest.main()
