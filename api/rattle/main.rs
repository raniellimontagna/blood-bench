//! Link shortener in Rattle's Rust dialect. Rattle has no HTTP, JSON or SQLite library,
//! so this file has a small HTTP/1.1 server and JSON reader, and calls SQLite's C API.
mod db;
mod http;
mod json;
use db::Db;
use http::{Reply, Request};
use std::net::TcpListener;
use std::sync::Arc;
use std::thread;

fn valid_url(url: &str) -> bool {
    url.len() <= 2048
        && (url.starts_with("http://") || url.starts_with("https://"))
        && url.bytes().all(|b| b >= 0x21 && b <= 0x7e)
}

fn fail(status: &'static str, message: &str) -> Reply {
    let mut body = String::from("{\"error\":");
    json::quote(message, &mut body);
    body.push('}');
    Reply::json(status, body)
}

fn create(db: &Db, body: &[u8]) -> Reply {
    let Some(url) = json::url_field(body) else { return fail("400 Bad Request", "invalid json") };
    if !valid_url(&url) { return fail("400 Bad Request", "invalid url") }
    let Some(code) = db.create(&url) else { return fail("500 Internal Server Error", "could not save") };
    let mut out = String::from("{\"code\":");
    json::quote(&code, &mut out);
    out.push_str(",\"url\":");
    json::quote(&url, &mut out);
    out.push('}');
    Reply::json("201 Created", out)
}

fn follow(db: &Db, code: &str) -> Reply {
    match db.follow(code) {
        Ok(Some(url)) => Reply { status: "302 Found", kind: "", location: url, body: String::new() },
        Ok(None) => fail("404 Not Found", "unknown code"),
        Err(_) => fail("500 Internal Server Error", "database error"),
    }
}

fn stats(db: &Db, code: &str) -> Reply {
    match db.stats(code) {
        Ok(Some((url, clicks))) => {
            let mut out = String::from("{\"code\":");
            json::quote(code, &mut out);
            out.push_str(",\"url\":");
            json::quote(&url, &mut out);
            out.push_str(",\"clicks\":");
            out.push_str(&clicks.to_string());
            out.push('}');
            Reply::json("200 OK", out)
        }
        Ok(None) => fail("404 Not Found", "unknown code"),
        Err(_) => fail("500 Internal Server Error", "database error"),
    }
}

fn route(db: &Db, request: &Request) -> Reply {
    let path = request.path;
    let get = request.method == "GET";
    if path == "/health" {
        if !get { return fail("405 Method Not Allowed", "method not allowed") }
        return Reply { status: "200 OK", kind: "text/plain; charset=utf-8", location: String::new(), body: String::from("ok") };
    }
    if path == "/links" && request.method == "POST" { return create(db, request.body) }
    if !get { return fail("405 Method Not Allowed", "method not allowed") }
    if let Some(rest) = path.strip_prefix("/links/") {
        if let Some(code) = rest.strip_suffix("/stats") {
            if !code.contains('/') { return stats(db, code) }
        }
        return fail("404 Not Found", "not found");
    }
    match path.strip_prefix('/') {
        Some(code) if !code.is_empty() && !code.contains('/') => follow(db, code),
        _ => fail("404 Not Found", "not found"),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let db = Arc::new(Db::open(&args[2]));
    let address = format!("127.0.0.1:{}", args[1]);
    let listener = TcpListener::bind(address.as_str()).unwrap();
    for stream in listener.incoming() {
        if let Ok(stream) = stream {
            let db = db.clone();
            thread::spawn(move || http::serve(stream, |request: &Request| route(&db, request)));
        }
    }
}
