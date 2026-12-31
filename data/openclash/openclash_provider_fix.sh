# Pass all subscription data as arguments, never Ruby source.
if [ -f "$CONFIG_FILE" ]; then
    ua=$(uci -q get 'openclash.@config_subscribe[0].sub_ua' 2>/dev/null || true)
    mode=$(uci -q get openclash.config.builder_policy 2>/dev/null || true)
    if [ "$mode" != off ]; then
        BUILDER_BOOTSTRAP=$(uci -q get openclash.config.builder_bootstrap || true)
        BUILDER_PROVIDER_RETRY=$(uci -q get openclash.config.builder_provider_retry || true)
        export BUILDER_BOOTSTRAP BUILDER_PROVIDER_RETRY
        if ! netstat -lnu 2>/dev/null | grep -Eq '[[:space:]](127\.0\.0\.1|0\.0\.0\.0):6053[[:space:]]'; then
            mode=provider
        fi
        ruby /usr/share/openclash/policy.rb "$CONFIG_FILE" "${ua:-clash.meta}" "${mode:-auto}" || {
            logger -t openclash "Builder policy rejected, original file retained"
            exit 1
        }
    fi
fi
