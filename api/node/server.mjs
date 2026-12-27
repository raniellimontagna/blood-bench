import { randomBytes } from "node:crypto";
import { createServer } from "node:http";
import { DatabaseSync } from "node:sqlite";

const [port, path] = process.argv.slice(2);
const db = new DatabaseSync(path);
db.exec("PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;");
db.exec("CREATE TABLE IF NOT EXISTS links(code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0)");
const insert = db.prepare("INSERT INTO links(code, url) VALUES(?, ?)");
const click = db.prepare("UPDATE links SET clicks = clicks + 1 WHERE code = ? RETURNING url");
const find = db.prepare("SELECT code, url, clicks FROM links WHERE code = ?");

const alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
const newCode = () => Array.from(randomBytes(7), (b) => alphabet[b % 62]).join("");
const validUrl = (u) => typeof u === "string" && u.length <= 2048 && /^https?:\/\/[\x21-\x7e]*$/.test(u);

const reply = (res, status, value) => {
  const body = JSON.stringify(value);
  res.writeHead(status, { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(body) }).end(body);
};
const fail = (res, status, error) => reply(res, status, { error });

const create = (req, res) => {
  const chunks = [];
  req.on("data", (c) => chunks.push(c));
  req.on("end", () => {
    let url;
    try {
      ({ url } = JSON.parse(Buffer.concat(chunks).toString()));
    } catch {
      return fail(res, 400, "invalid json");
    }
    if (!validUrl(url)) return fail(res, 400, "invalid url");
    const code = newCode();
    try {
      insert.run(code, url);
    } catch {
      return fail(res, 500, "could not save");
    }
    reply(res, 201, { code, url });
  });
};

createServer((req, res) => {
  const { method, url: path } = req;
  if (method === "POST" && path === "/links") return create(req, res);
  if (method !== "GET") return fail(res, 405, "method not allowed");
  if (path === "/health") return res.writeHead(200, { "Content-Type": "text/plain", "Content-Length": 2 }).end("ok");
  try {
    const s = /^\/links\/([^/]+)\/stats$/.exec(path);
    if (s) {
      const row = find.get(s[1]);
      return row ? reply(res, 200, row) : fail(res, 404, "unknown code");
    }
    const c = /^\/([^/]+)$/.exec(path);
    const row = c && click.get(c[1]);
    return row ? res.writeHead(302, { Location: row.url, "Content-Length": 0 }).end() : fail(res, 404, "unknown code");
  } catch {
    fail(res, 500, "database error");
  }
}).listen(Number(port), "127.0.0.1");
