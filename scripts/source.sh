# Sourced only from the isolated preparation step.
: "${BUILDER:?}" "${TREE:?}" "${MIRRORS:?}"
[[ $PWD == "$TREE" && -f include/toplevel.mk && -d customfeeds ]] || exit 2

fetch() {
    python3 "$BUILDER/tools/sources.py" "$1" "$2"
}

github_partial_clone() {
    local key="$1/$2"
    if [[ $3 != use_default_branch ]]; then key+="@$3"; fi
    python3 "$BUILDER/tools/sources.py" "$key" "$5" "$4"
}
