import { readFileSync } from "node:fs";

const totals = new Map();
let tags = 0;
for (const line of readFileSync(process.argv[2], "utf8").split("\n")) {
  if (!line) continue;
  const e = JSON.parse(line);
  tags += e.tags.length;
  if (e.active) totals.set(e.user, (totals.get(e.user) ?? 0) + e.amount);
}
const list = [...totals].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
console.log(`${list.length} ${tags}`);
for (const [u, t] of list.slice(0, 10)) console.log(`${u} ${t}`);
