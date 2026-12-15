#!/bin/sh
set -eu

usage() {
    printf 'Usage: %s [create PURPOSE [--antigravity] [--shell] [--marui-execution] | list | remember-original | purge-revoked | revoke OWNER_ID | allow-antigravity OWNER_ID | deny-antigravity OWNER_ID | web-password]\n' "${0##*/}" >&2
    exit 2
}

case "$#" in
    0)
        set -- create --role user
        ;;
    1)
        if [ "$1" = web-password ]; then
            cd "$(dirname "$0")"
            exec docker compose exec gateway python -m scripts.keys web-password
        fi
        case "$1" in list|remember-original|purge-revoked) ;; *) usage ;; esac
        ;;
    2)
        case "$1" in
            create) set -- create --role user "--purpose=$2" ;;
            revoke|allow-antigravity|deny-antigravity) [ -n "$2" ] || usage ;;
            *) usage ;;
        esac
        ;;
    3|4|5)
        [ "$1" = create ] || usage
        purpose=$2
        shift 2
        for option do
            case "$option" in
                --antigravity|--shell|--marui-execution) ;;
                *) usage ;;
            esac
        done
        set -- create --role user "--purpose=$purpose" "$@"
        ;;
    *)
        usage
        ;;
esac

cd "$(dirname "$0")"
exec docker compose exec -T gateway python -m scripts.keys "$@"
