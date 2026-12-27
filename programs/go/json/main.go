package main

import (
	"cmp"
	"encoding/json"
	"fmt"
	"os"
	"slices"
	"strings"
)

type Event struct {
	ID     uint64   `json:"id"`
	User   string   `json:"user"`
	Amount uint64   `json:"amount"`
	Active bool     `json:"active"`
	Tags   []string `json:"tags"`
}

type entry struct {
	user  string
	total uint64
}

func main() {
	data, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	totals := map[string]uint64{}
	tags := 0
	for line := range strings.SplitSeq(strings.TrimSpace(string(data)), "\n") {
		var e Event
		if err := json.Unmarshal([]byte(line), &e); err != nil {
			panic(err)
		}
		tags += len(e.Tags)
		if e.Active {
			totals[e.User] += e.Amount
		}
	}
	list := make([]entry, 0, len(totals))
	for u, t := range totals {
		list = append(list, entry{u, t})
	}
	slices.SortFunc(list, func(a, b entry) int {
		return cmp.Or(cmp.Compare(b.total, a.total), cmp.Compare(a.user, b.user))
	})
	fmt.Println(len(list), tags)
	for _, e := range list[:min(10, len(list))] {
		fmt.Println(e.user, e.total)
	}
}
