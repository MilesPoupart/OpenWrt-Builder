# Sourced only from the isolated preparation step.
: "${OWRT_BUILDER:?}" "${OWRT_TREE:?}" "${OWRT_MIRRORS:?}"
[[ $PWD == "$OWRT_TREE" && -f include/toplevel.mk && -d customfeeds ]] || exit 2

fetch() {
    python3 "$OWRT_BUILDER/tools/sources.py" "$1" "$2"
}

github_partial_clone() {
    local key="$1/$2"
    if [[ $3 != use_default_branch ]]; then key+="@$3"; fi
    python3 "$OWRT_BUILDER/tools/sources.py" "$key" "$5" "$4"
}
