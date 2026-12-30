// Answers the dashboard's Discord commands. Runs on Cloudflare Workers, only when someone uses one.
// It looks things up in answers.json, which the tracker prepares after each check (record_answers in
// scripts/track.py), and never reads stfc.pro. Every reply is private to the person who asked.
//
// Settings, none of them secret:
//   DISCORD_PUBLIC_KEY  from the Discord app's General Information page
//   SERVER_ID           the one Discord server to answer
//   ANSWERS_URL         only for trying the bot on another copy of answers.json; leave it out otherwise
const SITE = "https://billylokhl.github.io/stfc-pro-dashboard/";
const GOLD = 0xc98500, PRIVATE = 64;
const UNITS = [["Qi", 1e18], ["Q", 1e15], ["T", 1e12], ["B", 1e9], ["M", 1e6], ["K", 1e3]];
const big = n => { for (const [u, v] of UNITS) if (n >= v * .999995) return (n / v).toFixed(2) + u; return String(n); };
const days = n => `${n} day${n === 1 ? "" : "s"}`, DAY = 864e5;
const when = (t, style) => `<t:${Math.floor(new Date(t) / 1000)}:${style}>`; // Discord shows it in the reader's own time zone
const clean = name => name.replace(/[\\*_~`|>[\]()#<:@-]/g, "\\$&"); // names are untrusted, and Discord formats some characters
// A name as a small gray label, to tell a row of them apart. Nothing inside one is formatted, so only its own mark has to go, and a space must not break it in two.
const label = name => `\`${name.replaceAll("`", "\u02cb").trim().replace(/\s+/g, "\u00a0") || "?"}\``;
// As on the page: "billy" finds Bılly.
const LOOKALIKE = { "ı": "i", "ø": "o", "đ": "d", "ð": "d", "ß": "b", "ł": "l", "æ": "ae", "œ": "oe", "þ": "p", "ħ": "h", "ŧ": "t" };
const plain = t => t.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/[ıøđðßłæœþħŧ]/g, c => LOOKALIKE[c]).trim();

// The alliance as ten boxes. Every group with someone in it gets at least one, and the rest go by size.
export function split(sizes) {
  const total = sizes.reduce((a, b) => a + b, 0), exact = sizes.map(n => n / total * 10), boxes = exact.map(x => x && Math.max(1, Math.floor(x)));
  const off = i => exact[i] - boxes[i], left = () => 10 - boxes.reduce((a, b) => a + b, 0);
  while (left()) { const step = Math.sign(left()); boxes[boxes.map((_, i) => i).filter(i => step > 0 ? boxes[i] : boxes[i] > 1).sort((a, b) => step * (off(b) - off(a)))[0]] += step; }
  return boxes;
}

// One player's days, oldest first. Few enough and each has its date and a word; more, and they are rows of a week.
const BOX = { a: "🟦", s: "🟦", q: "⚪", "-": "➖" }, WORD = { a: "Active", s: "Active, going by stfc.pro's streak", q: "Quiet", "-": "No data" };
const dated = (t, how) => new Date(t).toLocaleDateString("en-US", { timeZone: "UTC", ...how });
export function strip(data, id, n) {
  const all = data.days?.[id]; if (!all) return "";
  // The day in progress never counts against anyone, so it is an extra one unless they have played.
  const over = all.endsWith("a"), shown = all.slice(-(over ? n : n + 1)), today = +new Date(data.today), list = [...shown].map((s, i) => [today - (shown.length - 1 - i) * DAY, s]);
  if (list.length <= 8) return list.map(([t, s], i) => `${BOX[s]} ${dated(t, { weekday: "short", month: "short", day: "numeric" })}: ${i === list.length - 1 && s !== "a" ? "Nothing yet, day not over" : WORD[s]}`).join("\n");
  const rows = []; for (let i = list.length; i > 0; i -= 7) rows.unshift(list.slice(Math.max(0, i - 7), i));
  const day = t => dated(t, { month: "short", day: "numeric" });
  return `${rows.map(r => `${r.map(([, s]) => BOX[s]).join("")} ${day(r[0][0])}${r.length > 1 ? ` to ${day(r.at(-1)[0])}` : ""}`).join("\n")}\n\n${BOX.a} Active  ${BOX.q} Quiet  ${BOX["-"]} No data${over ? "" : ", or day not over"}`;
}

// As many whole lines as fit, and how many didn't.
function fit(lines, room) {
  const shown = []; let used = 0;
  for (const line of lines) { if (used + line.length + 1 > room) break; shown.push(line); used += line.length + 1; }
  return shown.join("\n") + (shown.length < lines.length ? `\nand ${lines.length - shown.length} more` : "");
}

// The lengths worth offering, as suggestions while typing and as buttons under a reply. Any other whole number still works.
const longest = data => Math.max(0, ...Object.keys(data.activity).map(Number)), usual = (most, one) => one ? Math.min(7, most) : [7, 3].find(d => d <= most) ?? most; // for one player, as much of the last week as there is
function lengths(data, command) {
  if (command === "activity") { const most = longest(data), good = [1, 3, 7, 14, 30].filter(d => d <= most); return good.includes(most) || good.length === 5 ? good : [...good, most].filter(Boolean).slice(-5); }
  const tracked = (new Date(data.as_of) - new Date(data.since)) / DAY, all = [1, 7, 14, 30, 90];
  return all.filter((d, i) => !i || all[i - 1] < tracked); // up to the first that covers everything
}

export function suggestDays(data, command, text) {
  const good = lengths(data, command), n = /^\d{1,2}$/.test(text) ? +text : 0, top = command === "activity" ? longest(data) : 90;
  const list = !text ? good : [...(n >= 1 && n <= top ? [n] : []), ...good.filter(d => d !== n && String(d).startsWith(text))];
  return list.map(d => ({ name: `Last ${days(d)}`.replace("Last 1 day", "Last day"), value: d }));
}

// Buttons that show the same thing over another length, so nobody has to type the command again.
export function buttons(data, command, options) {
  const rest = command === "changes" ? options.kind || "" : command === "activity" && options.player !== undefined ? find(data, options.player) : "";
  if (!["changes", "activity"].includes(command) || rest === null) return [];
  const now = options.days ?? (command === "changes" ? 7 : usual(longest(data), options.player !== undefined)), good = lengths(data, command);
  return good.length < 2 ? [] : [{ type: 1, components: good.map(d => ({ type: 2, style: d === now ? 1 : 2, disabled: d === now, label: days(d), custom_id: `${command}:${d}:${rest}` })) }];
}

// Lines of names, cut between names when there are too many.
function fitNames(lines, room) {
  const text = lines.join("\n"); if (text.length <= room) return text;
  const kept = text.slice(0, text.slice(0, room).lastIndexOf("`  `") + 1), count = t => t.split("`").length >> 1;
  return `${kept}\nand ${count(text) - count(kept)} more`;
}

function find(data, text) {
  if (Object.hasOwn(data.players, text)) return text; // picked from the suggestions, which carry the ID
  const q = plain(text), all = Object.entries(data.players), exact = all.filter(([, p]) => plain(p.name) === q), some = exact.length ? exact : q ? all.filter(([, p]) => plain(p.name).includes(q)) : [];
  return some.length === 1 ? some[0][0] : null;
}

export function suggest(data, text) {
  const q = plain(text), at = p => plain(p.name).indexOf(q);
  return Object.entries(data.players).filter(([, p]) => at(p) >= 0)
    .sort(([, a], [, b]) => (at(a) > 0) - (at(b) > 0) || a.name.localeCompare(b.name)).slice(0, 25)
    .map(([id, p]) => ({ name: `${p.name} (ops ${p.level})`.slice(0, 100), value: id }));
}

const notFound = text => ({ title: "No single member matches", description: `I couldn't tell who you mean by "${clean(text.slice(0, 60))}". Start typing a name and pick one from the list. Only current members are there.` });

function changes(data, { days: n = 7, kind }, now) {
  const from = now - n * DAY, began = +new Date(data.since), list = data.changes.filter(([t, k]) => +new Date(t) >= from && (!kind || k === kind));
  const what = { joined: "Joined", left: "Left", rank: "Rank changes", level: "Ops level changes", name: "Name changes" }[kind] || "Changes";
  return {
    title: `${what} in the last ${days(n)}`, url: `${SITE}#changes`,
    description: (began > from ? `Tracking began ${when(data.since, "D")}, so this covers less than ${days(n)}.\n\n` : "")
      + (list.length ? fit(list.map(([t, , , line]) => `${when(t, "d")} ${line}`), 3500) : "Nothing changed."),
  };
}

function player(data, { name }) {
  const id = find(data, name), p = data.players[id]; if (!p) return notFound(name);
  const theirs = data.changes.filter(c => c[2] === id);
  return {
    title: clean(p.name), url: `${SITE}#roster`,
    description: [`Ops: **${p.level}**`, `Rank: **${p.rank || "Unknown"}**`, `Power: **${big(p.power)}**`, ...(p.joined ? [`Joined: **${dated(p.joined, { year: "numeric", month: "long", day: "numeric" })}**`] : [])].join("\n")
      + `\n\n__Changes since ${new Date(data.since).toLocaleDateString("en-US", { timeZone: "America/Los_Angeles", month: "long", day: "numeric", year: "numeric" })}__\n${theirs.length ? fit(theirs.map(([t, , , line]) => `${when(t, "d")} ${line}`), 2000) : "None"}`,
  };
}

function activity(data, { days: asked, player: who }) {
  const url = `${SITE}#activity`, most = longest(data);
  if (!most) return { title: "Activity", url, description: "Tracking has only just begun. Try again after a full day." };
  const n = asked ?? usual(most, who !== undefined), groups = data.activity[n];
  if (!groups) return { title: "Activity", url, description: `We have tracked for ${days(most)} so far, so choose from 1 to ${most}.` };
  const note = "A sign, not proof: it shows whether a number only the player can raise went up.";
  if (who !== undefined) {
    const id = find(data, who); if (!id) return notFound(who);
    const [kind, [, figure]] = Object.entries(groups).flatMap(([k, list]) => list.filter(x => x[0] === id).map(x => [k, x]))[0];
    return { title: `${clean(data.players[id].name)}: last ${days(n)}`, url, footer: { text: `${note} Days are Pacific time.` }, description: `${{
      off: `Quiet. Last seen active ${figure.endsWith("+") ? `over ${days(parseInt(figure))}` : days(+figure)} ago${figure.endsWith("+") ? ", or not since we began tracking them" : ""}.`,
      some: `Played on ${figure.endsWith("+") ? `at least ${parseInt(figure)}` : figure} of the last ${days(n)}.`,
      on: `${n === 1 ? "Active" : "Played every day"}. Active streak: ${figure} ${figure === "1" ? "day" : "days"}.`,
      none: "Not sure yet. They joined too recently, or stfc.pro's data for them is out of date.",
    }[kind]}\n\n${strip(data, id, n)}`.trim() };
  }
  const total = Object.values(groups).reduce((sum, list) => sum + list.length, 0);
  const rows = [["on", "🟦", n === 1 ? "Active" : "Every day"], ["some", "🟨", "Some days"], ["off", "⚪", "Quiet"], ["none", "➖", "Not sure yet"]].filter(([k]) => groups[k].length);
  // Names that share a number share a line. Discord's phone and tablet apps put columns one under the other, with no space between.
  const named = (k, title, amount) => {
    const by = new Map(); for (const [id, f] of groups[k]) by.set(f, [...(by.get(f) || []), label(data.players[id].name)]);
    const lines = [...by].sort(([a], [b]) => (parseInt(a) - parseInt(b)) * (k === "off" ? -1 : 1)).map(([f, who]) => `**${amount(f)}**  ${who.join("  ")}`);
    return lines.length ? `\n\n${title}\n${fitNames(lines, 1600)}` : "";
  };
  const boxes = split(rows.map(([k]) => groups[k].length));
  return {
    title: `Activity over the last ${days(n)}`, url,
    description: `**${groups.on.length + groups.some.length} of ${total} members active**\n\n${rows.map(([, box], i) => box.repeat(boxes[i])).join("")}\n\n${rows.map(([k, box, title]) => `${box} ${title}: **${groups[k].length}**`).join("\n")}${named("off", "__Quiet for__", f => f === "1" ? "1 day" : `${f} days`)}${named("some", `__Days played, out of ${n}__`, f => f)}`, footer: { text: note },
  };
}

export function answer(data, command, options, now = Date.now()) {
  const made = { changes, player, activity }[command]?.(data, options, now) || { title: "I don't know that command" };
  const late = now - new Date(data.as_of) > DAY ? " This is older than usual, so something may be wrong." : "";
  // Everything is one text with blank lines in it, because Discord's phone and tablet apps drop the space between fields.
  return { color: GOLD, ...made, description: `${made.description || ""}\n\nRoster as of ${when(data.as_of, "f")}.${late}`.trim() };
}

// Only Discord can sign with the key that matches ours. Anything else is refused, as Discord requires.
async function fromDiscord(request, body, key) {
  const bytes = hex => Uint8Array.from(hex?.match(/^(?:[\da-f]{2})+$/i) ? hex.match(/../g) : [], b => parseInt(b, 16));
  const signature = bytes(request.headers.get("X-Signature-Ed25519")), time = request.headers.get("X-Signature-Timestamp");
  if (signature.length !== 64 || !time) return false;
  const publicKey = await crypto.subtle.importKey("raw", bytes(key), { name: "Ed25519" }, false, ["verify"]);
  return crypto.subtle.verify("Ed25519", publicKey, signature, new TextEncoder().encode(time + body));
}

async function load(address) {
  // Kept for five minutes, so a burst of questions is one download.
  const r = await fetch(address || `${SITE}data/answers.json`, { signal: AbortSignal.timeout(2000), cf: { cacheTtl: 300, cacheEverything: true } });
  if (!r.ok) throw new Error(`answers.json: ${r.status}`);
  return r.json();
}

// 4 is a new reply. 7 changes the reply whose button was pressed.
const reply = (embed, components = [], type = 4) => Response.json({ type, data: { flags: PRIVATE, allowed_mentions: { parse: [] }, embeds: [embed], components } });

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("This address answers Discord commands.", { status: 405 });
    const body = await request.text();
    if (!await fromDiscord(request, body, env.DISCORD_PUBLIC_KEY)) return new Response("Not signed by Discord", { status: 401 });
    const asked = JSON.parse(body), typing = asked.type === 4;
    if (asked.type === 1) return Response.json({ type: 1 }); // Discord checking that we are here
    if (env.SERVER_ID && asked.guild_id !== env.SERVER_ID) return typing ? Response.json({ type: 8, data: { choices: [] } }) : reply({ color: GOLD, title: "I only answer in one server" });
    let given = asked.data?.options || [], command = asked.data?.name;
    const pressed = asked.type === 3;
    if (pressed) {
      const [name, length, rest] = asked.data.custom_id.split(":");
      command = name; given = [{ name: "days", value: +length }, ...(rest ? [{ name: name === "changes" ? "kind" : "player", value: rest }] : [])];
    }
    const options = Object.fromEntries(given.map(o => [o.name, o.value])), typed = given.find(o => o.focused);
    try {
      const data = await load(env.ANSWERS_URL);
      if (typing) return Response.json({ type: 8, data: { choices: (typed?.name === "days" ? suggestDays(data, command, String(typed.value).trim()) : suggest(data, String(typed?.value ?? ""))) } });
      return reply(answer(data, command, options), buttons(data, command, options), pressed ? 7 : 4);
    } catch (e) {
      console.error(e.message);
      return typing ? Response.json({ type: 8, data: { choices: [] } }) : reply({ color: GOLD, title: "I can't reach the data right now", description: `Try again in a few minutes, or open the [dashboard](${SITE}).` });
    }
  },
};
