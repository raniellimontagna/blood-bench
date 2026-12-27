package main

import (
	"cmp"
	"fmt"
	"os"
	"slices"
	"strings"
)

type entry struct {
	word string
	n    int
}

func main() {
	data, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	counts := map[string]int{}
	for w := range strings.FieldsSeq(string(data)) {
		counts[w]++
	}
	list := make([]entry, 0, len(counts))
	for w, n := range counts {
		list = append(list, entry{w, n})
	}
	slices.SortFunc(list, func(a, b entry) int {
		return cmp.Or(cmp.Compare(b.n, a.n), cmp.Compare(a.word, b.word))
	})
	fmt.Println(len(list))
	for _, e := range list[:min(10, len(list))] {
		fmt.Println(e.word, e.n)
	}
}
