// usage: node bench.mjs SECONDS ROUNDS [LANG,LANG [RESULTS]]. Server and load generator are pinned to different cores.
import { execFileSync, execFile } from "node:child_process";
import { promisify } from "node:util";
import { copyFileSync, readFileSync, writeFileSync } from "node:fs";
import { LANGS, sleep, start, wipe } from "./lib.mjs";
const [secs, rounds] = [process.argv[2] ?? "2.5", Number(process.argv[3] ?? 3)];
const run = promisify(execFile), base = "http://127.0.0.1:9200", seed = "/tmp/seed.db", db = "/tmp/bench.db";
const LOADGEN = "4-11", CORES = { 1: "0", 4: "0-3" };
// 10k links, same file for everyone
wipe(seed);
execFileSync("sqlite3", [seed, "CREATE TABLE links(code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0); WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<10000) INSERT INTO links(code,url) SELECT printf('L%06d',i), 'https://exemplo.com.br/pagina/'||i||'?utm_source=teste' FROM n;"]);
const codes = Array.from({ length: 10000 }, (_, i) => "L" + String(((i * 7919) % 10000) + 1).padStart(6, "0"));
writeFileSync("/tmp/u-stats", codes.map((c) => `${base}/links/${c}/stats`).join("\n"));
writeFileSync("/tmp/u-redirect", codes.map((c) => `${base}/${c}`).join("\n"));
const SCEN = {
  health: [["/health"], "200"], stats: [["--urls-from-file", "/tmp/u-stats"], "200"], redirect: [["--urls-from-file", "/tmp/u-redirect"], "302"],
  create: [["-m", "POST", "-T", "application/json", "-d", '{"url":"https://exemplo.com.br/pagina/nova?utm_source=teste"}', "/links"], "201"],
};
const cpu = (pid) => { const f = readFileSync(`/proc/${pid}/stat`, "utf8").split(") ")[1].split(" "); return (Number(f[11]) + Number(f[12])) * 10; };
const mem = (pid, k) => Number(readFileSync(`/proc/${pid}/status`, "utf8").match(new RegExp(k + ":\\s+(\\d+)"))[1]) / 1024;
const oha = async (args, z) => JSON.parse((await run("taskset", ["-c", LOADGEN, "oha", "--no-tui", "--output-format", "json", "-z", `${z}s`, "-c", "64", "-r", "0", ...args.map((a) => (a.startsWith("/") && !a.startsWith("/tmp") ? base + a : a))], { maxBuffer: 1 << 28 })).stdout);
const med = (v) => [...v].sort((a, b) => a - b)[Math.floor(v.length / 2)];
const acc = {}, push = (k, o) => { for (const [f, v] of Object.entries(o)) ((acc[k] ??= {})[f] ??= []).push(v); };
const names = process.argv[4]?.split(",") ?? Object.keys(LANGS).filter((l) => l !== "rustc");
for (let r = 0; r < rounds; r++) for (const n of [1, 4]) for (let k = 0; k < names.length; k++) {
  const l = names[(k + r) % names.length];
  if (l === "blood4" && n === 1) continue; // four event loops, only for the four-core table
  wipe(db); copyFileSync(seed, db);
  const p = await start(l, 9200, db, CORES[n]);
  await sleep(200);
  push(`${l}.${n}`, { boot: p.bootMs, idle: mem(p.pid, "VmRSS") });
  await oha(SCEN.stats[0], 0.7); // warm-up, mainly for V8
  for (const [s, [args, want]] of Object.entries(SCEN)) {
    const c0 = cpu(p.pid), o = await oha(args, secs), used = cpu(p.pid) - c0;
    const codesSeen = o.statusCodeDistribution, good = codesSeen[want] ?? 0, total = Object.values(codesSeen).reduce((a, b) => a + b, 0);
    if (good !== total || good === 0) console.log(`WARNING ${l} ${s}: ${JSON.stringify(codesSeen)} ${JSON.stringify(o.errorDistribution)}`);
    push(`${l}.${n}.${s}`, { rps: good / o.summary.total, p50: o.latencyPercentiles.p50 * 1000, p99: o.latencyPercentiles.p99 * 1000, us: (used * 1000) / good });
  }
  push(`${l}.${n}`, { peak: mem(p.pid, "VmHWM") });
  p.kill("SIGKILL"); await p.exited;
}
const out = Object.fromEntries(Object.entries(acc).map(([k, o]) => [k, Object.fromEntries(Object.entries(o).map(([f, v]) => [f, { med: med(v), min: Math.min(...v), max: Math.max(...v) }]))]));
writeFileSync(process.argv[5] ?? "results.json", JSON.stringify(out, null, 1));
for (const n of [1, 4]) for (const s of Object.keys(SCEN)) {
  console.log(`\n${s}, ${n} core(s)`);
  for (const l of names) { const x = out[`${l}.${n}.${s}`]; if (!x) continue; console.log(`${l.padEnd(6)} ${x.rps.med.toFixed(0).padStart(7)} req/s (${x.rps.min.toFixed(0)}-${x.rps.max.toFixed(0)})  p50 ${x.p50.med.toFixed(2)}ms  p99 ${x.p99.med.toFixed(2)}ms  cpu ${x.us.med.toFixed(1)}us/req`); }
}
console.log("\nmemory and startup (4 cores)");
for (const l of names) { const x = out[`${l}.4`]; console.log(`${l.padEnd(6)} idle ${x.idle.med.toFixed(1)}MB  peak ${x.peak.med.toFixed(1)}MB  starts in ${x.boot.med.toFixed(0)}ms`); }
wipe(db); wipe(seed);
