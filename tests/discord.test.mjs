// The Discord commands, on made-up data. Run with: node --test tests/discord.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import worker, { answer, buttons, split, strip, suggest, suggestDays } from "../discord/worker.js";

const NOW = Date.UTC(2027, 0, 12, 20), at = day => new Date(Date.UTC(2027, 0, day, 12)).toISOString();
const DATA = {
  as_of: at(12), since: at(1), alliance: { name: "Us", tag: "US" },
  players: { 1: { name: "Bılly", level: 60, rank: "Admiral", power: 1.5e9, joined: "2025-03-04" }, 2: { name: "_x_ @everyone", level: 41, rank: "", power: 900, joined: null }, 3: { name: "Billy Two", level: 50, rank: "Agent", power: 2e6, joined: "2026-01-01" } },
  changes: [[at(11), "level", "1", "🔷 **Bılly** ops 59 → 60", 59], [at(9), "left", "9", "🔴 **Gone** left (ops 40)"], [at(2), "name", "3", "✏️ Old is now **Billy Two**", "Old"], [at(1.5), "name", "3", "✏️ Older is now **Old**", "Older"]],
  activity: { 1: { off: [["2", "11+"], ["3", "4"]], some: [], on: [["1", "11"]], none: [] }, 3: { off: [["2", "11+"], ["3", "4"]], some: [["1", "2"]], on: [], none: [] } },
};
const say = (command, options = {}, data = DATA) => answer(data, command, options, NOW), all = embed => JSON.stringify(embed);

const GAINS = { ...DATA, now: { 1: [1.5e9, 393580, ...Array(12).fill(0)], 2: Array(14).fill(0), 3: [2e6, 7, ...Array(12).fill(0)] },
  gains: { 1: { 3: [-5e5, 2, ...Array(12).fill(0)] }, 7: { 1: [2.5e8, 12345, ...Array(12).fill(0)], 3: [-5e5, 7, ...Array(12).fill(0)], 99: [9e9, ...Array(13).fill(0)] }, 14: {}, 30: {}, 90: {} } };

test("/progress alone sums up the news and who gained most", () => {
  const week = say("progress", {}, GAINS).description; // since January 5 at 20:00 UTC
  assert.match(week, /^__Members__\n🔴 \*\*Gone\*\* left/); assert.match(week, /Leveled up\n`B\u0131lly\u00a059→60`/); assert.doesNotMatch(week, /New name|Tracking began/);
  assert.match(week, /\*\*Power\*\*\n`B\u0131lly` \+250\.00M\n\n\*\*Hostiles destroyed\*\*\n`B\u0131lly` \+12,345\n`Billy\u00a0Two` \+7\n\nRoster/); // a fall isn't a gain, and 99 isn't one of ours
  assert.match(say("progress", { days: 30 }, GAINS).description, /^Tracking began .*less than 30 days[^]*New name\n`Older` → `Old` → `Billy\u00a0Two`\n[^]*Nothing moved/);
  assert.match(say("progress", { days: 22 }, GAINS).description, /1 day, 7 days, 14 days/);
});

test("/progress can show one stat, one kind of news, or one member", () => {
  const power = say("progress", { show: "power" }, GAINS);
  assert.match(power.description, /^\*\*1\.\*\* `B\u0131lly` \*\*\+250\.00M\*\*\n\n1 of 3 members gained\. 1 went down\./); assert.match(power.url, /#progress\?stat=power&as=amount&days=7$/);
  assert.match(say("progress", { show: "power", days: 1 }, GAINS).description, /Nobody gained any/);
  const left = say("progress", { show: "left" }, GAINS); assert.match(left.description, /Gone/); assert.doesNotMatch(left.description, /ops 59/); assert.match(left.url, /#changes\?type=left$/);
  assert.match(say("progress", { show: "rank" }, GAINS).description, /Nothing changed/);
  assert.match(say("progress", { player: "1" }, GAINS).description, /^__News__\n.*ops 59 → 60\n\n__Stats__\nPower: \*\*\+250\.00M\*\*, now 1\.50B\nHostiles destroyed: \*\*\+12,345\*\*, now 393\.58K\n\nRoster/);
  assert.match(say("progress", { player: "3" }, GAINS).description, /^__Stats__\nPower: \*\*−500\.00K\*\*/);
  assert.match(say("progress", { player: "2" }, GAINS).description, /Nothing moved/);
  assert.match(say("progress", { player: "nobody" }, GAINS).title, /No single member/);
});

test("every choice Discord offers is one the bot knows", async () => {
  const commands = JSON.parse(await (await import("node:fs/promises")).readFile(new URL("../discord/commands.json", import.meta.url), "utf8"));
  const option = name => commands[0].options.find(o => o.name === name).choices; assert.ok(option("show").length <= 25);
  for (const c of option("show")) assert.ok(say("progress", { show: c.value }, GAINS).title.startsWith(c.name + ":"), c.name);
  for (const c of option("days")) assert.doesNotMatch(say("progress", { days: c.value }, GAINS).description, /Choose one/);
  for (const c of commands) assert.doesNotMatch(say(c.name, { name: "1" }, GAINS).title, /don't know/);
});

test("a member is found by ID, by whole name, and by lookalike letters", () => {
  assert.equal(say("player", { name: "1" }).title, "Bılly");
  assert.equal(say("player", { name: "billy" }).title, "Bılly"); // the whole name wins over "Billy Two"
  assert.match(say("player", { name: "bil" }).title, /No single member/);
  for (const odd of ["constructor", "", "__proto__"]) assert.match(say("player", { name: odd }).title, /No single member/);
  assert.deepEqual(suggest(DATA, "two").map(c => c.value), ["3"]);
  assert.deepEqual(suggest(DATA, "").length, 3);
  assert.match(say("player", { name: "1" }).description, /^Ops: \*\*60\*\*\nRank: \*\*Admiral\*\*\nPower: \*\*1\.50B\*\*\nJoined: \*\*March 4, 2025\*\*\n\n__Changes__ since <t:\d+:D>\n.*ops 59 → 60\n\nRoster/);
  assert.match(say("player", { name: "2" }).description, /Rank: \*\*Unknown\*\*[^]*:D>\nNone\n/); assert.doesNotMatch(say("player", { name: "2" }).description, /Joined/);
  assert.equal(say("player", { name: "2" }).title, "\\_x\\_ \\@everyone");
});

test("activity names the quiet and some-days members, or tells of one", () => {
  const got = say("activity", { days: 3 });
  assert.match(got.description, /1 of 3 members active/);
  assert.ok(got.description.includes("__Quiet for__\n**11+ days**  `_x_\u00a0@everyone`\n**4 days**  `Billy\u00a0Two`\n\n__Days played, out of 3__\n**2**  `B\u0131lly`\n\nRoster as of")); // longest quiet first
  const odd = { ...DATA, players: { ...DATA.players, 3: { ...DATA.players[3], name: "a`b" } } };
  assert.ok(say("activity", { days: 3 }, odd).description.includes("`a\u02cbb`")); // can't end its own label
  assert.match(say("activity", { days: 3, player: "3" }).description, /4 days ago\./);
  assert.match(say("activity", { days: 3, player: "2" }).description, /over 11 days ago/);
  assert.match(say("activity", { days: 3, player: "1" }).description, /Played on 2 of the last 3 days/);
});

test("activity can't be asked for further back than we have tracked", () => {
  assert.match(say("activity").title, /last 3 days/); // 7 isn't there yet
  assert.match(say("activity", { days: 20 }).description, /from 1 to 3/);
  assert.match(say("activity", {}, { ...DATA, activity: {} }).description, /only just begun/);
});

test("/player also finds other alliances and people who left, ours first", () => {
  const wide = { ...DATA, alliances: { 7: ["TWO", "Team *Two*", at(12)] }, others: [["20", "Billy Far", 55, 5e8, 7], ["21", "Mover", 45, 4e6, 7]],
    former: { 21: { name: "Old name", level: 40, power: 1, left: at(8), status: "alliance", alliance: { tag: "TWO", name: "Team Two" } }, 22: { name: "Gone Billy", level: 30, power: 3e6, left: at(9), status: "unlisted", alliance: null }, 23: { name: "Alone", level: 31, power: null, left: at(9), status: "none", alliance: null }, 1: { name: "Back again", level: 1, power: 1, left: at(2), status: "returned", alliance: null } } };
  assert.deepEqual(suggest(wide, "billy", true).map(c => c.name), ["Billy Two ops 50", "B\u0131lly ops 60", "Gone Billy (left us) ops 30", "Billy Far [TWO] ops 55"]);
  assert.deepEqual(suggest(wide, "billy").map(c => c.value), ["3", "1"]); // /activity stays ours
  assert.equal(suggest(wide, "", true).length, 3);
  const far = say("player", { name: "20" }, wide);
  assert.match(far.description, /^Alliance: \*\*\[TWO\] Team \\\*Two\\\*\*\*\nOps: \*\*55\*\*\nPower: \*\*500\.00M\*\*\n\nRoster as of/);
  assert.equal(far.url, "https://billylokhl.github.io/stfc-pro-dashboard/#roster?a=7&find=Billy%20Far"); assert.equal(far.seen, undefined);
  const moved = say("player", { name: "21" }, wide); // the newest name and numbers, and that they were ours
  assert.equal(moved.title, "Mover"); assert.match(moved.description, /TWO[^]*Ops: \*\*45[^]*Left us: <t:1799409600:D>\n\nRoster/);
  assert.match(say("player", { name: "22" }, wide).description, /account may be deleted[^]*Left us[^]*last we know/);
  assert.match(say("player", { name: "23" }, wide).description, /Alliance: \*\*None\*\*[^]*Power: \*\*Unknown/);
  assert.match(say("player", { name: "1" }, wide).description, /Admiral/); // back with us
  assert.match(say("activity", { days: 3, player: "20" }, wide).title, /No single member/);
});

test("one player's days are shown, and match the count", () => {
  const data = { ...DATA, today: "2027-01-12", days: { 1: "--qqqqqqasqa", 2: "--qqqqqqqqq-" } };
  assert.equal(strip(data, "1", 3), "🔵 Sun, Jan 10: Active, going by stfc.pro's streak\n⭕ Mon, Jan 11: Quiet\n🔵 Tue, Jan 12: Active");
  // Not seen today, so the last 3 days are the 9th to the 11th, and today is an extra line.
  assert.equal(strip(data, "2", 3).split("\n").length, 4); assert.match(strip(data, "2", 3), /⏳ Tue, Jan 12: Nothing yet, day not over$/);
  assert.equal(strip(data, "1", 10).split("\n\n")[0], "🔵🔵⭕ Jan 3 to Jan 5".replace("🔵🔵⭕", "⭕⭕⭕") + "\n⭕⭕⭕🔵🔵⭕🔵 Jan 6 to Jan 12");
  assert.match(say("activity", { days: 3, player: "1" }, data).description, /2 of the last 3 days\.\n\n🔵 Sun/);
  const six = { ...data, activity: Object.fromEntries([1, 2, 3, 4, 5, 6].map(d => [d, DATA.activity[3]])) };
  assert.match(say("activity", { player: "1" }, six).title, /last 6 days$/); assert.match(say("activity", {}, six).title, /last 3 days$/);
  assert.match(all(buttons(six, "activity", { player: "1" })), /"disabled":true,"label":"6 days"/);
  assert.equal(strip(DATA, "1", 3), ""); // nothing saved for them
});

test("the ten boxes add up, and nobody is rounded away", () => {
  assert.deepEqual(split([64, 9, 10]), [8, 1, 1]); // 7.7, 1.1 and 1.2
  assert.deepEqual(split([97, 1, 1, 1]), [7, 1, 1, 1]);
  assert.deepEqual(split([1, 1, 1]).sort(), [3, 3, 4]);
  assert.deepEqual(split([5]), [10]);
  for (let a = 1; a < 40; a++) for (let b = 1; b < 40; b++) { const got = split([a, b, 3]); assert.ok(got.every(n => n >= 1) && got[0] + got[1] + got[2] === 10); }
  assert.match(say("activity", { days: 3 }).description, /🟡{3}⭕{7}\n\n🟡 Some days: \*\*1\*\*\n⭕ Quiet: \*\*2\*\*\n/u);
});

test("days are suggested, and any other whole number still works", () => {
  const offer = text => suggestDays(DATA, text).map(c => c.value);
  assert.deepEqual(offer(""), [1, 3]); // tracked for 3 days
  assert.deepEqual(offer("2"), [2]);
  for (const bad of ["0", "91", "x", "-1", "1.5", "9"]) assert.deepEqual(offer(bad), []);
  const six = { ...DATA, activity: Object.fromEntries([1, 2, 3, 4, 5, 6].map(d => [d, DATA.activity[3]])) };
  assert.deepEqual(suggestDays(six, "").map(c => c.name), ["Last day", "Last 3 days", "Last 6 days"]);
  assert.match(all(buttons(DATA, "activity", {})), /"disabled":true,"label":"3 days","custom_id":"activity:3:"/); // the usual length
  assert.match(all(buttons(DATA, "activity", { player: "billy" })), /activity:1:1"/);
  assert.match(all(buttons(DATA, "progress", { days: 7, show: "left" })), /progress:14:left/); // tracked for 11 days, so 14 already covers everything
  assert.doesNotMatch(all(buttons(DATA, "progress", {})), /progress:30/); assert.match(all(buttons(DATA, "progress", { player: "1" })), /progress:1:1"/);
  assert.deepEqual([buttons(DATA, "player", { name: "1" }), buttons(DATA, "activity", { player: "nobody" }), buttons({ ...DATA, activity: {} }, "activity", {})], [[], [], []]);
});

test("old data says so", () => {
  assert.doesNotMatch(all(say("progress")), /older than usual/);
  assert.match(all(say("progress", {}, { ...DATA, as_of: at(10) })), /older than usual/);
});

test("the longest replies fit Discord's limits", () => {
  const name = "_".repeat(40), many = Array.from({ length: 100 }, (_, i) => String(i + 100));
  const full = { ...DATA, players: Object.fromEntries(many.map(i => [i, { name, level: 50, rank: "Agent", power: 1, joined: "2026-01-01" }])),
    changes: Array.from({ length: 500 }, () => [at(12), "name", "100", "✏️ " + "\\_".repeat(80), "_".repeat(40)]), activity: { 3: { off: many.slice(50).map(i => [i, "4"]), some: many.slice(0, 50).map(i => [i, "1"]), on: [], none: [] } } };
  for (const e of [say("progress", {}, full), say("progress", { show: "name" }, full), say("progress", { player: "100" }, full), say("player", { name: "100" }, full), say("activity", {}, full)]) {
    assert.ok((e.description || "").length <= 4096 && e.title.length <= 256);
    assert.ok(e.title.length + (e.description || "").length <= 6000);
  }
  const long = say("activity", {}, full).description, shown = long.split("__Days played")[0].split("Quiet for__")[1];
  assert.equal(shown.split("`").length % 2, 1); // no label is cut in half
  assert.equal((shown.split("`").length >> 1) + +shown.match(/and (\d+) more/)[1], 50);
  assert.ok(suggest(full, "").length <= 25);
});

test("only messages signed by Discord are answered, privately", async () => {
  const { publicKey, privateKey } = await crypto.subtle.generateKey("Ed25519", true, ["sign", "verify"]);
  const hex = b => Buffer.from(b).toString("hex"), env = { DISCORD_PUBLIC_KEY: hex(await crypto.subtle.exportKey("raw", publicKey)), SERVER_ID: "77" };
  const ask = async (what, { tamper, bare, signature } = {}) => {
    const body = JSON.stringify(what), time = "1800000000", signed = hex(await crypto.subtle.sign("Ed25519", privateKey, new TextEncoder().encode(time + body)));
    return worker.fetch(new Request("https://bot.test/", { method: "POST", body: body + (tamper ? " " : ""), headers: bare ? {} : { "X-Signature-Ed25519": signature ?? signed, "X-Signature-Timestamp": time } }), env);
  };
  const real = globalThis.fetch; let up = true;
  let read; globalThis.fetch = async address => (read = address, up) ? Response.json(DATA) : new Response("", { status: 503 });
  try {
    assert.deepEqual(await (await ask({ type: 1 })).json(), { type: 1 });
    for (const bad of [{ tamper: true }, { bare: true }, { signature: "zz" }, { signature: "00".repeat(64) }]) assert.equal((await ask({ type: 1 }, bad)).status, 401);
    const command = { type: 2, guild_id: "77", data: { name: "activity", options: [{ name: "days", value: 3 }] } };
    const got = (await (await ask(command)).json()).data;
    assert.equal(got.flags, 64); assert.deepEqual(got.allowed_mentions, { parse: [] }); assert.match(got.embeds[0].description, /1 of 3/);
    assert.deepEqual(got.components.at(-1).components, [{ type: 2, style: 5, label: "Open the dashboard", url: "https://billylokhl.github.io/stfc-pro-dashboard/#activity?view=simple&quiet=3" }]);
    assert.equal((await (await ask({ type: 2, guild_id: "77", data: { name: "player", options: [{ name: "name", value: "nobody" }] } })).json()).data.components.length, 1);
    assert.match(all(await (await ask({ ...command, guild_id: "78" })).json()), /not set up for this server/);
    env.SERVER_ID = "77, 78"; assert.match(all(await (await ask({ ...command, guild_id: "78" })).json()), /1 of 3/); // more than one
    assert.match(all(await (await ask({ ...command, guild_id: "7" })).json()), /not set up/); assert.match(all(await (await ask({ ...command, guild_id: undefined })).json()), /not set up/);
    const typed = await (await ask({ type: 4, guild_id: "77", data: { name: "player", options: [{ name: "name", value: "tw", focused: true }] } })).json();
    assert.deepEqual(typed, { type: 8, data: { choices: [{ name: "Billy Two ops 50", value: "3" }] } });
    const days = await (await ask({ type: 4, guild_id: "77", data: { name: "activity", options: [{ name: "days", value: "", focused: true }] } })).json();
    assert.deepEqual(days.data.choices.map(c => c.value), [1, 3]);
    const pressed = await (await ask({ type: 3, guild_id: "77", data: { custom_id: "activity:1:3" } })).json();
    assert.equal(pressed.type, 7); assert.match(pressed.data.embeds[0].title, /Billy Two: last 1 day$/);
    const stat = await (await ask({ type: 3, guild_id: "77", data: { custom_id: "progress:7:power" } })).json(); assert.match(stat.data.embeds[0].title, /^Power: most gained in the last 7 days$/);
    assert.equal(read, "https://billylokhl.github.io/stfc-pro-dashboard/data/answers.json");
    env.ANSWERS_URL = "https://example.com/answers.json"; await ask(command); assert.equal(read, env.ANSWERS_URL);
    up = false; assert.match(all(await (await ask(command)).json()), /1 of 3/); // still remembered
    env.ANSWERS_URL = "https://example.com/other.json"; assert.match(all(await (await ask(command)).json()), /can't reach the data/);
    assert.equal((await worker.fetch(new Request("https://bot.test/"), env)).status, 405);
  } finally { globalThis.fetch = real; }
});
