# Sourced only from the isolated preparation step.
: "${OWRT_BUILDER:?}" "${OWRT_TREE:?}" "${OWRT_MIRRORS:?}"
[[ $PWD == "$OWRT_TREE" && -f include/toplevel.mk && -d customfeeds ]] || exit 2

fetch() {
    python3 "$OWRT_BUILDER/tools/sources.py" "$1" "$2"
}
