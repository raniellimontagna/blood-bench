// Change one line in each json program, then time check and release build. Files are restored at the end.
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
const L = {
  blood: { f: "blood/json.blood", d: "blood", re: /v\.len\(\), \d+\)/, w: (n) => `v.len(), ${n})`, check: ["blood", "check"], test: ["blood", "test"], build: ["blood", "build", "bench.json.main", "-o", "/tmp/bb-json"] },
  rust: { f: "rust/src/bin/json.rs", d: "rust", re: /take\(\d+\)/, w: (n) => `take(${n})`, check: ["cargo", "check", "-q", "--bin", "json", "--target-dir", "target100"], build: ["cargo", "build", "-q", "--release", "--bin", "json", "--target-dir", "target100"] },
  go: { f: "go/json/main.go", d: "go", re: /min\(\d+,/, w: (n) => `min(${n},`, check: ["go", "vet", "./json"], build: ["go", "build", "-o", "/tmp/bb-gojson", "./json"] },
};
const orig = Object.fromEntries(Object.entries(L).map(([l, c]) => [l, readFileSync(c.f, "utf8")]));
const t = {};
let n = 20;
try {
  for (let r = -1; r < 4; r++) for (const [l, c] of Object.entries(L)) for (const k of ["check", "test", "build"]) {
    if (!c[k]) continue;
    const next = orig[l].replace(c.re, c.w(++n));
    if (next === orig[l]) throw new Error("edit did not apply: " + l);
    writeFileSync(c.f, next);
    const s = process.hrtime.bigint();
    const x = spawnSync(c[k][0], c[k].slice(1), { cwd: c.d, encoding: "utf8" });
    const ms = Number(process.hrtime.bigint() - s) / 1e6;
    if (x.status !== 0) throw new Error(l + k + x.stderr + x.stdout);
    if (r >= 0) (t[`${l} ${k}`] ??= []).push(ms);
  }
} finally { for (const [l, c] of Object.entries(L)) writeFileSync(c.f, orig[l]); }
for (const [k, v] of Object.entries(t)) { v.sort((a, b) => a - b); console.log(k.padEnd(12), "min", v[0].toFixed(0).padStart(5), "ms   median", v[2].toFixed(0).padStart(5), "ms"); }
