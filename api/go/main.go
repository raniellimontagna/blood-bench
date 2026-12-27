package main

import (
	"crypto/rand"
	"database/sql"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net/http"
	"os"
	"strings"

	_ "github.com/mattn/go-sqlite3"
)

const schema = `CREATE TABLE IF NOT EXISTS links(code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0)`
const alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

type stats struct {
	Code   string `json:"code"`
	URL    string `json:"url"`
	Clicks int64  `json:"clicks"`
}

func validURL(u string) bool {
	if len(u) > 2048 || !(strings.HasPrefix(u, "http://") || strings.HasPrefix(u, "https://")) {
		return false
	}
	for i := range len(u) {
		if u[i] < 0x21 || u[i] > 0x7e {
			return false
		}
	}
	return true
}

func newCode() string {
	b := make([]byte, 7)
	rand.Read(b)
	for i := range b {
		b[i] = alphabet[b[i]%62]
	}
	return string(b)
}

func reply(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}

func fail(w http.ResponseWriter, status int, msg string) {
	reply(w, status, map[string]string{"error": msg})
}

func open(path string, conns int) *sql.DB {
	db, err := sql.Open("sqlite3", "file:"+path+"?_journal_mode=WAL&_synchronous=NORMAL&_busy_timeout=5000")
	if err != nil {
		log.Fatal(err)
	}
	db.SetMaxOpenConns(conns)
	db.SetMaxIdleConns(conns)
	return db
}

func prepare(db *sql.DB, q string) *sql.Stmt {
	s, err := db.Prepare(q)
	if err != nil {
		log.Fatal(err)
	}
	return s
}

func main() {
	writer, reader := open(os.Args[2], 1), open(os.Args[2], 4)
	if _, err := writer.Exec(schema); err != nil {
		log.Fatal(err)
	}
	insert := prepare(writer, "INSERT INTO links(code, url) VALUES(?, ?)")
	click := prepare(writer, "UPDATE links SET clicks = clicks + 1 WHERE code = ? RETURNING url")
	find := prepare(reader, "SELECT code, url, clicks FROM links WHERE code = ?")

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "ok") })
	mux.HandleFunc("POST /links", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			URL string `json:"url"`
		}
		body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 1<<20))
		if err != nil || json.Unmarshal(body, &in) != nil {
			fail(w, 400, "invalid json")
			return
		}
		if !validURL(in.URL) {
			fail(w, 400, "invalid url")
			return
		}
		code := newCode()
		if _, err := insert.Exec(code, in.URL); err != nil {
			fail(w, 500, "could not save")
			return
		}
		reply(w, 201, map[string]string{"code": code, "url": in.URL})
	})
	mux.HandleFunc("GET /links/{code}/stats", func(w http.ResponseWriter, r *http.Request) {
		var s stats
		err := find.QueryRow(r.PathValue("code")).Scan(&s.Code, &s.URL, &s.Clicks)
		if errors.Is(err, sql.ErrNoRows) {
			fail(w, 404, "unknown code")
		} else if err != nil {
			fail(w, 500, "database error")
		} else {
			reply(w, 200, s)
		}
	})
	mux.HandleFunc("GET /{code}", func(w http.ResponseWriter, r *http.Request) {
		var url string
		err := click.QueryRow(r.PathValue("code")).Scan(&url)
		if errors.Is(err, sql.ErrNoRows) {
			fail(w, 404, "unknown code")
		} else if err != nil {
			fail(w, 500, "database error")
		} else {
			w.Header().Set("Location", url)
			w.WriteHeader(302)
		}
	})
	log.Fatal(http.ListenAndServe("127.0.0.1:"+os.Args[1], mux))
}
