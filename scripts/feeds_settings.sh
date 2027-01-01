#!/bin/bash
set -euo pipefail
source "$BUILDER/scripts/source.sh"
# Index the feeds already fetched and patched for this build.
: > feeds.conf
for d in "$TREE"/customfeeds/*; do
    [[ -d $d ]] || continue
    printf 'src-link %s %s\n' "${d##*/}" "$d" >> feeds.conf
done
./scripts/feeds update -a
./scripts/feeds install -a
