// Answers the dashboard's Discord commands. Runs on Cloudflare Workers, only when someone uses one.
// It looks things up in answers.json, which the tracker prepares after each check (record_answers in
// scripts/track.py), and never reads stfc.pro. Every reply is private to the person who asked.
//
// Settings, none of them secret:
//   DISCORD_PUBLIC_KEY  from the Discord app's General Information page
//   SERVER_ID           the Discord servers to answer, separated by commas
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
const plain = t => /^[\x20-\x7e]*$/.test(t) ? t.toLowerCase().trim() : t.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/[ıøđðßłæœþħŧ]/g, c => LOOKALIKE[c]).trim();

// The alliance as ten boxes. Every group with someone in it gets at least one, and the rest go by size.
export function split(sizes) {
  const total = sizes.reduce((a, b) => a + b, 0), exact = sizes.map(n => n / total * 10), boxes = exact.map(x => x && Math.max(1, Math.floor(x)));
  const off = i => exact[i] - boxes[i], left = () => 10 - boxes.reduce((a, b) => a + b, 0);
  while (left()) { const step = Math.sign(left()); boxes[boxes.map((_, i) => i).filter(i => step > 0 ? boxes[i] : boxes[i] > 1).sort((a, b) => step * (off(b) - off(a)))[0]] += step; }
  return boxes;
}

// Marks as on the dashboard: full, and hollow for quiet, so color is never the only sign. Round, because squares on
// neighboring lines run together on Windows, where a dash is also too dark to see.
// One player's days, oldest first. Few enough and each has its date and a word; more, and they are rows of a week.
const BOX = { a: "🔵", s: "🔵", q: "⭕", "-": "❔", today: "⏳" }, WORD = { a: "Active", s: "Active, going by stfc.pro's streak", q: "Quiet", "-": "No data", today: "Nothing yet, day not over" };
// Written out, because the built-in formatter alone can use up the 10 ms the free plan allows.
const MONTHS = "January February March April May June July August September October November December".split(" "), WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const short = t => { const d = new Date(t); return `${MONTHS[d.getUTCMonth()].slice(0, 3)} ${d.getUTCDate()}`; }, long = t => { const d = new Date(t); return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}, ${d.getUTCFullYear()}`; };
export function strip(data, id, n) {
  const all = data.days?.[id]; if (!all) return "";
  // The day in progress never counts against anyone, so it is an extra one unless they have played.
  const over = all.endsWith("a"), shown = all.slice(-(over ? n : n + 1)), today = +new Date(data.today), list = [...shown].map((s, i) => [today - (shown.length - 1 - i) * DAY, i === shown.length - 1 && s !== "a" ? "today" : s]);
  if (list.length <= 8) return list.map(([t, s]) => `${BOX[s]} ${WEEKDAYS[new Date(t).getUTCDay()]}, ${short(t)}: ${WORD[s]}`).join("\n");
  const rows = []; for (let i = list.length; i > 0; i -= 7) rows.unshift(list.slice(Math.max(0, i - 7), i));
  return `${rows.map(r => `${r.map(([, s]) => BOX[s]).join("")} ${short(r[0][0])}${r.length > 1 ? ` to ${short(r.at(-1)[0])}` : ""}`).join("\n")}\n\n${["a", "q", "-", "today"].filter(k => shown.includes(k) || k === "today" && !over).map(k => `${BOX[k]} ${k === "today" ? "Day not over" : WORD[k]}`).join("  ")}`;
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
  const tracked = (new Date(data.as_of) - new Date(data.since)) / DAY;
  return GAIN_DAYS.filter((d, i) => !i || GAIN_DAYS[i - 1] < tracked); // up to the first that covers everything
}

export function suggestDays(data, text) { // for /activity; /progress has a fixed list
  const good = lengths(data, "activity"), n = /^\d{1,2}$/.test(text) ? +text : 0;
  const list = !text ? good : [...(n >= 1 && n <= longest(data) ? [n] : []), ...good.filter(d => d !== n && String(d).startsWith(text))];
  return list.map(d => ({ name: `Last ${days(d)}`.replace("Last 1 day", "Last day"), value: d }));
}

// Buttons that show the same thing over another length, so nobody has to type the command again.
export function buttons(data, command, options) {
  const rest = options.player !== undefined ? find(data.players, options.player) : options.show || "";
  if (!["progress", "activity"].includes(command) || rest === null) return [];
  const chosen = options.days ?? (command === "progress" ? 7 : usual(longest(data), options.player !== undefined)), good = lengths(data, command);
  return good.length < 2 ? [] : [{ type: 1, components: good.map(d => ({ type: 2, style: d === chosen ? 1 : 2, disabled: d === chosen, label: days(d), custom_id: `${command}:${d}:${rest}` })) }];
}

// Lines of names, cut between names when there are too many.
function fitNames(lines, room) {
  const text = lines.join("\n"); if (text.length <= room) return text;
  const kept = text.slice(0, text.slice(0, room).lastIndexOf("`  `") + 1), count = t => t.split("`").length >> 1;
  return `${kept}\nand ${count(text) - count(kept)} more`;
}

// Everyone /player knows: our members, then those who left us, then the other alliances the dashboard follows.
function everyone(data) {
  const all = { ...data.players };
  for (const [id, name, level, power, a] of data.others || []) all[id] ??= { name, level, power, in: data.alliances[a] || [] };
  for (const [id, f] of Object.entries(data.former || {})) if (!Object.hasOwn(data.players, id)) {
    const now = all[id], away = f.status === "alliance" && f.alliance;
    all[id] = { name: now?.name ?? f.name, level: now?.level ?? f.level, power: now?.power ?? f.power, left: f.left, status: now ? "alliance" : f.status, in: now?.in ?? (away ? [away.tag, away.name] : null) };
  }
  return all;
}
const tagged = p => p.in?.[0] ? ` [${p.in[0]}]` : p.left ? " (left us)" : "", whose = p => p.left ? 1 : p.in ? 2 : 0;

function find(people, text) {
  if (Object.hasOwn(people, text)) return text; // picked from the suggestions, which carry the ID
  const q = plain(text), all = Object.entries(people), exact = all.filter(([, p]) => plain(p.name) === q), some = exact.length ? exact : q ? all.filter(([, p]) => plain(p.name).includes(q)) : [];
  return some.length === 1 ? some[0][0] : null;
}

export function suggest(data, text, wide = false) {
  const q = plain(text), some = [];
  const people = wide && q.length > 1 ? everyone(data) : data.players; // one letter fits hundreds, so only ours
  for (const [id, p] of Object.entries(people)) { const at = plain(p.name).indexOf(q); if (at >= 0) some.push({ id, p, key: `${whose(p)}${at > 0 ? 1 : 0}${p.name}` }); }
  return some.sort((a, b) => a.key < b.key ? -1 : 1).slice(0, 25) // ours first, then names that begin with it
    .map(({ id, p }) => ({ name: `${p.name.slice(0, 70)}${tagged(p)} ops ${p.level}`.slice(0, 100), value: id }));
}

const notFound = (text, who) => ({ title: "No single member matches", description: `I couldn't tell who you mean by "${clean(text.slice(0, 60))}". Start typing a name and pick one from the list. ${who}` });

// Must match GAINED in the tracker, in order.
const GAINED = { power: "Power", hostiles_destroyed: "Hostiles destroyed", hostile_damage: "Hostile damage", helps: "Helps", missions: "Missions complete", mined: "Resources mined", raided: "Resources raided",
  rss_contributed: "RSS contributed", assessment: "Assessment", arena: "Arena rating", prestige: "Prestige", ships_destroyed: "Player ships destroyed", player_damage: "Player damage", power_destroyed: "Player power destroyed" };
const KEYS = Object.keys(GAINED), GAIN_DAYS = [1, 7, 14, 30, 90], NEWS = { joined: "Who joined", left: "Who left", level: "Ops levels", rank: "Rank changes", name: "Name changes" };
const amount = n => (n > 0 ? "+" : n < 0 ? "\u2212" : "") + (Math.abs(n) < 1e5 ? String(+Math.abs(n).toFixed(2)).replace(/\B(?=(\d{3})+$)/g, ",") : big(Math.abs(n)));
const now = n => n < 1e5 ? amount(n).replace("+", "") : big(n);

function progress(data, { days: n = 7, show, player: who }, time) {
  if (!GAIN_DAYS.includes(n)) return { title: "Progress", description: `Choose one of these: ${GAIN_DAYS.map(d => days(d)).join(", ")}.` };
  const from = time - n * DAY, note = +new Date(data.since) > from ? `Tracking began ${when(data.since, "D")}, so this covers less than ${days(n)}.\n\n` : "";
  const news = data.changes.filter(([t]) => +new Date(t) >= from), gains = data.gains?.[n] || {};
  const dated = list => list.map(([t, , , line]) => `${when(t, "d")} ${line}`), page = [1, 7, 30, 90].find(d => d >= n), chart = stat => `${SITE}#progress?stat=${stat}&as=amount&days=${page}`;
  // Whoever gained the most of one stat.
  const top = (key, count) => Object.entries(gains).map(([id, row]) => [data.players[id], row[KEYS.indexOf(key)]]).filter(([p, v]) => p && v > 0).sort((a, b) => b[1] - a[1]).slice(0, count);
  if (who !== undefined) {
    const id = find(data.players, who), p = data.players[id]; if (!p) return notFound(who, "Only our current members are there.");
    const theirs = news.filter(c => c[2] === id), row = gains[id] || [], moved = KEYS.map((k, i) => row[i] ? `${GAINED[k]}: **${amount(row[i])}**, now ${now(data.now[id][i])}` : "").filter(Boolean);
    return { title: `${clean(p.name)}: what changed in the last ${days(n)}`, url: chart("power"),
      description: note + [theirs.length && `__News__\n${fit(dated(theirs), 1200)}`, `__Stats__\n${moved.length ? moved.join("\n") : "Nothing moved."}`].filter(Boolean).join("\n\n") };
  }
  if (Object.hasOwn(NEWS, show ?? "")) {
    const list = news.filter(c => c[1] === show);
    return { title: `${NEWS[show]}: last ${days(n)}`, url: `${SITE}#changes?type=${show}`, description: note + (list.length ? fit(dated(list), 3500) : "Nothing changed.") };
  }
  if (Object.hasOwn(GAINED, show ?? "")) {
    const all = top(show, Infinity), total = Object.keys(data.players).length, fell = Object.values(gains).filter(row => row[KEYS.indexOf(show)] < 0).length;
    return { title: `${GAINED[show]}: most gained in the last ${days(n)}`, url: chart(show),
      description: note + (all.length ? `${all.slice(0, 10).map(([p, v], i) => `**${i + 1}.** ${label(p.name)} **${amount(v)}**`).join("\n")}\n\n${all.length} of ${total} members gained.${fell ? ` ${fell} went down.` : ""}` : "Nobody gained any.") };
  }
  // Everything at once, briefly. Names are as they are now, and each person is listed once.
  const some = kind => [...new Set(news.filter(c => c[1] === kind).map(c => c[2]))].filter(id => data.players[id]).map(id => [data.players[id], news.filter(c => c[1] === kind && c[2] === id).map(c => String(c[4] ?? "?")).reverse()]); // with what it was before, oldest first
  const levels = some("level"), renamed = some("name");
  const people = [fit(news.filter(c => ["joined", "left", "rank"].includes(c[1])).map(c => c[3]), 900), levels.length && `🔷 Leveled up\n${fitNames([levels.map(([p, was]) => label(`${p.name} ${was[0]}→${p.level}`)).join("  ")], 700)}`,
    renamed.length && `✏️ New name\n${fit(renamed.map(([p, was]) => [...was, p.name].map(label).join(" → ")), 900)}`].filter(Boolean);
  const best = ["power", "hostiles_destroyed", "power_destroyed", "helps"].map(k => [k, top(k, 3)]).filter(([, list]) => list.length).map(([k, list]) => `**${GAINED[k]}**\n${list.map(([p, v]) => `${label(p.name)} ${amount(v)}`).join("\n")}`);
  return { title: `What's new in the last ${days(n)}`, url: `${SITE}#changes`,
    description: `${note}__Members__\n${people.join("\n\n") || "No changes."}\n\n__Most gained__\n${best.join("\n\n") || "Nothing moved."}` };
}

function player(data, { name }) {
  const people = everyone(data), id = find(people, name), p = people[id]; if (!p) return notFound(name, "It has our members, people who left us, and the larger alliances on our server.");
  if (whose(p)) return outsider(data, p);
  const theirs = data.changes.filter(c => c[2] === id);
  return {
    title: clean(p.name), url: `${SITE}#roster?find=${encodeURIComponent(p.name)}`,
    description: [`Ops: **${p.level}**`, `Rank: **${p.rank || "Unknown"}**`, `Power: **${big(p.power)}**`, ...(p.joined ? [`Joined: **${long(p.joined)}**`] : [])].join("\n")
      + `\n\n__Changes__ since ${when(data.since, "D")}\n${theirs.length ? fit(theirs.map(([t, , , line]) => `${when(t, "d")} ${line}`), 2000) : "None"}`,
  };
}

// Someone in another alliance, or who left ours. We know less about them.
function outsider(data, p) {
  const [tag, name, seen] = p.in || [], place = Object.keys(data.alliances || {}).find(a => data.alliances[a] === p.in);
  const where = p.in ? `[${clean(tag || "?")}] ${clean(name || "")}`.trim() : { none: "None", unlisted: "Not on stfc.pro, so the account may be deleted", returned: "Not known yet", waiting: "Not known yet" }[p.status] || "Not known";
  return {
    title: clean(p.name), url: place ? `${SITE}#roster?a=${place}&find=${encodeURIComponent(p.name)}` : `${SITE}#former-members`, seen,
    description: [`Alliance: **${where}**`, `Ops: **${p.level}**`, `Power: **${p.power == null ? "Unknown" : big(p.power)}**`, ...(p.left ? [`Left us: ${when(p.left, "D")}`] : [])].join("\n")
      + (p.left && !place ? "\n\nOps and power are the last we know." : ""),
  };
}

function activity(data, { days: asked, player: who }) {
  const most = longest(data), url = `${SITE}#activity${asked || most ? `?view=simple&quiet=${asked ?? usual(most, who !== undefined)}` : ""}`;
  if (!most) return { title: "Activity", url, description: "Tracking has only just begun. Try again after a full day." };
  const n = asked ?? usual(most, who !== undefined), groups = data.activity[n];
  if (!groups) return { title: "Activity", url, description: `We have tracked for ${days(most)} so far, so choose from 1 to ${most}.` };
  const note = "A sign, not proof: it shows whether a number only the player can raise went up.";
  if (who !== undefined) {
    const id = find(data.players, who); if (!id) return notFound(who, "Only our current members are there.");
    const [kind, [, figure]] = Object.entries(groups).flatMap(([k, list]) => list.filter(x => x[0] === id).map(x => [k, x]))[0];
    return { title: `${clean(data.players[id].name)}: last ${days(n)}`, url, footer: { text: `${note} Days are Pacific time.` }, description: `${{
      off: `Quiet. Last seen active ${figure.endsWith("+") ? `over ${days(parseInt(figure))}` : days(+figure)} ago${figure.endsWith("+") ? ", or not since we began tracking them" : ""}.`,
      some: `Played on ${figure.endsWith("+") ? `at least ${parseInt(figure)}` : figure} of the last ${days(n)}.`,
      on: `${n === 1 ? "Active" : "Played every day"}. Active streak: ${figure} ${figure === "1" ? "day" : "days"}.`,
      none: "Not sure yet. They joined too recently, or stfc.pro's data for them is out of date.",
    }[kind]}\n\n${strip(data, id, n)}`.trim() };
  }
  const total = Object.values(groups).reduce((sum, list) => sum + list.length, 0);
  const rows = [["on", "🔵", n === 1 ? "Active" : "Every day"], ["some", "🟡", "Some days"], ["off", "⭕", "Quiet"], ["none", "❔", "Not sure yet"]].filter(([k]) => groups[k].length);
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
  const made = { progress, player, activity }[command]?.(data, options, now) || { title: "I don't know that command" };
  const { seen = data.as_of, ...shown } = made, late = now - new Date(seen) > DAY ? " This is older than usual, so something may be wrong." : "";
  // Everything is one text with blank lines in it, because Discord's phone and tablet apps drop the space between fields.
  return { color: GOLD, ...shown, description: `${shown.description || ""}\n\nRoster as of ${when(seen, "f")}.${late}`.trim() };
}

// Only Discord can sign with the key that matches ours. Anything else is refused, as Discord requires.
async function fromDiscord(request, body, key) {
  const bytes = hex => Uint8Array.from(hex?.match(/^(?:[\da-f]{2})+$/i) ? hex.match(/../g) : [], b => parseInt(b, 16));
  const signature = bytes(request.headers.get("X-Signature-Ed25519")), time = request.headers.get("X-Signature-Timestamp");
  if (signature.length !== 64 || !time) return false;
  const publicKey = await crypto.subtle.importKey("raw", bytes(key), { name: "Ed25519" }, false, ["verify"]);
  return crypto.subtle.verify("Ed25519", publicKey, signature, new TextEncoder().encode(time + body));
}

let kept; // the last copy read, while this instance lasts
async function load(address) {
  if (kept && kept.address === address && Date.now() - kept.at < 300_000) return kept.data;
  // Kept for five minutes, so a burst of questions is one download.
  const r = await fetch(address || `${SITE}data/answers.json`, { signal: AbortSignal.timeout(2000), cf: { cacheTtl: 300, cacheEverything: true } });
  if (!r.ok) throw new Error(`answers.json: ${r.status}`);
  kept = { address, at: Date.now(), data: await r.json() };
  return kept.data;
}

// 4 is a new reply. 7 changes the reply whose button was pressed. Every reply ends with a button to the same thing on the dashboard.
const reply = (embed, components = [], type = 4) => Response.json({ type, data: { flags: PRIVATE, allowed_mentions: { parse: [] }, embeds: [embed],
  components: [...components, { type: 1, components: [{ type: 2, style: 5, label: "Open the dashboard", url: embed.url?.length <= 512 ? embed.url : SITE }] }] } }); // Discord's limit for a button's address

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("This address answers Discord commands.", { status: 405 });
    const body = await request.text();
    if (!await fromDiscord(request, body, env.DISCORD_PUBLIC_KEY)) return new Response("Not signed by Discord", { status: 401 });
    const asked = JSON.parse(body), typing = asked.type === 4;
    if (asked.type === 1) return Response.json({ type: 1 }); // Discord checking that we are here
    if (env.SERVER_ID && !env.SERVER_ID.split(",").some(id => id.trim() === asked.guild_id)) return typing ? Response.json({ type: 8, data: { choices: [] } }) : reply({ color: GOLD, title: "I'm not set up for this server" });
    let given = asked.data?.options || [], command = asked.data?.name;
    const pressed = asked.type === 3;
    if (pressed) {
      const [name, length, rest] = asked.data.custom_id.split(":");
      command = name; given = [{ name: "days", value: +length }, ...(rest ? [{ name: /^\d+$/.test(rest) ? "player" : "show", value: rest }] : [])];
    }
    const options = Object.fromEntries(given.map(o => [o.name, o.value])), typed = given.find(o => o.focused);
    try {
      const data = await load(env.ANSWERS_URL);
      if (typing) return Response.json({ type: 8, data: { choices: (typed?.name === "days" ? suggestDays(data, String(typed.value).trim()) : suggest(data, String(typed?.value ?? ""), command === "player")) } });
      return reply(answer(data, command, options), buttons(data, command, options), pressed ? 7 : 4);
    } catch (e) {
      console.error(e.message);
      return typing ? Response.json({ type: 8, data: { choices: [] } }) : reply({ color: GOLD, title: "I can't reach the data right now", description: `Try again in a few minutes, or open the [dashboard](${SITE}).` });
    }
  },
};
