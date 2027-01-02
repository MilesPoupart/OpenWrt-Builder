#!/bin/bash
set -euo pipefail
source "$OWRT_BUILDER/scripts/source.sh"
# Only write the feed list. The builder runs scripts/feeds in a clean environment.
: > feeds.conf
for d in "$OWRT_TREE"/customfeeds/*; do
    [[ -d $d ]] || continue
    printf 'src-link %s %s\n' "${d##*/}" "$d" >> feeds.conf
done
