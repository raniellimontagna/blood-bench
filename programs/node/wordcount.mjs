import { readFileSync } from "node:fs";

const counts = new Map();
for (const line of readFileSync(process.argv[2], "utf8").split("\n")) {
  for (const w of line.split(" ")) {
    if (w) counts.set(w, (counts.get(w) ?? 0) + 1);
  }
}
const list = [...counts].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
console.log(list.length);
for (const [w, n] of list.slice(0, 10)) console.log(`${w} ${n}`);
