#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
flags=()
if [[ $OWRT_SPLIT == true ]]; then flags+=(--split); fi
log="$RUNNER_TEMP/builder-$OWRT_PHASE.log"
# Keep the job graph and rerun boundaries. Only preparation and errors
# need separate cards. Timings and disk readings stay in the step log.
summary=$GITHUB_STEP_SUMMARY
case "$OWRT_PHASE" in
    prepare|verify) ;;
    firmware) [[ $OWRT_STAGE == image ]] || unset GITHUB_STEP_SUMMARY ;;
    *) unset GITHUB_STEP_SUMMARY ;;
esac
# Surface the first definite package failure while other make jobs drain.
show_failures() {
    awk '{
        print
        if (!reported && match($0, /ERROR: (package|tools|toolchain|target)\/[a-zA-Z0-9_.\/+-]+ failed to build/)) {
            print "::error::" substr($0, RSTART, RLENGTH)
            reported=1
        }
        fflush()
    }'
}
if python3 -u tools/build.py "$OWRT_STAGE" --phase "$OWRT_PHASE" --group "$OWRT_GROUP" \
    --scope "$OWRT_SCOPE" --custom "$OWRT_PAIRS" --preset "$OWRT_PRESET" --docker "$OWRT_DOCKER_MODE" \
    --mode "$OWRT_MODE" "${flags[@]}" 2>&1 | tee "$log" | show_failures; then
    exit 0
fi
{
    printf '\n**%s / %s 失败**\n\n' "$OWRT_GROUP" "$OWRT_PHASE"
    grep -Eo 'ERROR: (package|tools|toolchain|target)/[a-zA-Z0-9_./+-]+ failed to build' "$log" |
        sort -u | head -20 | sed 's/^/- /' || true
    if [[ $OWRT_PHASE == packages ]]; then
        echo '请查看步骤日志中的 APK 预检结果或编译机对应包的 logs/package/…/compile.txt。'
        grep -F 'ValueError: APK 版本预检失败' "$log" | head -1 | cut -c1-600 || true
    fi
    if grep -Fq 'Missing or damaged image pair' "$log"; then
        echo '本机镜像不完整，请重跑 firmware 作业，生成缺失的镜像对。'
    elif grep -Fq 'Re-run prepare' "$log"; then
        echo '找不到当前运行所需的断点，请重跑 prepare 或新建增量运行。'
    else
        echo '临时故障可重跑失败作业。更新源码或修复脚本后，请新建增量运行。'
    fi
} >> "$summary"
exit 1
