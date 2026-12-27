// Same HTTP checks for every server, then concurrency, bad input and kill -9 in the middle of writes.
import { execFileSync } from "node:child_process";
import { connect } from "node:net";
import { start, wipe, sleep } from "./lib.mjs";
const lang = process.argv[2], port = Number(process.argv[3]), db = `/tmp/t-${lang}.db`, base = `http://127.0.0.1:${port}`;
let bad = 0, ok = 0;
const check = (name, got, want) => { if (JSON.stringify(got) === JSON.stringify(want)) ok++; else { bad++; console.log(`${lang}: FAILED ${name}: got ${JSON.stringify(got)}, expected ${JSON.stringify(want)}`); } };
const get = (p) => fetch(base + p, { redirect: "manual" });
const post = (body) => fetch(base + "/links", { method: "POST", body, headers: { "Content-Type": "application/json" } });
const make = async (url) => (await post(JSON.stringify({ url }))).json();
const raw = (bytes) => new Promise((r) => { let o = ""; const s = connect(port, "127.0.0.1", () => s.write(bytes)); s.on("data", (d) => (o += d)); s.on("close", () => r(o)); s.on("error", () => r(o)); setTimeout(() => s.destroy(), 700); });
const sqlite = (q) => execFileSync("sqlite3", [db, q], { encoding: "utf8" }).trim();

wipe(db);
let srv = await start(lang, port, db);
// contract
const r = await post('{"url":"https://example.com/a?b=1&c=%20#x"}');
check("post status", r.status, 201);
check("post content type", r.headers.get("content-type")?.split(";")[0], "application/json");
const link = await r.json();
check("post url", link.url, "https://example.com/a?b=1&c=%20#x");
check("code", /^[0-9A-Za-z]{7}$/.test(link.code), true);
check("fields", Object.keys(link).sort(), ["code", "url"]);
for (let i = 0; i < 3; i++) { const g = await get("/" + link.code); check("redirect", [g.status, g.headers.get("location")], [302, link.url]); }
const st = await get(`/links/${link.code}/stats`);
check("stats", [st.status, await st.json()], [200, { code: link.code, url: link.url, clicks: 3 }]);
check("404 code", (await get("/missing")).status, 404);
check("404 stats", (await get("/links/missing/stats")).status, 404);
check("404 does not count", (await (await get(`/links/${link.code}/stats`)).json()).clicks, 3);
// bad input
const long = "https://a.b/" + "x".repeat(2036);
const cases = { empty: "", broken: "{", list: "[]", number: '{"url":1}', nourl: "{}", null: '{"url":null}', ftp: '{"url":"ftp://a"}', js: '{"url":"javascript:alert(1)"}', crlf: '{"url":"http://a/\\r\\nSet-Cookie: x=1"}', space: '{"url":"http://a/ b"}', accent: '{"url":"http://a/\u00e9"}', long: JSON.stringify({ url: long + "x" }), trailing: '{"url":"http://a"} x' };
for (const [n, b] of Object.entries(cases)) check("400 " + n, (await post(b)).status, 400);
check("url at the limit", (await post(JSON.stringify({ url: long }))).status, 201);
check("json escape", (await make("http://a/\"q\"\\z")).url, 'http://a/"q"\\z');
const inj = await get("/" + encodeURIComponent("' OR 1=1 --")); check("sql injection", inj.status, 404);
check("code with %", (await get("/%zz")).status >= 400, true);
check("wrong method", (await fetch(base + "/health", { method: "DELETE" })).status >= 400, true);
// raw protocol
const pipe = await raw("GET /health HTTP/1.1\r\nHost: a\r\n\r\nGET /health HTTP/1.1\r\nHost: a\r\n\r\n");
check("pipeline", (pipe.match(/HTTP\/1\.1 200/g) ?? []).length, 2);
check("garbage refused", /^(HTTP\/1\.[01] 4\d\d|$)/.test(await raw("GARBAGE\r\n\r\n")), true);
check("CL and TE together", !/ 201 /.test(await raw('POST /links HTTP/1.1\r\nHost: a\r\nContent-Length: 4\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\nGET /health HTTP/1.1\r\nHost: a\r\n\r\n')), true);
check("alive after garbage", (await get("/health")).status, 200);
// concurrency: no lost click
const N = 3000; let hits = 0, next = 0;
await Promise.all(Array.from({ length: 64 }, async () => { while (next++ < N) if ((await get("/" + link.code)).status === 302) hits++; }));
check("concurrent 302s", hits, N);
check("exact clicks", (await (await get(`/links/${link.code}/stats`)).json()).clicks, 3 + N);
// kill -9 in the middle of the writes
let lost = 0, acked = [];
for (let round = 0; round < 5; round++) {
  let on = true;
  const load = Array.from({ length: 32 }, async (_, w) => { for (let i = 0; on; i++) try { const u = `http://k/${round}/${w}/${i}`; const x = await post(JSON.stringify({ url: u })); if (x.status === 201) acked.push([(await x.json()).code, u]); } catch { return; } });
  await sleep(150 + round * 130);
  srv.kill("SIGKILL"); on = false; await srv.exited; await Promise.all(load);
  srv = await start(lang, port, db);
  const have = new Map(sqlite("SELECT code, url FROM links").split("\n").map((l) => { const i = l.indexOf("|"); return [l.slice(0, i), l.slice(i + 1)]; }));
  lost = acked.filter(([c, u]) => have.get(c) !== u).length;
  check(`kill -9 #${round + 1}: lost`, lost, 0);
  check(`kill -9 #${round + 1}: integrity`, sqlite("PRAGMA integrity_check"), "ok");
}
srv.kill("SIGTERM"); await Promise.race([srv.exited, sleep(6000)]); if (!srv.dead) srv.kill("SIGKILL");
await srv.exited; wipe(db);
console.log(`${lang}: ${ok} ok, ${bad} failed, ${acked.length} writes confirmed before the kill -9s, ${lost} lost`);
process.exit(bad ? 1 : 0);
