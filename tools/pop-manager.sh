#!/bin/sh
# Forced command for the Home Assistant key. Never evaluate the requested text.
set -eu
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
cd /data/cactus-test
command_text=${SSH_ORIGINAL_COMMAND-}
case "$command_text" in
    needle) export LD_LIBRARY_PATH=.; exec ./needle-worker ;;
    whistle) export LD_LIBRARY_PATH=.; exec ./whistle-worker ;;
    status) ;;
    'install needle'|'update needle'|'rollback needle') model=needle3.cact ;;
    'install whistle'|'update whistle'|'rollback whistle') model=whistle.cact ;;
    *) echo 'Unsupported command' >&2; exit 64 ;;
esac

fail() {
    echo "$1" >&2
    exit 1
}

regular() {
    [ ! -L "$1" ] && [ -f "$1" ] && [ -s "$1" ]
}

model_status() {
    version=missing
    actions=
    if regular "$1"; then
        # Atomic replacement changes inode. Avoid hashing both models every poll.
        version=$(ls -lin "$1" | awk '{print $1 "-" $6}')
        actions='"restart"'
        if regular "$1.next" && regular "$1.next.sha256"; then
            actions="$actions,\"update\""
        fi
        if regular "$1.previous"; then
            actions="$actions,\"rollback\""
        fi
    elif regular "$1.next" && regular "$1.next.sha256"; then
        actions='"install"'
    fi
    printf '{"version":"%s","actions":[%s]}' "$version" "$actions"
}

status() {
    memory=$(awk '/^MemAvailable:/ {available=$2} /^MemFree:/ {free=$2}
        END {print int((available == "" ? free : available)/1024)}' /proc/meminfo)
    storage=$(df -Pk . | awk 'END {print int($4/1024)}')
    printf '{"models":{"needle":%s,"whistle":%s},"memory_available_mb":%d,"storage_available_mb":%d,"connection":"connected"}\n' \
        "$(model_status needle3.cact)" "$(model_status whistle.cact)" "$memory" "$storage"
}

if [ "$command_text" = status ]; then
    status
    exit 0
fi

lock=.pop-manager.lock
mkdir "$lock" || fail 'Another model change is in progress'
trap 'rm -f "$lock/backup"; rmdir "$lock"' EXIT
trap 'exit 1' HUP INT TERM
next=$model.next
previous=$model.previous
for file in "$model" "$previous" "$next" "$next.sha256"; do
    [ ! -L "$file" ] && { [ ! -e "$file" ] || [ -f "$file" ]; } || fail 'Invalid model path'
done
action=${command_text%% *}
if [ "$action" = install ]; then
    [ ! -e "$model" ] || fail 'Model already installed'
else
    regular "$model" || fail 'Model is missing'
fi

if [ "$action" = rollback ]; then
    regular "$previous" || fail 'No previous model'
    mv -f "$previous" "$model"
else
    regular "$next" && regular "$next.sha256" || fail 'Staged model or checksum missing'
    limit=67108864
    if [ "$model" = whistle.cact ]; then limit=32000000; fi
    [ "$(wc -c < "$next")" -le "$limit" ] || fail 'Model too large'
    expected=$(awk 'NR == 1 {print $1}' "$next.sha256")
    actual=$(sha256sum "$next")
    [ "${actual%% *}" = "$expected" ] || fail 'Checksum mismatch'
    if [ "$action" = update ]; then
        ln "$model" "$lock/backup"
        mv -f "$lock/backup" "$previous"
    fi
    mv -f "$next" "$model"
    rm -f "$next.sha256"
fi
status
