# Builder settings are independent of the subscription and the upstream LuCI UI.
if [ -f "$CONFIG_FILE" ]; then
    legacy=$(uci -q get openclash.config.builder_policy || true)
    [ "$legacy" != off ] || exit 0
    setting() { uci -q get "firmware.main.$1" || true; }
    BUILDER_UA=$(setting ua)
    BUILDER_DNS=
    BUILDER_PLAY=$(setting play)
    BUILDER_ZT=$(setting zerotier)
    BUILDER_CN=$(setting geoip)
    BUILDER_BOOTSTRAP=$(setting bootstrap)
    BUILDER_PROVIDER_RETRY=$(setting retry)
    [ -n "$BUILDER_BOOTSTRAP" ] || BUILDER_BOOTSTRAP=$(uci -q get openclash.config.builder_bootstrap || true)
    [ -n "$BUILDER_PROVIDER_RETRY" ] || BUILDER_PROVIDER_RETRY=$(uci -q get openclash.config.builder_provider_retry || true)
    port=
    case "$(setting dns)" in
        smartdns)
            if [ "$(uci -q get smartdns.@smartdns[0].enabled)" = 1 ]; then
                port=$(uci -q get smartdns.@smartdns[0].port || true)
            fi ;;
        local) port=$(setting port) ;;
    esac
    case "$port" in
        ''|*[!0-9]*) ;;
        *)
            if [ "$port" -ge 1 ] && [ "$port" -le 65535 ] &&
               [ "$port" != "$(uci -q get openclash.config.dns_port || true)" ] &&
               timeout 4 nslookup example.com "127.0.0.1:$port" >/dev/null 2>&1; then
                BUILDER_DNS="127.0.0.1:$port"
            fi ;;
    esac
    if [ -z "$BUILDER_DNS" ]; then
        case "$(setting dns)" in
            smartdns|local) logger -t openclash "Local DNS unavailable, keeping subscription DNS" ;;
        esac
    fi
    export BUILDER_UA BUILDER_DNS BUILDER_PLAY BUILDER_ZT BUILDER_CN BUILDER_BOOTSTRAP BUILDER_PROVIDER_RETRY
    ua=
    i=0
    name=${CONFIG_FILE##*/}
    while sub=$(uci -q get "openclash.@config_subscribe[$i].name"); do
        if [ "${name%.*}" = "${sub%.*}" ] || [ "$name" = "$sub.yaml" ]; then
            ua=$(uci -q get "openclash.@config_subscribe[$i].sub_ua" || true)
            break
        fi
        i=$((i+1))
    done
    ruby /usr/share/openclash/policy.rb "$CONFIG_FILE" "${ua:-clash.meta}" "${legacy:-auto}" ||
        logger -t openclash "Builder policy skipped, original file retained"
fi
