#!/bin/bash
# rattle.sh COMPILER LIB SOURCE OUT: one-file program with Rattle, -O3, no proofs.
set -euo pipefail
L=$2; std=core,os,access,heap,global,alloc,std
exec "$1" build --unproved -O3 ${WP:+--whole-program} --crate-name app --library-crates $std --output "$4" \
  core=$L/core.rti os=$L/os.rti,core access=$L/access.rti,core heap=$L/heap.rti,core,os,access global=$L/global.rti,core,heap \
  alloc=$L/alloc.rti,core,global,heap std=$L/std.rti,core,os,access,heap,global,alloc "app=$3,core,alloc,std"
