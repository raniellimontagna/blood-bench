//! HTTP/1.1 with keep-alive and pipelining, one thread for each connection.
use std::io::{Read, Write};
use std::net::TcpStream;

const MAX_HEAD: usize = 16 * 1024;
const MAX_BODY: usize = 64 * 1024;

pub struct Request<'a> { pub method: &'a str, pub path: &'a str, pub body: &'a [u8] }

pub struct Reply { pub status: &'static str, pub kind: &'static str, pub location: String, pub body: String }

impl Reply {
    pub fn json(status: &'static str, body: String) -> Reply {
        Reply { status, kind: "application/json", location: String::new(), body }
    }
}

/// Where the body starts and ends in the buffer, and whether the connection goes on after it.
struct Framing { head: usize, end: usize, keep: bool }

enum Step { More, Refuse(&'static str), Ready(Framing) }

fn head_end(bytes: &[u8], from: usize) -> Option<usize> {
    let mut i = if from > 3 { from } else { 3 };
    while i < bytes.len() {
        if bytes[i] == b'\n' && bytes[i - 1] == b'\r' && bytes[i - 2] == b'\n' && bytes[i - 3] == b'\r' { return Some(i + 1) }
        i += 1;
    }
    None
}

fn token(text: &str) -> bool {
    !text.is_empty() && text.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_' || b == b'.' || b == b'!' || b == b'~' || b == b'*' || b == b'+')
}

fn frame(bytes: &[u8], scanned: usize) -> Step {
    let Some(head) = head_end(bytes, scanned) else {
        return if bytes.len() >= MAX_HEAD { Step::Refuse("431 Request Header Fields Too Large") } else { Step::More };
    };
    let Ok(text) = std::str::from_utf8(&bytes[0..head - 4]) else { return Step::Refuse("400 Bad Request") };
    let mut lines = text.split("\r\n");
    let first = lines.next().unwrap_or("");
    let mut words = first.split(' ');
    let (method, target, version) = (words.next().unwrap_or(""), words.next().unwrap_or(""), words.next().unwrap_or(""));
    let mut keep = version == "HTTP/1.1";
    if words.next().is_some() || !token(method) || !target.starts_with('/') || !(keep || version == "HTTP/1.0") {
        return Step::Refuse("400 Bad Request");
    }
    let (mut length, mut has_length, mut hosts) = (0usize, false, 0);
    for line in lines {
        let Some((name, value)) = line.split_once(':') else { return Step::Refuse("400 Bad Request") };
        if !token(name) { return Step::Refuse("400 Bad Request") }
        let value = value.trim_matches(|c: char| c == ' ' || c == '\t');
        if name.eq_ignore_ascii_case("content-length") {
            if has_length || value.is_empty() || value.len() > 9 || !value.bytes().all(|b| b.is_ascii_digit()) {
                return Step::Refuse("400 Bad Request");
            }
            has_length = true;
            length = value.parse::<usize>().unwrap_or(0);
        } else if name.eq_ignore_ascii_case("transfer-encoding") {
            return Step::Refuse("501 Not Implemented");
        } else if name.eq_ignore_ascii_case("host") {
            hosts += 1;
        } else if name.eq_ignore_ascii_case("connection") && value.eq_ignore_ascii_case("close") {
            keep = false;
        }
    }
    if hosts > 1 || (hosts == 0 && version == "HTTP/1.1") { return Step::Refuse("400 Bad Request") }
    if length > MAX_BODY { return Step::Refuse("413 Content Too Large") }
    if bytes.len() < head + length { return Step::More }
    Step::Ready(Framing { head, end: head + length, keep })
}

fn parse(bytes: &[u8], head: usize, end: usize) -> Option<Request<'_>> {
    let text = std::str::from_utf8(&bytes[0..head]).ok()?;
    let mut words = text.split(' ');
    let method = words.next()?;
    let target = words.next()?;
    let path = match target.split_once('?') { Some((path, _)) => path, None => target };
    Some(Request { method, path, body: &bytes[head..end] })
}

fn write(reply: &Reply, keep: bool, out: &mut String) {
    out.push_str("HTTP/1.1 ");
    out.push_str(reply.status);
    if !reply.kind.is_empty() {
        out.push_str("\r\nContent-Type: ");
        out.push_str(reply.kind);
    }
    if !reply.location.is_empty() {
        out.push_str("\r\nLocation: ");
        out.push_str(&reply.location);
    }
    if !keep { out.push_str("\r\nConnection: close"); }
    out.push_str("\r\nContent-Length: ");
    out.push_str(&reply.body.len().to_string());
    out.push_str("\r\n\r\n");
    out.push_str(&reply.body);
}

pub fn serve<F: Fn(&Request) -> Reply>(mut stream: TcpStream, handle: F) {
    if stream.set_nodelay(true).is_err() { return }
    let mut buffer = vec![0u8; 4096];
    let (mut start, mut filled, mut scanned) = (0usize, 0usize, 0usize);
    let mut out = String::new();
    loop {
        // Answers every request that is already here, then writes once.
        out.clear();
        let mut keep = true;
        while keep && start < filled {
            match frame(&buffer[start..filled], scanned) {
                Step::More => {
                    scanned = if filled - start < MAX_HEAD { filled - start } else { 0 };
                    if head_end(&buffer[start..filled], 0).is_some() { scanned = 0; }
                    break;
                }
                Step::Refuse(status) => {
                    keep = false;
                    write(&Reply::json(status, String::from("{\"error\":\"bad request\"}")), keep, &mut out);
                }
                Step::Ready(framing) => {
                    keep = framing.keep;
                    let Some(request) = parse(&buffer[start..filled], framing.head, framing.end) else { return };
                    write(&handle(&request), keep, &mut out);
                    start += framing.end;
                    scanned = 0;
                }
            }
        }
        if !out.is_empty() && stream.write_all(out.as_bytes()).is_err() { return }
        if !keep { return }
        if start == filled {
            start = 0;
            filled = 0;
        } else if start > 0 {
            buffer.copy_within(start..filled, 0);
            filled -= start;
            start = 0;
        }
        if filled == buffer.len() { buffer.resize(filled * 2, 0); }
        let size = buffer.len();
        match stream.read(&mut buffer[filled..size]) {
            Ok(0) => return,
            Ok(count) => filled += count,
            Err(_) => return,
        }
    }
}
