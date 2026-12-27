// Interleaved rounds, one process at a time. CPU cycles are the main metric: the machine is shared.
import { spawnSync } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
const langs = ["blood", "rust", "rust_max", "go", "node"];
const loads = [["hello", [], 15], ["nbody", ["5000000"], 5], ["wordcount", ["data/words.txt"], 5], ["json", ["data/events.ndjson"], 5]];
const med = (v) => [...v].sort((a, b) => a - b)[Math.floor(v.length / 2)];
const num = (e, re) => Number(e.match(re)[1]);
const out = {};
for (const [p, a, rounds] of loads) {
  const ls = langs.filter((l) => l === "node" || existsSync(`bin/${l}-${p}`));
  const t = Object.fromEntries(ls.map((l) => [l, []]));
  for (let r = -1; r < rounds; r++) for (let k = 0; k < ls.length; k++) {
    const l = ls[(k + r + 1) % ls.length];
    const c = l === "node" ? [process.execPath, `node/${p}.mjs`] : [`bin/${l}-${p}`];
    const s = process.hrtime.bigint();
    const x = spawnSync("/usr/bin/time", ["-l", ...c, ...a], { encoding: "utf8" });
    const wall = Number(process.hrtime.bigint() - s) / 1e6;
    if (x.status !== 0) throw new Error(`${l} ${p} exit ${x.status}`);
    const e = x.stderr;
    if (r >= 0) t[l].push({ wall, cpu: (num(e, /([\d.]+) user/) + num(e, /([\d.]+) sys/)) * 1000, cyc: num(e, /(\d+)\s+cycles/) / 1e6, ins: num(e, /(\d+)\s+instructions/) / 1e6, mb: num(e, /(\d+)\s+maximum resident/) / 1048576 });
  }
  console.log(`\n${p} (${rounds} rounds, median)`);
  const base = med(t.blood.map((x) => x.cyc));
  for (const l of ls) {
    const m = Object.fromEntries(["cyc", "ins", "cpu", "mb", "wall"].map((k) => [k, med(t[l].map((x) => x[k]))]));
    m.wallMin = Math.min(...t[l].map((x) => x.wall)); m.cycMin = Math.min(...t[l].map((x) => x.cyc)); m.cycMax = Math.max(...t[l].map((x) => x.cyc));
    out[`${p}.${l}`] = m;
    console.log(`${l.padEnd(9)} cycles ${m.cyc.toFixed(0).padStart(6)}M (${m.cycMin.toFixed(0)}-${m.cycMax.toFixed(0)}) ${(m.cyc / base).toFixed(2).padStart(6)}x  instr ${m.ins.toFixed(0).padStart(6)}M  cpu ${m.cpu.toFixed(0).padStart(5)}ms  wall min ${m.wallMin.toFixed(0).padStart(5)}ms  RAM ${m.mb.toFixed(0).padStart(4)}MB`);
  }
}
writeFileSync("results-mac.json", JSON.stringify(out, null, 1));
