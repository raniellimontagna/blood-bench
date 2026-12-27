//! SQLite through its C API: one connection that writes and four that read, as in the Rust version.
use std::fs::File;
use std::io::Read;
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};

pub struct Raw { _private: u8 }

unsafe extern "C" {
    fn sqlite3_open_v2(path: *const u8, db: *mut *mut Raw, flags: i32, vfs: *const u8) -> i32;
    fn sqlite3_exec(db: *mut Raw, sql: *const u8, call: *const u8, data: *const u8, error: *const u8) -> i32;
    fn sqlite3_prepare_v3(db: *mut Raw, sql: *const u8, len: i32, flags: u32, out: *mut *mut Raw, tail: *const u8) -> i32;
    fn sqlite3_bind_text(statement: *mut Raw, at: i32, text: *const u8, len: i32, free: *const u8) -> i32;
    fn sqlite3_step(statement: *mut Raw) -> i32;
    fn sqlite3_reset(statement: *mut Raw) -> i32;
    fn sqlite3_column_text(statement: *mut Raw, at: i32) -> *const u8;
    fn sqlite3_column_bytes(statement: *mut Raw, at: i32) -> i32;
    fn sqlite3_column_int64(statement: *mut Raw, at: i32) -> i64;
}

const ROW: i32 = 100;
const DONE: i32 = 101;
const PERSISTENT: u32 = 1;
const OPEN: i32 = 2 | 4 | 0x8000; // read and write, create, and no mutex of its own
const SCHEMA: &str = "PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; CREATE TABLE IF NOT EXISTS links(code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0);\0";
const ALPHABET: &[u8; 62] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";

struct Statement(*mut Raw);
struct Writer { insert: Statement, click: Statement, random: File }

// A connection's statements are only used under the lock of the struct that owns them.
unsafe impl Send for Statement {}

pub struct Db { writer: Mutex<Writer>, readers: Vec<Mutex<Statement>>, next: AtomicUsize }

fn connect(path: &str) -> *mut Raw {
    let mut name = String::from(path);
    name.push('\0');
    let mut db: *mut Raw = std::ptr::null_mut();
    let none: *const u8 = std::ptr::null();
    let opened = unsafe { sqlite3_open_v2(name.as_ptr(), &mut db, OPEN, none) };
    assert!(opened == 0, "cannot open the database");
    let ready = unsafe { sqlite3_exec(db, SCHEMA.as_ptr(), none, none, none) };
    assert!(ready == 0, "cannot set up the database");
    db
}

fn prepare(db: *mut Raw, sql: &str) -> Statement {
    let mut out: *mut Raw = std::ptr::null_mut();
    let status = unsafe { sqlite3_prepare_v3(db, sql.as_ptr(), sql.len() as i32, PERSISTENT, &mut out, std::ptr::null()) };
    assert!(status == 0, "cannot prepare a statement");
    Statement(out)
}

impl Statement {
    /// The text has to outlive the step, which `reset` ends.
    fn bind(&self, at: i32, text: &str) -> bool {
        unsafe { sqlite3_bind_text(self.0, at, text.as_ptr(), text.len() as i32, std::ptr::null()) == 0 }
    }

    fn text(&self, at: i32) -> String {
        let start = unsafe { sqlite3_column_text(self.0, at) };
        let count = unsafe { sqlite3_column_bytes(self.0, at) } as usize;
        if start.is_null() { return String::new() }
        let bytes = unsafe { std::slice::from_raw_parts(start, count) };
        String::from_utf8_lossy(bytes).into_owned()
    }
}

impl Db {
    pub fn open(path: &str) -> Db {
        let db = connect(path);
        let writer = Writer {
            insert: prepare(db, "INSERT INTO links(code, url) VALUES(?, ?)"),
            click: prepare(db, "UPDATE links SET clicks = clicks + 1 WHERE code = ? RETURNING url"),
            random: File::open("/dev/urandom").unwrap(),
        };
        let mut readers = Vec::new();
        for _ in 0..4 { readers.push(Mutex::new(prepare(connect(path), "SELECT url, clicks FROM links WHERE code = ?"))); }
        Db { writer: Mutex::new(writer), readers, next: AtomicUsize::new(0) }
    }

    pub fn create(&self, url: &str) -> Option<String> {
        let mut writer = self.writer.lock().unwrap();
        let mut random = [0u8; 7];
        writer.random.read_exact(&mut random).ok()?;
        let mut code = String::new();
        for b in random { code.push(ALPHABET[(b % 62) as usize] as char); }
        let insert = &writer.insert;
        let bound = insert.bind(1, &code) && insert.bind(2, url);
        let stepped = bound && unsafe { sqlite3_step(insert.0) } == DONE;
        let reset = unsafe { sqlite3_reset(insert.0) } == 0;
        if stepped && reset { Some(code) } else { None }
    }

    /// An UPDATE with RETURNING changes the row in its first step, and commits when it is done.
    pub fn follow(&self, code: &str) -> Result<Option<String>, ()> {
        let writer = self.writer.lock().unwrap();
        let click = &writer.click;
        let mut status = if click.bind(1, code) { unsafe { sqlite3_step(click.0) } } else { 1 };
        let mut url: Option<String> = None;
        if status == ROW {
            url = Some(click.text(0));
            status = unsafe { sqlite3_step(click.0) };
        }
        let reset = unsafe { sqlite3_reset(click.0) } == 0;
        if status == DONE && reset { Ok(url) } else { Err(()) }
    }

    pub fn stats(&self, code: &str) -> Result<Option<(String, i64)>, ()> {
        let turn = self.next.fetch_add(1, Ordering::Relaxed) % self.readers.len();
        let find = self.readers[turn].lock().unwrap();
        let status = if find.bind(1, code) { unsafe { sqlite3_step(find.0) } } else { 1 };
        let row = if status == ROW { Some((find.text(0), unsafe { sqlite3_column_int64(find.0, 1) })) } else { None };
        let reset = unsafe { sqlite3_reset(find.0) } == 0;
        if (status == ROW || status == DONE) && reset { Ok(row) } else { Err(()) }
    }
}
