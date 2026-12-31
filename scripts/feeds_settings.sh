#!/bin/bash
set -euo pipefail
source "$BUILDER/scripts/source.sh"
# The lock already supplies all declared feeds. Never pull branch heads here.
: > feeds.conf
for d in "$TREE"/customfeeds/*; do
    [[ -d $d ]] || continue
    printf 'src-link %s %s\n' "${d##*/}" "$d" >> feeds.conf
done
./scripts/feeds update -a
./scripts/feeds install -a
