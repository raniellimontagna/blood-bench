import { spawn } from "node:child_process";
import { rmSync } from "node:fs";
export const LANGS = { blood: ["./api-blood"], blood4: ["./api-blood4"], rattle: ["./api-rattle"], rustc: ["./api-rattle-rustc"], rust: ["./api-rust"], go: ["./api-go"], node: ["node", "node/server.mjs"] };
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const wipe = (db) => ["", "-wal", "-shm", "-journal"].forEach((s) => rmSync(db + s, { force: true }));
export async function start(lang, port, db, pin) {
  const cmd = [...(pin ? ["taskset", "-c", pin] : []), ...LANGS[lang], String(port), db, ...(lang === "blood4" ? ["4"] : [])];
  const p = spawn(cmd[0], cmd.slice(1), { stdio: ["ignore", "ignore", "pipe"] });
  let err = "";
  p.stderr.on("data", (d) => (err += d));
  p.exited = new Promise((r) => p.on("exit", (code, sig) => r({ code, sig, err })));
  p.dead = false;
  p.exited.then(() => (p.dead = true));
  const t = performance.now();
  while (performance.now() - t < 15000) {
    if (p.dead) throw new Error(`${lang} died on startup: ${err}`);
    try { if ((await fetch(`http://127.0.0.1:${port}/health`)).ok) { p.bootMs = performance.now() - t; return p; } } catch {}
    await sleep(3);
  }
  p.kill("SIGKILL");
  throw new Error(`${lang} did not answer`);
}
