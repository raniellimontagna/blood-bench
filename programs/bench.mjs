// Small programs on Linux (run from programs/): CPU time (user + sys) from /usr/bin/time, interleaved rounds, one process at a time.
import { spawnSync } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
const ROUNDS = Number(process.argv[2] ?? 7), CORE = "5";
const langs = ["blood", "rattle", "rust", "go", "node"];
const loads = [["nbody", ["5000000"]], ["wordcount", ["data/words.txt"]], ["json", ["data/events.ndjson"]]];
const med = (v) => [...v].sort((a, b) => a - b)[Math.floor(v.length / 2)];
const out = {};
for (const [p, a] of loads) {
  const ls = langs.filter((l) => l === "node" || existsSync(`bin/${l}-${p}`)), t = Object.fromEntries(ls.map((l) => [l, []]));
  let want;
  for (let r = -1; r < ROUNDS; r++) for (let k = 0; k < ls.length; k++) {
    const l = ls[(k + r + 1) % ls.length], c = l === "node" ? [process.execPath, `node/${p}.mjs`] : [`bin/${l}-${p}`];
    const x = spawnSync("taskset", ["-c", CORE, "/usr/bin/time", "-f", "T %U %S %M", ...c, ...a], { encoding: "utf8" });
    if (x.status !== 0) throw new Error(`${l} ${p} exit ${x.status}: ${x.stderr}`);
    want ??= x.stdout;
    if (x.stdout !== want) throw new Error(`${l} ${p}: different output`);
    const [, u, s, m] = x.stderr.match(/T ([\d.]+) ([\d.]+) (\d+)/);
    if (r >= 0) t[l].push({ ms: (Number(u) + Number(s)) * 1000, mb: Number(m) / 1024 });
  }
  for (const l of ls) {
    const ms = t[l].map((x) => x.ms), o = (out[`${p}.${l}`] = { ms: med(ms), min: Math.min(...ms), max: Math.max(...ms), mb: med(t[l].map((x) => x.mb)) });
    console.log(`${p.padEnd(10)} ${l.padEnd(7)} ${o.ms.toFixed(0).padStart(6)} ms (${o.min.toFixed(0)}-${o.max.toFixed(0)})  ${o.mb.toFixed(0)} MB`);
  }
}
writeFileSync("results.json", JSON.stringify(out, null, 1));
