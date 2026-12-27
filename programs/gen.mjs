// Deterministic data: same seed, same files.
import { createWriteStream } from "node:fs";
let s = 42;
const rnd = () => { s |= 0; s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const syl = ["ba","co","di","fa","ge","lo","mi","no","pa","ra","se","ti","vu","xa","zo","que","tra","gla","pre","sto"];
const vocab = Array.from({ length: 50000 }, (_, i) => { let w = "", k = i; do { w += syl[k % 20]; k = Math.floor(k / 20); } while (k); return w + (i % 7 === 0 ? "s" : ""); });
const pick = () => vocab[Math.floor(Math.pow(rnd(), 3) * vocab.length)];
const words = createWriteStream("data/words.txt");
for (let l = 0; l < 500000; l++) { const a = []; for (let i = 0; i < 10; i++) a.push(pick()); words.write(a.join(" ") + "\n"); }
words.end();
const ev = createWriteStream("data/events.ndjson");
for (let i = 0; i < 400000; i++) ev.write(JSON.stringify({ id: i, user: "user_" + Math.floor(Math.pow(rnd(), 2) * 20000), amount: Math.floor(rnd() * 100000), active: rnd() < 0.7, tags: Array.from({ length: Math.floor(rnd() * 4) }, pick) }) + "\n");
ev.end();
