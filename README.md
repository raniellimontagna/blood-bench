<p align="center">
  <img src="charts/cover.webp" alt="Five test tubes in a rack: one red, one amber with a rattlesnake tail, and three clear ones" width="100%">
</p>

<h1 align="center">blood-bench</h1>

<p align="center">
  Two languages released in December 2026, <strong>Blood</strong> and <strong>Rattle</strong>,<br>
  against <strong>Rust</strong>, <strong>Go</strong> and <strong>Node</strong>: the same HTTP + SQLite API, five times.
</p>

<p align="center">
  <a href="https://ranimontagna.com/en/blog/blood-e-rattle-contra-rust-go-e-node"><img src="https://img.shields.io/badge/read_the_post-English-ddff6f?labelColor=0d1213" alt="Read the post in English"></a>
  <a href="https://ranimontagna.com/blog/blood-e-rattle-contra-rust-go-e-node"><img src="https://img.shields.io/badge/leia_o_post-Portugu%C3%AAs-ddff6f?labelColor=0d1213" alt="Leia o post em português"></a>
  <a href="https://ranimontagna.com/es/blog/blood-e-rattle-contra-rust-go-e-node"><img src="https://img.shields.io/badge/lee_el_post-Espa%C3%B1ol-ddff6f?labelColor=0d1213" alt="Lee el post en español"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-91a09a?labelColor=0d1213" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#results">Results</a> ·
  <a href="#how-it-was-measured">Method</a> ·
  <a href="#run-it-yourself">Run it yourself</a> ·
  <a href="#read-this-before-quoting-a-number">Caveats</a>
</p>

![Scoreboard with the position of the five languages in eleven rounds](charts/en/placar.webp)

- **[Blood](https://github.com/anomalyco/blood) wins the reads**, with one and with four cores, and falls behind Rust on writes.
- **[Rattle](https://github.com/anthropics/rattle) keeps pace with Rust.** The same source file in both compilers gives almost the same speed, and it rebuilds in 0.6 s.
- **None of the five lost a confirmed write** when the server was killed with `kill -9`, five times each.
- **Neither of the two new languages is ready for production**, and both projects say so.

## Results

Requests per second, median of six 2-second rounds, 64 connections. The best of each row is in bold.

| | Blood | Blood x4 | Rattle | Rust | Go | Node |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **One core** | | | | | | |
| Just answer | **91,952** | | 53,886 | 45,012 | 29,435 | 14,629 |
| Read from the database | **31,849** | | 24,565 | 22,793 | 12,281 | 10,373 |
| Redirect and count the click | 9,526 | | 13,509 | **13,688** | 9,248 | 7,859 |
| Create a link | 8,695 | | **12,255** | 10,609 | 7,746 | 4,508 |
| **Four cores** | | | | | | |
| Just answer | 97,219 | **296,745** | 239,600 | 141,640 | 93,121 | 15,328 |
| Read from the database | 32,849 | **96,241** | 70,954 | 69,616 | 43,856 | 9,970 |
| Redirect and count the click | 9,315 | 5,636 | **15,681** | 14,915 | 9,738 | 7,941 |
| Create a link | 8,789 | 6,111 | **13,798** | 12,790 | 8,816 | 4,847 |

`http.serve`, Blood's standard server, uses one thread. **Blood x4** is the same program with four listeners on the same port (`SO_REUSEPORT`), sharing the database.

### Is Rattle faster than Rust?

Not as a language. Rattle's server is hand-written and lean, and the Rust one uses axum. Since Rattle accepts a dialect of Rust, the very same files also compile with `rustc`, which removes the server from the comparison:

![The same code compiled by Rattle and by rustc](charts/en/controle.webp)

<details>
<summary><strong>More charts</strong>: scaling, slowest 1%, build time, memory and small programs</summary>
<br>

![How much each language gains from one to four cores](charts/en/escala.webp)
![The slowest 1% of the redirects](charts/en/cauda.webp)
![Build time of the API](charts/en/compilacao.webp)
![Server memory, idle and at its peak](charts/en/memoria.webp)
![CPU time in small programs](charts/en/programas.webp)

</details>

## How it was measured

![The load generator, on 8 cores, calls the server, on 1 or 4 cores, which uses SQLite](charts/en/teste.webp)

A link shortener with four routes. Each server had to pass 46 checks before being timed: the contract of the routes, broken JSON, invalid URLs, malformed HTTP, 3,000 concurrent redirects with an exact click count and, at the end, this:

![Write, confirm, kill, restart and check](charts/en/kill.webp)

| | Version | HTTP | SQLite |
| :--- | :--- | :--- | :--- |
| Blood | 0.0.25 | `http`, from the project itself | `bsqlite`, rewritten in Blood |
| Rattle | commit `3237c14`, `--unproved` | [written for this test](api/rattle/http.rs) | SQLite in C |
| Rust | 1.100.1 | axum | rusqlite (SQLite in C) |
| Go | 1.26.4 | net/http | go-sqlite3 (SQLite in C) |
| Node | 24.18 | node:http | node:sqlite (SQLite in C) |

Measured on December 27, 2026, on a Linux VM with a Xeon E5-2680 v4. Rounds are interleaved, and the server and the [oha](https://github.com/hatoo/oha) load generator are pinned to different cores.

## What is in here

```text
api/                the link shortener
  blood/ go/ node/ rattle/ rust/
  test.mjs          46 checks, including kill -9 in the middle of the writes
  bench.mjs         load test, writes the results-*.json files
  results*.json     raw numbers: median, minimum and maximum
  builds.json       build times and memory
programs/           n-body, word count and JSON, with no server or database
charts/render.py    draws every chart from the JSON files, in en, pt and es
```

## Run it yourself

You need Linux on x86-64 with AVX2, at least 12 cores (the server gets 0 to 3 and the load generator, 4 to 11), `oha`, the `sqlite3` command and the compilers you want to compare.

**1. Build** what you want to test. Node needs no build.

```bash
cd api
export GOAMD64=v3 RUSTFLAGS="-C target-cpu=x86-64-v3"

(cd rust && cargo build --release && cp target/release/api ../api-rust)
(cd go && go build -o ../api-go .)
(cd blood && blood build api.main -o ../api-blood) && cp api-blood api-blood4
```

**2. Test and measure.**

```bash
node test.mjs rust 9300                              # one language at a time
node bench.mjs 2 3 blood,blood4,rust,go,node my-results.json   # seconds, rounds, languages, output
```

Blood uses `io_uring` on Linux, and Docker blocks it by default. In a container, run with `--security-opt seccomp=unconfined`. Otherwise Blood falls back to `epoll`, and its numbers may change.

<details>
<summary><strong>Building the Rattle version</strong></summary>
<br>

Rattle does not distribute a compiler, and building one takes 4 to 6 hours and 32 GB of memory, according to its README. These results used the community build [Abreto/rattle-prebuilt](https://github.com/Abreto/rattle-prebuilt/releases/tag/build-3237c1496), whose hash matches the one [others got on their own](https://github.com/anthropics/rattle/issues/13).

Rattle's standard library is compiled with [`ci/library.sh`](https://github.com/iiviie/rattle-vs-rust/blob/7a3714fc3564680b453fac2bd3f9ce6b59c32f90/ci/library.sh), from iiviie/rattle-vs-rust. SQLite comes from the Rust build above.

```bash
# RATTLE: the compiler   RATTLE_ROOT: a clone of anthropics/rattle at 3237c14   LIB: output folder
RATTLE_ROOT=$RATTLE_ROOT bash path/to/library.sh $RATTLE $LIB
SQLITE="$PWD/$(find rust/target -name libsqlite3.a | head -1)"
bash rattle/build.sh $RATTLE $LIB "$SQLITE" "$PWD/api-rattle"

# Control: the same files with rustc
(cd rattle && rustc --edition 2024 -C opt-level=3 -L "$(dirname "$SQLITE")" -l static=sqlite3 -o ../api-rattle-rustc main.rs)
```

`--unproved` skips the proofs, so nothing guarantees memory safety. Do not run it anywhere that matters.

</details>

<details>
<summary><strong>Small programs</strong></summary>
<br>

```bash
cd programs && mkdir -p bin data && node gen.mjs     # same seed, same files
for p in nbody wordcount json; do
  (cd go && go build -o ../bin/go-$p ./$p)
  (cd blood && blood build bench.$p.main -o ../bin/blood-$p)
done
(cd rust && cargo build --release) && for p in nbody wordcount json; do cp rust/target/release/$p bin/rust-$p; done
for p in nbody wordcount; do bash rattle.sh $RATTLE $LIB rust/src/bin/$p.rs bin/rattle-$p; done
node bench.mjs 7                                     # fails if any output differs
```

`results-mac.json` has an earlier run with Blood 0.0.24 on an Apple M5, without Rattle, which only targets Linux.

</details>

## Read this before quoting a number

- **It compares whole packages**, not just compilers: each language with its server, its database library and its JSON.
- **The VM is shared**, so a gap under 10% counts as a tie.
- **`kill -9` kills the program, not the machine.** A power failure was not simulated.
- **Rattle's server only covers what this API needs.** That is an advantage over axum and net/http.
- **The default maps in Blood and Rattle use a predictable hash**, which helps them in the word count. Rust and Go protect against hostile keys by default.
- **Written with Claude Code.** Claude and Rattle both come from Anthropic. The `rustc` control above exists partly because of that.
- **Independent test**, with no ties to Anomaly or Anthropic.

Found something unfair to one of the languages? Open an issue or a pull request.

## Credits

[iiviie/rattle-vs-rust](https://github.com/iiviie/rattle-vs-rust) for the steps to compile Rattle's standard library, [Abreto/rattle-prebuilt](https://github.com/Abreto/rattle-prebuilt) for the compiler and [oha](https://github.com/hatoo/oha) for the load generator.

[MIT](LICENSE) © [Ranielli Montagna](https://ranimontagna.com)
