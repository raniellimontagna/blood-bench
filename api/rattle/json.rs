//! Strict JSON: reads the "url" of an object, checks everything else, and writes strings.
struct Reader<'a> { text: &'a [u8], at: usize }

const MAX_DEPTH: u32 = 64;

impl<'a> Reader<'a> {
    fn peek(&self) -> u8 { if self.at < self.text.len() { self.text[self.at] } else { 0 } }

    fn space(&mut self) {
        while self.at < self.text.len() && matches!(self.text[self.at], b' ' | b'\t' | b'\n' | b'\r') { self.at += 1; }
    }

    fn take(&mut self, byte: u8) -> Option<()> {
        if self.peek() != byte { return None }
        self.at += 1;
        Some(())
    }

    fn word(&mut self, word: &[u8]) -> Option<()> {
        for b in word { self.take(*b)?; }
        Some(())
    }

    fn hex(&mut self) -> Option<u32> {
        let mut value = 0u32;
        for _ in 0..4 {
            let digit = (self.peek() as char).to_digit(16)?;
            value = value * 16 + digit;
            self.at += 1;
        }
        Some(value)
    }

    fn string(&mut self) -> Option<String> {
        self.take(b'"')?;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let from = self.at;
            while self.at < self.text.len() && self.text[self.at] != b'"' && self.text[self.at] != b'\\' && self.text[self.at] >= 0x20 { self.at += 1; }
            out.extend_from_slice(&self.text[from..self.at]);
            if self.at >= self.text.len() || self.text[self.at] < 0x20 { return None }
            self.at += 1;
            if self.text[self.at - 1] == b'"' { return String::from_utf8(out).ok() }
            let escape = self.peek();
            self.at += 1;
            match escape {
                b'"' | b'\\' | b'/' => out.push(escape),
                b'b' => out.push(8),
                b'f' => out.push(12),
                b'n' => out.push(b'\n'),
                b'r' => out.push(b'\r'),
                b't' => out.push(b'\t'),
                b'u' => {
                    let mut value = self.hex()?;
                    if value >= 0xd800 && value < 0xdc00 {
                        self.word(b"\\u")?;
                        let low = self.hex()?;
                        if low < 0xdc00 || low > 0xdfff { return None }
                        value = 0x10000 + (value - 0xd800) * 1024 + (low - 0xdc00);
                    }
                    let mut bytes = [0u8; 4];
                    out.extend_from_slice(char::from_u32(value)?.encode_utf8(&mut bytes).as_bytes());
                }
                _ => return None,
            }
        }
    }

    fn digits(&mut self) -> Option<()> {
        if !self.peek().is_ascii_digit() { return None }
        while self.peek().is_ascii_digit() { self.at += 1; }
        Some(())
    }

    fn number(&mut self) -> Option<()> {
        if self.peek() == b'-' { self.at += 1; }
        if self.peek() == b'0' { self.at += 1; } else { self.digits()?; }
        if self.peek() == b'.' { self.at += 1; self.digits()?; }
        if matches!(self.peek(), b'e' | b'E') {
            self.at += 1;
            if matches!(self.peek(), b'+' | b'-') { self.at += 1; }
            self.digits()?;
        }
        Some(())
    }

    fn skip(&mut self, depth: u32) -> Option<()> {
        if depth > MAX_DEPTH { return None }
        self.space();
        match self.peek() {
            b'"' => { self.string()?; }
            b'{' => { self.object(depth + 1)?; }
            b'[' => {
                self.at += 1;
                self.space();
                if self.peek() == b']' { self.at += 1; } else {
                    loop {
                        self.skip(depth + 1)?;
                        self.space();
                        if self.peek() == b',' { self.at += 1; continue }
                        self.take(b']')?;
                        break;
                    }
                }
            }
            b't' => self.word(b"true")?,
            b'f' => self.word(b"false")?,
            b'n' => self.word(b"null")?,
            _ => self.number()?,
        }
        Some(())
    }

    /// Reads an object. At the top level, gives its "url".
    fn object(&mut self, depth: u32) -> Option<Option<String>> {
        self.take(b'{')?;
        let mut url: Option<String> = None;
        self.space();
        if self.peek() == b'}' { self.at += 1; return Some(url) }
        loop {
            self.space();
            let key = self.string()?;
            self.space();
            self.take(b':')?;
            self.space();
            if depth == 0 && key == "url" {
                if url.is_some() { return None }
                url = Some(self.string()?);
            } else {
                self.skip(depth)?;
            }
            self.space();
            if self.peek() == b',' { self.at += 1; continue }
            self.take(b'}')?;
            return Some(url);
        }
    }
}

pub fn url_field(body: &[u8]) -> Option<String> {
    let mut reader = Reader { text: body, at: 0 };
    reader.space();
    let url = reader.object(0)?;
    reader.space();
    if reader.at != body.len() { return None }
    url
}

/// Writes a JSON string. The callers' text is always visible ASCII, but this is right for any.
pub fn quote(text: &str, out: &mut String) {
    out.push('"');
    for c in text.chars() {
        if c == '"' || c == '\\' { out.push('\\'); out.push(c); }
        else if (c as u32) < 0x20 { out.push_str(&format!("\\u{:04x}", c as u32)); }
        else { out.push(c); }
    }
    out.push('"');
}
