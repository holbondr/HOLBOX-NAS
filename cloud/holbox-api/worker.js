// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Holbox NAS – serverová část na Cloudflare: Pages Functions (advanced mode _worker.js) v projektu holbox-web,
// běží pro všechny cesty (_routes.json: přesměrování www), statický web vrací env.ASSETS; databáze D1 „holbox“ (vazba DB), tajné hodnoty ADMIN_TOKEN a SALT.
//
// Zprávy autorovi („💬 Napsat autorovi“ v NASu):
//   POST /api/feedback          {nas_id, text, contact?, info?, lang?, thread?, secret?}  → nové vlákno / další zpráva
//   POST /api/feedback/thread   {thread, secret}                                       → zprávy jednoho vlákna (NAS)
//   POST /api/feedback/status   {threads: [{thread, secret}]}                         → poslední odpověď autora (NAS, hodinově)
//   POST /api/feedback/delete   {thread, secret}                                       → uživatel smaže svou konverzaci ze serveru
//   POST /api/feedback/diag     {thread, secret, data, size}                           → diagnostika k vláknu (gzip+base64, jen když ji
//                               uživatel zaškrtne; zakrytá už v NASu; maže se po 30 dnech a se zprávou)
// Správa (Node-RED, hlavička Authorization: Bearer ADMIN_TOKEN):
//   GET  /api/admin/threads     → vlákna se zprávami (nejnovější nahoře)
//   POST /api/admin/reply       {thread, text}
//   POST /api/admin/read        {thread}
//   POST /api/admin/close       {thread, closed: true|false}
//   POST /api/admin/delete      {thread}
//   POST /api/admin/delete_nas  {nas_id}   – žádost o výmaz: všechny konverzace jednoho NASu
//   GET  /api/admin/diag?id=N   → text diagnostiky (rozbalený)
// Statistika: GET /download/<iso> → počítá stažení (bez IP, denní otisk) a přesměruje na R2; POST /api/stats/ping (NAS 4×/den – 1 řádek za NAS a den, čas posledního hlášení);
//   POST /api/stats/visit {p, r} (stránka webu po načtení, bez cookies) – návštěvník = denní otisk, druhý den se zahodí;
//   GET /api/stats (Bearer ADMIN_TOKEN, Node-RED) – souhrny po městech (poloha podle IP, ~5 km).
// Soukromí: IP se neukládá (jen denní otisk pro omezení počtu zpráv), vlákna starší než 12 měsíců se mažou.

const MAX_TEXT = 4000, MAX_CONTACT = 200, MAX_INFO = 3000, KEEP_MS = 365 * 86400e3;
const MAX_DIAG = 700000, DIAG_KEEP_MS = 30 * 86400e3;       // base64 gzipu (D1 drží do 2 MB na hodnotu)

const json = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
const bad = (msg, status = 400) => json({ error: msg }, status);

async function sha256(s) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
}
const rnd = n => [...crypto.getRandomValues(new Uint8Array(n))].map(x => x.toString(16).padStart(2, "0")).join("");
function same(a, b) {                                   // porovnání bez úniku času
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
const clean = (s, max) => String(s ?? "").replace(/\u0000/g, "").trim().slice(0, max);

async function body(req) {
  if (!(req.headers.get("content-type") || "").includes("application/json")) throw new Error("čekám JSON");
  const t = await req.text();
  if (t.length > 20000) throw new Error("příliš velký požadavek");
  const d = JSON.parse(t);
  if (!d || typeof d !== "object" || Array.isArray(d)) throw new SyntaxError("čekám objekt JSON");
  return d;
}

let schemaReady = false;                                 // tabulky stačí ověřit jednou za běh instance
async function schema(db) {
  if (schemaReady) return;
  await db.batch([
    db.prepare(`CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, secret_hash TEXT NOT NULL, nas_id TEXT,
      created INTEGER, updated INTEGER, contact TEXT, info TEXT, country TEXT, lang TEXT,
      unread INTEGER DEFAULT 1, closed INTEGER DEFAULT 0, last_from TEXT)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, thread TEXT NOT NULL,
      t INTEGER NOT NULL, sender TEXT NOT NULL, text TEXT NOT NULL)`),
    db.prepare(`CREATE INDEX IF NOT EXISTS messages_thread ON messages(thread, t)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS ratelimit (k TEXT PRIMARY KEY, n INTEGER, reset INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS diag (id INTEGER PRIMARY KEY AUTOINCREMENT, thread TEXT NOT NULL, t INTEGER NOT NULL,
      size INTEGER, data TEXT NOT NULL)`),
    db.prepare(`CREATE INDEX IF NOT EXISTS diag_thread ON diag(thread, t)`),
    // statistika: stažení ISO (1 zařízení = 1× za den a verzi) a běžící NASy (náhodné číslo instalace, 1 řádek za den)
    db.prepare(`CREATE TABLE IF NOT EXISTS dl (day TEXT, version TEXT, dev TEXT, country TEXT, region TEXT, city TEXT,
      lat REAL, lon REAL, PRIMARY KEY (day, version, dev))`),
    db.prepare(`CREATE TABLE IF NOT EXISTS active (day TEXT, sid TEXT, version TEXT, country TEXT, region TEXT, city TEXT,
      lat REAL, lon REAL, PRIMARY KEY (day, sid))`),
    db.prepare(`CREATE INDEX IF NOT EXISTS active_sid ON active(sid)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS counters (k TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0)`),
    // návštěvy webu: 1 řádek = návštěvník × stránka × den (otisk jen ten den); visits_day = počet návštěvníků za den
    db.prepare(`CREATE TABLE IF NOT EXISTS visits (day TEXT, dev TEXT, page TEXT, lang TEXT, country TEXT, ref TEXT,
      PRIMARY KEY (day, dev, page))`),
    db.prepare(`CREATE TABLE IF NOT EXISTS visits_day (day TEXT PRIMARY KEY, uniq INTEGER NOT NULL)`),
    // trvalý souhrn návštěvníků po zemích (nemaže se; jen součty, žádné otisky); města jen 30 dní (tabulka visits)
    db.prepare(`CREATE TABLE IF NOT EXISTS visit_countries (country TEXT PRIMARY KEY, n INTEGER NOT NULL)`),
    // vlastní síť autora: otisk veřejné adresy, ze které se ptá Node-RED (ne adresa samotná) – návštěvy a stažení z ní se nepočítají
    db.prepare(`CREATE TABLE IF NOT EXISTS own_net (k TEXT PRIMARY KEY, t INTEGER NOT NULL)`),
  ]);
  // čas posledního hlášení (ms) – pro „běží teď“; starší tabulka sloupec nemá → doplnit (chyba = už existuje)
  try { await db.prepare("ALTER TABLE active ADD COLUMN ts INTEGER").run(); } catch (e) { /* už je */ }
  // návštěvy: přibližné místo (město ~5 km od Cloudflare, jako u stažení) pro mapu návštěv – od 6. 12. 2026
  for (const c of ["region TEXT", "city TEXT", "lat REAL", "lon REAL"])
    try { await db.prepare("ALTER TABLE visits ADD COLUMN " + c).run(); } catch (e) { /* už je */ }
  schemaReady = true;
}

async function limited(db, key, max, windowMs) {        // atomicky: jeden příkaz (upsert) vrátí nový stav
  const now = Date.now();
  const r = await db.prepare(`INSERT INTO ratelimit (k, n, reset) VALUES (?1, 1, ?2)
    ON CONFLICT(k) DO UPDATE SET n = CASE WHEN reset < ?3 THEN 1 ELSE n + 1 END,
                                 reset = CASE WHEN reset < ?3 THEN ?2 ELSE reset END
    RETURNING n`).bind(key, now + windowMs, now).first();
  return !!r && r.n > max;
}

async function ipKey(req, env) {                        // IPv6 jen /64 (jedna domácnost), k tomu denní sůl
  let ip = req.headers.get("cf-connecting-ip") || "";
  if (ip.includes(":")) ip = ip.split(":").slice(0, 4).join(":");
  return sha256(ip + new Date().toISOString().slice(0, 10) + env.SALT);
}

async function ownKey(req, env) {                       // stálý otisk adresy (bez dne) – jen pro poznání sítě autora
  let ip = req.headers.get("cf-connecting-ip") || "";
  if (ip.includes(":")) ip = ip.split(":").slice(0, 4).join(":");
  return sha256("own:" + ip + env.SALT);
}
const OWN_DAYS = 30;                                     // adresa, ze které se Node-RED 30 dní neptal, už se nebere jako vlastní
async function isOwn(req, env) {
  try {
    return !!(await env.DB.prepare("SELECT 1 FROM own_net WHERE k = ? AND t > ?").bind(await ownKey(req, env), Date.now() - OWN_DAYS * 864e5).first());
  } catch (e) { return false; }
}

async function threadAuth(db, id, secret) {
  if (!/^[a-f0-9]{16}$/.test(String(id || "")) || !/^[a-f0-9]{64}$/.test(String(secret || ""))) return null;
  const t = await db.prepare("SELECT * FROM threads WHERE id = ?").bind(id).first();
  if (!t || !same(t.secret_hash, await sha256(secret))) return null;
  return t;
}

async function messagesOf(db, id) {
  const r = await db.prepare("SELECT t, sender, text FROM messages WHERE thread = ? ORDER BY t, id").bind(id).all();
  return r.results || [];
}

async function submit(req, env) {
  const db = env.DB, d = await body(req), now = Date.now();
  const text = clean(d.text, MAX_TEXT);
  if (text.length < 3) return bad("zpráva je prázdná");
  const nas = clean(d.nas_id, 40).replace(/[^a-zA-Z0-9-]/g, "");
  const ipk = await ipKey(req, env);
  if (await limited(db, "ip:" + ipk, 10, 3600e3) || (nas && await limited(db, "nas:" + nas, 30, 86400e3)))
    return bad("příliš mnoho zpráv – zkus to později", 429);
  if (d.thread) {                                         // další zpráva do existujícího vlákna
    const t = await threadAuth(db, d.thread, d.secret);
    if (!t) return bad("vlákno nenalezeno", 404);
    await db.batch([
      db.prepare("INSERT INTO messages (thread, t, sender, text) VALUES (?, ?, 'nas', ?)").bind(t.id, now, text),
      db.prepare("UPDATE threads SET updated = ?, unread = 1, closed = 0, last_from = 'nas' WHERE id = ?").bind(now, t.id),
    ]);
    return json({ ok: true, thread: t.id });
  }
  const id = rnd(8), secret = rnd(32);
  let info = "";
  if (d.info && typeof d.info === "object") info = JSON.stringify(d.info).slice(0, MAX_INFO);
  await db.batch([
    db.prepare(`INSERT INTO threads (id, secret_hash, nas_id, created, updated, contact, info, country, lang, unread, closed, last_from)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'nas')`).bind(id, await sha256(secret), nas, now, now,
      clean(d.contact, MAX_CONTACT), info, (req.cf && req.cf.country) || "", clean(d.lang, 5)),
    db.prepare("INSERT INTO messages (thread, t, sender, text) VALUES (?, ?, 'nas', ?)").bind(id, now, text),
  ]);
  return json({ ok: true, thread: id, secret });
}

async function diagSubmit(req, env) {                    // diagnostika k vláknu – větší požadavek, vlastní limity
  if (!(req.headers.get("content-type") || "").includes("application/json")) return bad("čekám JSON");
  const raw = await req.text();
  if (raw.length > MAX_DIAG + 2000) return bad("diagnostika je příliš velká", 413);
  const d = JSON.parse(raw), db = env.DB, now = Date.now();
  const t = await threadAuth(db, d.thread, d.secret);
  if (!t) return bad("vlákno nenalezeno", 404);
  const data = String(d.data || "");
  if (!data || data.length > MAX_DIAG || !/^[A-Za-z0-9+/]+=*$/.test(data) || !data.startsWith("H4sI")) return bad("neplatná diagnostika");
  if (await limited(db, "dg:" + t.id, 5, 86400e3) || await limited(db, "dgip:" + await ipKey(req, env), 10, 86400e3))
    return bad("příliš mnoho diagnostik – zkus to zítra", 429);
  const size = Math.max(0, Math.min(10e6, parseInt(d.size, 10) || 0));
  await db.batch([
    db.prepare("INSERT INTO diag (thread, t, size, data) VALUES (?, ?, ?, ?)").bind(t.id, now, size, data),
    db.prepare("INSERT INTO messages (thread, t, sender, text) VALUES (?, ?, 'nas', ?)").bind(t.id, now + 1,
      `📎 Diagnostika / diagnostics (${Math.round(size / 1024)} kB)`),
    db.prepare("UPDATE threads SET updated = ?, unread = 1 WHERE id = ?").bind(now, t.id),
  ]);
  return json({ ok: true });
}

async function thread(req, env) {
  const d = await body(req), t = await threadAuth(env.DB, d.thread, d.secret);
  if (!t) return bad("vlákno nenalezeno", 404);
  return json({ thread: t.id, created: t.created, closed: !!t.closed, messages: await messagesOf(env.DB, t.id) });
}

async function selfDelete(req, env) {                   // uživatel maže svou konverzaci sám z NASu
  const d = await body(req), t = await threadAuth(env.DB, d.thread, d.secret);
  if (!t) return json({ ok: true, deleted: 0 });        // už neexistuje – pro NAS je to v pořádku
  await env.DB.batch([env.DB.prepare("DELETE FROM messages WHERE thread = ?").bind(t.id), env.DB.prepare("DELETE FROM diag WHERE thread = ?").bind(t.id),
                      env.DB.prepare("DELETE FROM threads WHERE id = ?").bind(t.id)]);
  return json({ ok: true, deleted: 1 });
}

async function status(req, env) {
  const d = await body(req), out = {};
  for (const x of (Array.isArray(d.threads) ? d.threads.slice(0, 100) : [])) {
    const t = await threadAuth(env.DB, x.thread, x.secret);
    if (!t) { out[x.thread] = null; continue; }
    const r = await env.DB.prepare("SELECT MAX(t) AS t FROM messages WHERE thread = ? AND sender = 'author'").bind(t.id).first();
    out[t.id] = { last_reply: r && r.t ? r.t : 0, closed: !!t.closed };
  }
  return json({ threads: out });
}

async function admin(req, env, path) {
  const auth = req.headers.get("authorization") || "";
  if (!env.ADMIN_TOKEN || !same(auth, "Bearer " + env.ADMIN_TOKEN)) return bad("nepovoleno", 401);
  const db = env.DB, now = Date.now();
  if (path === "/api/admin/threads" && req.method === "GET") {
    const old = now - KEEP_MS;                            // úklid: vlákna starší 12 měsíců
    await db.batch([db.prepare("DELETE FROM messages WHERE thread IN (SELECT id FROM threads WHERE updated < ?)").bind(old),
                    db.prepare("DELETE FROM diag WHERE t < ? OR thread NOT IN (SELECT id FROM threads)").bind(now - DIAG_KEEP_MS),
                    db.prepare("DELETE FROM threads WHERE updated < ?").bind(old),
                    db.prepare("DELETE FROM ratelimit WHERE reset < ?").bind(now)]);
    const th = (await db.prepare(`SELECT id, nas_id, created, updated, contact, info, country, lang, unread, closed, last_from
      FROM threads ORDER BY updated DESC LIMIT 200`).all()).results || [];
    const msgs = {};                                    // jedním dotazem bez vázaných id (D1 povolí max. 100 parametrů)
    const r = await db.prepare(`SELECT thread, t, sender, text FROM messages
      WHERE thread IN (SELECT id FROM threads ORDER BY updated DESC LIMIT 200) ORDER BY t, id`).all();
    for (const m of r.results || []) (msgs[m.thread] = msgs[m.thread] || []).push({ t: m.t, sender: m.sender, text: m.text });
    const dg = {};
    for (const x of (await db.prepare("SELECT id, thread, t, size FROM diag ORDER BY t").all()).results || [])
      (dg[x.thread] = dg[x.thread] || []).push({ id: x.id, t: x.t, size: x.size });
    return json({ threads: th.map(t => ({ ...t, info: t.info ? JSON.parse(t.info) : null, unread: !!t.unread, closed: !!t.closed,
      messages: msgs[t.id] || [], diag: dg[t.id] || [] })), now });
  }
  if (path === "/api/admin/diag" && req.method === "GET") {
    const x = await db.prepare("SELECT thread, t, data FROM diag WHERE id = ?").bind(parseInt(new URL(req.url).searchParams.get("id") || "0", 10) || 0).first();
    if (!x) return bad("diagnostika nenalezena (po 30 dnech se maže)", 404);
    const bin = Uint8Array.from(atob(x.data), c => c.charCodeAt(0));
    const text = await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
    return new Response(text, { headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store",
      "X-Thread": x.thread, "X-Created": String(x.t) } });
  }
  if (req.method !== "POST") return bad("nenalezeno", 404);
  const d = await body(req);
  if (path === "/api/admin/delete_nas") {                 // žádost o výmaz: vše od jednoho NASu
    const nas = String(d.nas_id || "");
    if (!nas) return bad("chybí číslo NASu");
    const ids = ((await db.prepare("SELECT id FROM threads WHERE nas_id = ?").bind(nas).all()).results || []).map(x => x.id);
    for (const id of ids)
      await db.batch([db.prepare("DELETE FROM messages WHERE thread = ?").bind(id), db.prepare("DELETE FROM diag WHERE thread = ?").bind(id),
                      db.prepare("DELETE FROM threads WHERE id = ?").bind(id)]);
    return json({ ok: true, deleted: ids.length });
  }
  const t = await db.prepare("SELECT id FROM threads WHERE id = ?").bind(String(d.thread || "")).first();
  if (!t) return bad("vlákno nenalezeno", 404);
  if (path === "/api/admin/reply") {
    const text = clean(d.text, MAX_TEXT);
    if (!text) return bad("odpověď je prázdná");
    await db.batch([
      db.prepare("INSERT INTO messages (thread, t, sender, text) VALUES (?, ?, 'author', ?)").bind(t.id, now, text),
      db.prepare("UPDATE threads SET updated = ?, unread = 0, last_from = 'author' WHERE id = ?").bind(now, t.id),
    ]);
    return json({ ok: true });
  }
  if (path === "/api/admin/read") {
    await db.prepare("UPDATE threads SET unread = 0 WHERE id = ?").bind(t.id).run();
    return json({ ok: true });
  }
  if (path === "/api/admin/delete") {
    await db.batch([db.prepare("DELETE FROM messages WHERE thread = ?").bind(t.id), db.prepare("DELETE FROM diag WHERE thread = ?").bind(t.id),
                    db.prepare("DELETE FROM threads WHERE id = ?").bind(t.id)]);
    return json({ ok: true });
  }
  if (path === "/api/admin/close") {
    await db.prepare("UPDATE threads SET closed = ?, unread = 0 WHERE id = ?").bind(d.closed === false ? 0 : 1, t.id).run();
    return json({ ok: true });
  }
  return bad("nenalezeno", 404);
}

// ------------------------------------------------------------------ statistika (stažení ISO, běžící NASy)
const ISO_RE = /^holbox-nas-home-\d+\.\d+\.\d+-amd64\.iso$/;
const BOT_RE = /bot|crawl|spider|slurp|preview|monitor|uptime|headless|python|go-http|scan|curl|wget|facebookexternalhit|whatsapp|okhttp|java\/|node-fetch|axios|lighthouse/i;
const R2 = "https://repo.holbox.cz/iso/";
// sítě datových center a cloudů (číslo AS od Cloudflare) – odtud chodí skenery odkazů a roboti, ne lidé doma
const DC_ASN = new Set([15169, 396982, 19527, 16509, 14618, 8987, 8075, 8068, 16276, 24940, 213230, 14061, 13335, 209242, 31898,
  63949, 20473, 12876, 51167, 197540, 45102, 37963, 132203, 54113, 20940, 16625, 32934, 36459, 9009, 60068, 212238, 62240,
  49981, 40021, 46606, 26347, 22612, 35916, 53667, 202425, 136907, 55990, 7922]);
const DC_ORG = /amazon|google|microsoft|azure|ovh|hetzner|digitalocean|linode|akamai|vultr|choopa|oracle|alibaba|tencent|huawei cloud|contabo|scaleway|online s\.a\.s|leaseweb|m247|datacamp|cdn77|fastly|cloudflare|facebook|meta platforms|hosting|server|data ?cent/i;
const fromDatacenter = req => { const c = req.cf || {}; return DC_ASN.has(+c.asn) || DC_ORG.test(String(c.asOrganization || "")); };
const KEEP_STATS_DAYS = 400;
const today = () => new Date().toISOString().slice(0, 10);
const dayAgo = n => new Date(Date.now() - n * 86400e3).toISOString().slice(0, 10);

function geo(req) {                                     // přibližná poloha od Cloudflare (město podle IP); souřadnice ~5 km
  const c = req.cf || {}, r = v => (v == null || v === "" || isNaN(+v)) ? null : Math.round(+v * 20) / 20;   // ~5 km
  return [c.country || "", c.region || "", c.city || "", r(c.latitude), r(c.longitude)];
}

async function download(req, env, file) {
  if (!ISO_RE.test(file)) return bad("nenalezeno", 404);
  const ua = req.headers.get("user-agent") || "";
  // poctivé počítání: jen stažení, které člověk spustil kliknutím v prohlížeči (Sec-Fetch-User: ?1 při navigaci);
  // roboti, náhledy odkazů, přednačítání i curl/wget tyto hlavičky neposílají → stáhnout mohou, ale nepočítají se
  const h = k => req.headers.get(k) || "";
  const human = h("sec-fetch-mode") === "navigate" && h("sec-fetch-user") === "?1" && !/prefetch|prerender/i.test(h("sec-purpose") + h("purpose"));
  const mine = new URL(req.url).searchParams.has("n") || (env.DB && await isOwn(req, env));   // autor (?n z jeho prohlížeče / jeho síť)
  if (req.method === "GET" && human && !mine && !BOT_RE.test(ua) && !fromDatacenter(req) && env.DB) {
    try {
      const dev = await sha256((req.headers.get("cf-connecting-ip") || "") + ua + today() + env.SALT);   // jen dnešní otisk
      const m = file.match(/(\d+\.\d+\.\d+)/);
      await env.DB.prepare(`INSERT OR IGNORE INTO dl (day, version, dev, country, region, city, lat, lon) VALUES (?, ?, ?, ?, ?, ?, ?, ?)`)
        .bind(today(), m ? m[1] : "", dev.slice(0, 32), ...geo(req)).run();
    } catch (e) { /* počítadlo nesmí zastavit stažení */ }
  }
  return Response.redirect(R2 + file, 302);
}

async function statsPing(req, env) {                    // NAS 4× denně: {id: náhodné číslo instalace, version}; za den 1 řádek
  const d = await body(req);
  if (!/^[a-f0-9]{32}$/.test(String(d.id || ""))) return bad("neplatné číslo instalace");
  const ver = String(d.version || "").slice(0, 20).replace(/[^0-9a-zA-Z.~+-]/g, "");
  if (await limited(env.DB, "st:" + await ipKey(req, env), 60, 3600e3)) return bad("příliš mnoho dotazů", 429);
  const sid = (await sha256(d.id + env.SALT)).slice(0, 32);
  // nová instalace = číslo, které server ještě neviděl → trvalé počítadlo (ukládá se jen součet)
  const seen = await env.DB.prepare("SELECT 1 FROM active WHERE sid = ? LIMIT 1").bind(sid).first();
  if (!seen) await env.DB.prepare(`INSERT INTO counters (k, n) VALUES ('installs', 1) ON CONFLICT(k) DO UPDATE SET n = n + 1`).run();
  await env.DB.prepare(`INSERT OR REPLACE INTO active (day, sid, version, country, region, city, lat, lon, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(today(), sid, ver, ...geo(req), Date.now()).run();
  return json({ ok: true });
}

// stránky webu, které se počítají (jiné cesty = 404, podvržené adresy nic nezapíšou)
const PAGES = new Set(["/", "/soukromi", "/zdroje", "/en/", "/en/privacy", "/en/sources"]);   // Pages zkracuje adresy (bez .html)

async function statsVisit(req, env) {
  const ua = req.headers.get("user-agent") || "";
  // jen skutečné načtení stránky v prohlížeči: požadavek ze stejného webu (skript stránky), bez robotů
  if ((req.headers.get("sec-fetch-site") || "") !== "same-origin" || BOT_RE.test(ua) || fromDatacenter(req)) return new Response(null, { status: 204 });
  const d = await body(req);
  let page = String(d.p || "").slice(0, 60).replace(/index(\.html)?$/, "").replace(/\.html$/, "");
  if (page === "/en") page = "/en/";
  if (!PAGES.has(page) || await isOwn(req, env)) return new Response(null, { status: 204 });
  if (await limited(env.DB, "vi:" + await ipKey(req, env), 120, 3600e3)) return new Response(null, { status: 204 });
  let ref = "";                                          // odkud návštěvník přišel – jen doména cizího webu
  try {
    const h = new URL(String(d.r || "")).hostname.replace(/^www\./, "").toLowerCase();
    if (h && !/(^|\.)holbox\.cz$/.test(h) && /^[a-z0-9.-]{1,80}$/.test(h)) ref = h;
  } catch (e) { /* bez odkazu */ }
  const dev = (await sha256((req.headers.get("cf-connecting-ip") || "") + ua + today() + env.SALT)).slice(0, 32);   // jen dnešní otisk
  const [country, region, city, lat, lon] = geo(req);
  // první stránka tohoto návštěvníka dnes → +1 v trvalém souhrnu zemí (až po jednorázovém naplnění, ať se nic nezapočte dvakrát)
  const first = !(await env.DB.prepare("SELECT 1 FROM visits WHERE day = ? AND dev = ? LIMIT 1").bind(today(), dev).first());
  if (first && await env.DB.prepare("SELECT 1 FROM counters WHERE k = 'visit_countries_seeded'").first())
    await env.DB.prepare(`INSERT INTO visit_countries (country, n) VALUES (?, 1) ON CONFLICT(country) DO UPDATE SET n = n + 1`).bind(country || "?").run();
  await env.DB.prepare(`INSERT OR IGNORE INTO visits (day, dev, page, lang, country, ref, region, city, lat, lon) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(today(), dev, page, page.startsWith("/en/") ? "en" : "cs", country, ref, region, city, lat, lon).run();
  return new Response(null, { status: 204 });
}

// přibližný střed zemí – jen pro starší návštěvy webu, u kterých se ukládala pouze země
const COUNTRY_MID = { CZ: [49.8, 15.5], SK: [48.7, 19.7], DE: [51.2, 10.4], AT: [47.6, 14.1], PL: [52.1, 19.4], HU: [47.2, 19.4],
  GB: [53.0, -1.5], IE: [53.2, -8.0], FR: [46.6, 2.4], NL: [52.2, 5.5], BE: [50.6, 4.6], LU: [49.8, 6.1], CH: [46.8, 8.2],
  IT: [42.8, 12.5], ES: [40.2, -3.6], PT: [39.6, -8.0], DK: [56.0, 9.5], SE: [62.0, 15.0], NO: [61.0, 9.0], FI: [63.0, 26.0],
  EE: [58.7, 25.5], LV: [56.9, 24.8], LT: [55.3, 23.9], SI: [46.1, 14.8], HR: [45.3, 16.0], RS: [44.0, 20.9], RO: [45.9, 24.9],
  BG: [42.7, 25.3], GR: [39.3, 22.0], UA: [49.0, 31.4], RU: [56.0, 38.0], TR: [39.0, 35.0], IL: [31.4, 35.0],
  US: [39.8, -98.6], CA: [56.1, -106.3], MX: [23.6, -102.5], BR: [-10.8, -52.9], AR: [-34.0, -64.0],
  CN: [35.0, 103.0], JP: [36.2, 138.3], KR: [36.5, 127.9], TW: [23.7, 121.0], HK: [22.35, 114.15], SG: [1.35, 103.82],
  IN: [22.0, 79.0], VN: [16.0, 107.8], TH: [15.0, 101.0], ID: [-2.5, 118.0], PH: [12.9, 121.8], MY: [4.2, 102.0],
  AU: [-25.3, 133.8], NZ: [-41.5, 172.5], ZA: [-29.0, 24.7], EG: [26.8, 30.8], AE: [23.9, 54.3] };

// starší návštěvy webu (jen země): pro mapu se přidělí náhodné velké město v zemi – pevně podle čísla řádku,
// v databázi zůstává jen země; neznámá země → střed země
const COUNTRY_CITIES = {
  CZ: [["Praha", 50.08, 14.43], ["Brno", 49.2, 16.61], ["Ostrava", 49.83, 18.28], ["Plzeň", 49.75, 13.38],
       ["Pacov", 49.47, 15.0], ["Kralovice", 49.98, 13.49], ["Nalžovské Hory", 49.33, 13.55], ["Lomnice nad Popelkou", 50.53, 15.37],
       ["Bystré", 49.63, 16.35], ["Kunštát", 49.51, 16.52], ["Hostouň", 49.56, 12.77], ["Slavonice", 48.99, 15.35],
       ["Nové Hrady", 48.79, 14.78], ["Vranov nad Dyjí", 48.89, 15.81], ["Rožmitál pod Třemšínem", 49.6, 13.86], ["Bělá pod Bezdězem", 50.5, 14.8],
       ["Horní Planá", 48.77, 14.03], ["Kostelec nad Orlicí", 50.12, 16.21], ["Velké Losiny", 50.03, 17.04], ["Rožnov pod Radhoštěm", 49.46, 18.14],
       ["Strání", 48.9, 17.71], ["Jablunkov", 49.58, 18.76], ["Hlinsko", 49.76, 15.91], ["Jince", 49.79, 13.98],
       ["Sobotka", 50.47, 15.18], ["Úštěk", 50.58, 14.34], ["Kraslice", 50.32, 12.52], ["Bechyně", 49.3, 14.47]],
  SK: [["Bratislava", 48.15, 17.11], ["Košice", 48.72, 21.26], ["Žilina", 49.22, 18.74], ["Banská Bystrica", 48.74, 19.15], ["Nitra", 48.31, 18.09]],
  US: [["New York", 40.71, -74.01], ["Los Angeles", 34.05, -118.24], ["Chicago", 41.88, -87.63], ["Houston", 29.76, -95.37],
       ["Phoenix", 33.45, -112.07], ["Seattle", 47.61, -122.33], ["Denver", 39.74, -104.99], ["Atlanta", 33.75, -84.39],
       ["Dallas", 32.78, -96.8], ["San Francisco", 37.77, -122.42], ["Boston", 42.36, -71.06], ["Miami", 25.76, -80.19]],
  CA: [["Toronto", 43.65, -79.38], ["Montréal", 45.5, -73.57], ["Vancouver", 49.28, -123.12], ["Calgary", 51.05, -114.07], ["Ottawa", 45.42, -75.7]],
  DE: [["Berlin", 52.52, 13.4], ["München", 48.14, 11.58], ["Hamburg", 53.55, 9.99], ["Köln", 50.94, 6.96], ["Frankfurt", 50.11, 8.68],
       ["Stuttgart", 48.78, 9.18], ["Dresden", 51.05, 13.74], ["Leipzig", 51.34, 12.37], ["Nürnberg", 49.45, 11.08]],
  AT: [["Wien", 48.21, 16.37], ["Graz", 47.07, 15.44], ["Linz", 48.31, 14.29], ["Salzburg", 47.81, 13.06], ["Innsbruck", 47.27, 11.4]],
  PL: [["Warszawa", 52.23, 21.01], ["Kraków", 50.06, 19.94], ["Wrocław", 51.11, 17.03], ["Poznań", 52.41, 16.93], ["Gdańsk", 54.35, 18.65], ["Katowice", 50.26, 19.02]],
  GB: [["London", 51.51, -0.13], ["Manchester", 53.48, -2.24], ["Birmingham", 52.49, -1.89], ["Leeds", 53.8, -1.55], ["Glasgow", 55.86, -4.25], ["Bristol", 51.45, -2.59]],
  TW: [["Taipei", 25.03, 121.57], ["Taichung", 24.15, 120.67], ["Kaohsiung", 22.63, 120.3], ["Tainan", 22.99, 120.21]],
  NL: [["Amsterdam", 52.37, 4.9], ["Rotterdam", 51.92, 4.48], ["Utrecht", 52.09, 5.12], ["Eindhoven", 51.44, 5.47]],
  FR: [["Paris", 48.86, 2.35], ["Lyon", 45.76, 4.84], ["Marseille", 43.3, 5.37], ["Toulouse", 43.6, 1.44], ["Lille", 50.63, 3.06]],
  HU: [["Budapest", 47.5, 19.04], ["Debrecen", 47.53, 21.63], ["Szeged", 46.25, 20.15], ["Győr", 47.69, 17.63]],
  CH: [["Zürich", 47.38, 8.54], ["Genève", 46.2, 6.14], ["Basel", 47.56, 7.59], ["Bern", 46.95, 7.45]],
};
function oldVisitPlace(r) {
  const list = COUNTRY_CITIES[r.country], mid = COUNTRY_MID[r.country];
  if (list) { const c = list[(Math.imul(r.id, 2654435761) >>> 0) % list.length]; return { country: r.country, region: "", city: c[0], lat: c[1], lon: c[2], n: 1 }; }
  return mid ? { country: r.country, region: "", city: "", lat: mid[0], lon: mid[1], n: 1 } : null;
}

// jednorázově (6. 12. 2026): naplnit trvalý souhrn zemí z návštěv, které už v databázi jsou; zrušit pokusný souhrn měst
async function seedVisitCountries(db) {
  if (await db.prepare("SELECT 1 FROM counters WHERE k = 'visit_countries_seeded'").first()) return;
  await db.batch([
    db.prepare(`INSERT INTO visit_countries (country, n) SELECT CASE WHEN country = '' THEN '?' ELSE country END, COUNT(DISTINCT day || dev)
      FROM visits GROUP BY 1 ON CONFLICT(country) DO UPDATE SET n = n + excluded.n`),
    db.prepare("INSERT INTO counters (k, n) VALUES ('visit_countries_seeded', 1)"),
    db.prepare("DROP TABLE IF EXISTS visit_places"),
    db.prepare("DELETE FROM counters WHERE k = 'visit_places_seeded'")]);
}

function places(rows) {                                 // souhrn po městech (bez jednotlivých NASů)
  const grp = (list, key) => {
    const m = new Map();
    for (const r of list) {
      const k = key(r); const g = m.get(k) || { ...r, n: 0, la: 0, lo: 0, c: 0 };
      g.n += r.n; if (r.lat != null) { g.la += r.lat * r.n; g.lo += r.lon * r.n; g.c += r.n; } m.set(k, g);
    }
    return [...m.values()].map(g => ({ ...g, lat: g.c ? g.la / g.c : null, lon: g.c ? g.lo / g.c : null }));
  };
  // vždy po městech (víc IP poloha neumí); kde Cloudflare město nezná, region nebo země
  const out = grp(rows, r => `${r.country}|${r.region}|${r.city}`);
  return out.filter(p => p.lat != null).map(p => ({ country: p.country, region: p.city ? "" : p.region, city: p.city,
    lat: Math.round(p.lat * 100) / 100, lon: Math.round(p.lon * 100) / 100, n: p.n })).sort((a, b) => b.n - a.n).slice(0, 60);
}

async function stats(req, env) {
  const auth = req.headers.get("authorization") || "";
  if (!env.ADMIN_TOKEN || !same(auth, "Bearer " + env.ADMIN_TOKEN)) return bad("nepovoleno", 401);
  const db = env.DB, t = today(), month = t.slice(0, 7) + "-01", w = dayAgo(6), m30 = dayAgo(29);
  // Node-RED se ptá z domácí sítě autora → zapamatovat otisk té sítě (pro vynechání vlastních návštěv), staré zahodit
  await db.batch([db.prepare("INSERT OR REPLACE INTO own_net (k, t) VALUES (?, ?)").bind(await ownKey(req, env), Date.now()),
                  db.prepare("DELETE FROM own_net WHERE t < ?").bind(Date.now() - OWN_DAYS * 864e5)]);
  await db.batch([/* stažení ISO (dl) se nemažou – přehled stažení zůstává napořád (otisk zařízení se zahazuje druhý den) */
                  db.prepare("DELETE FROM active WHERE day < ?").bind(dayAgo(KEEP_STATS_DAYS)),
                  // denní otisk zařízení je potřeba jen ten den (proti dvojímu započtení) – starší se zahodí
                  db.prepare("UPDATE dl SET dev = 'x' || rowid WHERE day < ? AND dev NOT LIKE 'x%'").bind(t),
                  // návštěvy: počet návštěvníků za uplynulé dny si zapamatovat, pak otisky zahodit
                  db.prepare(`INSERT OR IGNORE INTO visits_day (day, uniq) SELECT day, COUNT(DISTINCT dev) FROM visits
                    WHERE day < ? AND dev NOT LIKE 'x%' GROUP BY day`).bind(t),
                  // otisk nahradit pořadovým číslem (stejné zařízení v rámci dne dostane stejné číslo → mapa počítá návštěvníky, ne stránky)
                  db.prepare(`UPDATE visits SET dev = 'x' || (SELECT MIN(rowid) FROM visits v WHERE v.day = visits.day AND v.dev = visits.dev)
                    WHERE day < ? AND dev NOT LIKE 'x%'`).bind(t),
                  db.prepare("DELETE FROM visits WHERE day < ?").bind(dayAgo(KEEP_STATS_DAYS)),
                  // místo (město) u návštěvy jen 30 dní – pak zůstane jen země
                  db.prepare("UPDATE visits SET region = NULL, city = NULL, lat = NULL, lon = NULL WHERE day < ? AND lat IS NOT NULL").bind(m30),
                  /* visits_day (počty návštěvníků za den) se nemažou – celkový počet zůstává napořád */]);
  const one = async (sql, ...a) => ((await db.prepare(sql).bind(...a).first()) || {}).n || 0;
  const all = async (sql, ...a) => (await db.prepare(sql).bind(...a).all()).results || [];
  await seedVisitCountries(db);
  const obj = rows => Object.fromEntries(rows.filter(r => r.k).map(r => [r.k, r.n]));
  return json({
    downloads: {
      total: await one("SELECT COUNT(*) n FROM dl"), month: await one("SELECT COUNT(*) n FROM dl WHERE day >= ?", month),
      today: await one("SELECT COUNT(*) n FROM dl WHERE day = ?", t),
      week: await one("SELECT COUNT(*) n FROM dl WHERE day >= ?", w),
      d30: await one("SELECT COUNT(*) n FROM dl WHERE day >= ?", m30),
      by_version: obj(await all("SELECT version k, COUNT(*) n FROM dl GROUP BY version")),
      by_country: obj(await all("SELECT country k, COUNT(*) n FROM dl GROUP BY country")),
      places: places(await all("SELECT country, region, city, AVG(lat) lat, AVG(lon) lon, COUNT(*) n FROM dl GROUP BY country, region, city")),
    },
    active: {
      installs: await one("SELECT n FROM counters WHERE k = 'installs'"),
      // běží teď = ohlásil se za posledních 7 h (NAS hlásí zhruba po 6 h); každý NAS jen jednou
      now: await one("SELECT COUNT(DISTINCT sid) n FROM active WHERE ts >= ?", Date.now() - 7 * 3600e3),
      day: await one("SELECT COUNT(DISTINCT sid) n FROM active WHERE day = ?", t),
      week: await one("SELECT COUNT(DISTINCT sid) n FROM active WHERE day >= ?", w),
      month: await one("SELECT COUNT(DISTINCT sid) n FROM active WHERE day >= ?", m30),
      // verze jen na běžících NASech (stejně jako „běží teď“: ohlášené za posledních 7 h, každý NAS jednou, poslední verze)
      by_version: obj(await all(`SELECT version k, COUNT(*) n FROM (SELECT sid, version FROM active a WHERE ts >= ?1
        AND ts = (SELECT MAX(ts) FROM active b WHERE b.sid = a.sid AND b.ts >= ?1)) GROUP BY version`, Date.now() - 7 * 3600e3)),
      // verze za 7 dní (i dočasně vypnuté NASy) – pro srovnání
      by_version_week: obj(await all(`SELECT version k, COUNT(*) n FROM (SELECT sid, version FROM active a WHERE day >= ?1
        AND day = (SELECT MAX(day) FROM active b WHERE b.sid = a.sid AND b.day >= ?1)) GROUP BY version`, w)),
      // mapa „Běžící NASy“: jen NASy běžící teď (ohlášené za posledních 7 h), každý jednou, místo z posledního ohlášení
      places: places(await all(`SELECT country, region, city, AVG(lat) lat, AVG(lon) lon, COUNT(*) n FROM
        (SELECT sid, country, region, city, lat, lon FROM active a WHERE ts >= ?1
         AND ts = (SELECT MAX(ts) FROM active b WHERE b.sid = a.sid AND b.ts >= ?1)) GROUP BY country, region, city`, Date.now() - 7 * 3600e3)),
    },
    visits: {
      // návštěvník = jedno zařízení za den (dnešní otisk); za více dní se denní počty sčítají
      today: await one("SELECT COUNT(DISTINCT dev) n FROM visits WHERE day = ?", t),
      week: await one("SELECT COUNT(DISTINCT dev) n FROM visits WHERE day = ?", t) + await one("SELECT SUM(uniq) n FROM visits_day WHERE day >= ?", w),
      d30: await one("SELECT COUNT(DISTINCT dev) n FROM visits WHERE day = ?", t) + await one("SELECT SUM(uniq) n FROM visits_day WHERE day >= ?", m30),
      total: await one("SELECT COUNT(DISTINCT dev) n FROM visits WHERE day = ?", t) + await one("SELECT SUM(uniq) n FROM visits_day"),
      by_page: obj(await all("SELECT page k, COUNT(*) n FROM visits WHERE day >= ? GROUP BY page ORDER BY n DESC", m30)),
      by_lang: obj(await all("SELECT lang k, COUNT(*) n FROM visits WHERE day >= ? GROUP BY lang", m30)),
      by_country: obj(await all("SELECT country k, COUNT(*) n FROM visits WHERE day >= ? GROUP BY country ORDER BY n DESC LIMIT 15", m30)),
      by_ref: obj(await all("SELECT ref k, COUNT(*) n FROM visits WHERE day >= ? AND ref != '' GROUP BY ref ORDER BY n DESC LIMIT 15", m30)),
      // mapa „Návštěvy webu“: návštěvníci za 30 dní po městech (jen návštěvy od 6. 12. 2026, starší místo nemají)
      // starší návštěvy (před 6. 12. 2026) mají jen zemi → na mapě náhodné (pevně dané) velké město v té zemi
      places: places((await all(`SELECT country, region, city, AVG(lat) lat, AVG(lon) lon, COUNT(DISTINCT day || dev) n FROM visits
        WHERE day >= ? AND lat IS NOT NULL GROUP BY country, region, city`, m30)).concat(
        (await all(`SELECT country, MIN(rowid) id FROM visits WHERE day >= ? AND lat IS NULL GROUP BY country, day, dev`, m30))
          .map(oldVisitPlace).filter(Boolean))),
      // země za celou dobu (trvalý souhrn návštěvníků; u dnů před 6. 12. 2026 jde o zobrazení stránek)
      by_country_all: obj(await all("SELECT country k, n FROM visit_countries ORDER BY n DESC")),
      days: await all(`SELECT day, uniq n FROM visits_day WHERE day >= ?1 UNION ALL
        SELECT ?2, COUNT(DISTINCT dev) FROM visits WHERE day = ?2 ORDER BY day`, m30, t),
    },
    updated: new Date().toISOString(),
  });
}

// Web je na holbox.cz, www přesměruje trvale (301).
const SITE = "holbox.cz", OLD_HOSTS = new Set(["www.holbox.cz"]);

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const path = url.pathname.replace(/\/+$/, "");
    if (OLD_HOSTS.has(url.hostname))
      return Response.redirect(`https://${SITE}${url.pathname}${url.search}`, 301);
    if (path.startsWith("/download/")) {
      try { await schema(env.DB); } catch (e) { /* stažení musí fungovat i bez databáze */ }
      return download(req, env, decodeURIComponent(path.slice(10)));
    }
    if (!path.startsWith("/api") && env.ASSETS) return env.ASSETS.fetch(req);
    try {
      await schema(env.DB);
      if (path === "/api/stats/ping" && req.method === "POST") return await statsPing(req, env);
      if (path === "/api/stats" && req.method === "GET") return await stats(req, env);
      if (path === "/api/stats/visit" && req.method === "POST") return await statsVisit(req, env);
      if (path === "/api/feedback" && req.method === "POST") return await submit(req, env);
      if (path.startsWith("/api/feedback/") && req.method === "POST") {
        // čtení stavu / vlákna / mazání: NAS se ptá nejvýš 1× za minutu → 300/h z jedné adresy stačí s rezervou
        if (await limited(env.DB, "rd:" + await ipKey(req, env), 300, 3600e3)) return bad("příliš mnoho dotazů – zkus to později", 429);
        if (path === "/api/feedback/diag") return await diagSubmit(req, env);
        if (path === "/api/feedback/thread") return await thread(req, env);
        if (path === "/api/feedback/status") return await status(req, env);
        if (path === "/api/feedback/delete") return await selfDelete(req, env);
      }
      if (path.startsWith("/api/admin/")) return await admin(req, env, path);
      if (path === "/api/ping") return json({ ok: true, service: "holbox-api" });
      if (!path.startsWith("/api") && env.ASSETS) return env.ASSETS.fetch(req);   // statický web (pojistka mimo _routes.json)
      return bad("nenalezeno", 404);
    } catch (e) {
      return bad(e instanceof SyntaxError ? "neplatný JSON" : (e.message || "chyba"), e instanceof SyntaxError ? 400 : 500);
    }
  },
};
