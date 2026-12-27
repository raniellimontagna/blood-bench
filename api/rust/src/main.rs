use axum::{
    Json, Router,
    body::Bytes,
    extract::{Path, State},
    http::{StatusCode, header::LOCATION},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use rusqlite::{Connection, OptionalExtension};
use serde::{Deserialize, Serialize};
use std::sync::{
    Arc, Mutex,
    atomic::{AtomicUsize, Ordering},
};

const SCHEMA: &str = "CREATE TABLE IF NOT EXISTS links(code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0)";
const ALPHABET: &[u8; 62] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";

#[derive(Deserialize)]
struct NewLink { url: String }

#[derive(Serialize)]
struct Created { code: String, url: String }

#[derive(Serialize)]
struct Stats { code: String, url: String, clicks: i64 }

// Statements take microseconds, so handlers run them in place instead of paying for spawn_blocking.
struct Db { writer: Mutex<Connection>, readers: Vec<Mutex<Connection>>, next: AtomicUsize }

fn open(path: &str) -> Connection {
    let c = Connection::open(path).unwrap();
    c.execute_batch("PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;").unwrap();
    c
}

fn fail(status: StatusCode, msg: &str) -> Response {
    (status, Json(serde_json::json!({ "error": msg }))).into_response()
}

fn valid_url(u: &str) -> bool {
    u.len() <= 2048 && (u.starts_with("http://") || u.starts_with("https://")) && u.bytes().all(|b| (0x21..=0x7e).contains(&b))
}

fn new_code() -> String {
    rand::random::<[u8; 7]>().iter().map(|b| ALPHABET[(b % 62) as usize] as char).collect()
}

async fn create(State(db): State<Arc<Db>>, body: Bytes) -> Response {
    let Ok(link) = serde_json::from_slice::<NewLink>(&body) else { return fail(StatusCode::BAD_REQUEST, "invalid json") };
    if !valid_url(&link.url) {
        return fail(StatusCode::BAD_REQUEST, "invalid url");
    }
    let code = new_code();
    let saved = {
        let c = db.writer.lock().unwrap();
        c.prepare_cached("INSERT INTO links(code, url) VALUES(?, ?)").and_then(|mut s| s.execute((&code, &link.url)))
    };
    match saved {
        Ok(_) => (StatusCode::CREATED, Json(Created { code, url: link.url })).into_response(),
        Err(_) => fail(StatusCode::INTERNAL_SERVER_ERROR, "could not save"),
    }
}

async fn follow(State(db): State<Arc<Db>>, Path(code): Path<String>) -> Response {
    let found = {
        let c = db.writer.lock().unwrap();
        c.prepare_cached("UPDATE links SET clicks = clicks + 1 WHERE code = ? RETURNING url")
            .and_then(|mut s| s.query_row([&code], |r| r.get::<_, String>(0)).optional())
    };
    match found {
        Ok(Some(url)) => (StatusCode::FOUND, [(LOCATION, url)]).into_response(),
        Ok(None) => fail(StatusCode::NOT_FOUND, "unknown code"),
        Err(_) => fail(StatusCode::INTERNAL_SERVER_ERROR, "database error"),
    }
}

async fn stats(State(db): State<Arc<Db>>, Path(code): Path<String>) -> Response {
    let found = {
        let c = db.readers[db.next.fetch_add(1, Ordering::Relaxed) % db.readers.len()].lock().unwrap();
        c.prepare_cached("SELECT code, url, clicks FROM links WHERE code = ?").and_then(|mut s| {
            s.query_row([&code], |r| Ok(Stats { code: r.get(0)?, url: r.get(1)?, clicks: r.get(2)? })).optional()
        })
    };
    match found {
        Ok(Some(s)) => Json(s).into_response(),
        Ok(None) => fail(StatusCode::NOT_FOUND, "unknown code"),
        Err(_) => fail(StatusCode::INTERNAL_SERVER_ERROR, "database error"),
    }
}

#[tokio::main]
async fn main() {
    let args: Vec<String> = std::env::args().collect();
    let writer = open(&args[2]);
    writer.execute_batch(SCHEMA).unwrap();
    let readers = (0..4).map(|_| Mutex::new(open(&args[2]))).collect();
    let app = Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/links", post(create))
        .route("/links/{code}/stats", get(stats))
        .route("/{code}", get(follow))
        .with_state(Arc::new(Db { writer: Mutex::new(writer), readers, next: AtomicUsize::new(0) }));
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{}", args[1])).await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
