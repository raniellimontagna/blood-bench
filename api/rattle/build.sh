#!/bin/bash
# build.sh COMPILER LIB SQLITE_OBJECT OUT: compiles the API with Rattle (-O3, no proofs) and links SQLite.
set -euo pipefail
rattle=$1; lib=$2; sqlite=$3; out=$4; cd "$(dirname "$0")"; work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
library=core,os,access,heap,global,alloc,std; crates=(core os access heap global alloc std)
interfaces=(); bodies=(); objects=()
for c in "${crates[@]}"; do
  interfaces+=(--interface "$lib/$c.rti" --codegen-interface "$lib/$c.rtc"); bodies+=("$lib/$c.rtb"); objects+=("$lib/$c.rto")
done
app() { local step=$1; shift; "$rattle" "$step" --crate-name app --library-crates $library --threads 4 "$@"; }
app interface "${interfaces[@]}" --codegen-output "$work/app.rtc" --output "$work/app.rti" main.rs
app bodies "${interfaces[@]}" --output "$work/app.rtb" main.rs
app object -O3 --output "$work/app.rto" "$work/app.rtb" "${bodies[@]}"
app imports --output "$work/imports.o" "$work/app.rto" "${objects[@]}"
cc -O2 "$work/imports.o" "$sqlite" -o "$work/image" -lm -lpthread
app link --unproved --foreign-stack 1048576 --image "$work/image" --output "$out" "$work/app.rto" "${objects[@]}"
