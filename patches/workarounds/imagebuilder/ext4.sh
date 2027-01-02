#!/bin/bash
# LEDE make-ext4fs 5c201be7 leaves the unused inode bitmap bits clear.
# Only operate on a filesystem just created in this ImageBuilder, before dd/gzip.
set -eu
bin=$(dirname "$0")
image=${@: -2:1}
[[ $image == "$PWD/"* || $image != /* ]] || [[ $image == "${TOPDIR:?}/"* ]]
[[ ! -L $image && ! -b $image && -d ${!#} ]]
"$bin/make_ext4fs" "$@"
export LC_ALL=C
if [[ -n ${SOURCE_DATE_EPOCH:-} ]]; then export E2FSPROGS_FAKE_TIME="$SOURCE_DATE_EPOCH"; fi
rc=0
log=$("$bin/e2fsck" -pf "$image" 2>&1) || rc=$?
if (( rc == 0 )); then exit 0; fi
printf '%s\n' "$log"
[[ $rc == 1 && $log == *"Padding at end of inode bitmap is not set. FIXED."* ]]
