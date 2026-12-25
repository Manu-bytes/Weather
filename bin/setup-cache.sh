#!/usr/bin/env bash
# bin/setup-cache.sh — Provision cache directories on another disk with symlinks.
#
# Redirects Weather project's runtime caches from the local SSD
# (~/.cache/) to a magnetic disk. WEATHER_CACHE_MOUNT is required (no default);
# WEATHER_CACHE_ROOT overrides the root default ${WEATHER_CACHE_MOUNT}/cache/weather.
#
# Assumes the mount point is mounted (fail-fast by design).
# Idempotent: re-running on an already-migrated state is a no-op.
#
# Migration map:
#   ~/.cache/rbn/                   → $CACHE_ROOT/rbn/
#   ~/.cache/.weather_cache         → $CACHE_ROOT/.weather_cache
#   ~/.cache/ms-playwright/         → $CACHE_ROOT/ms-playwright/

set -euo pipefail

# Configuration
LABEL="\033[1;36m[setup-cache]\033[0m"
WARN="\033[1;33m[WARN]\033[0m"
ERR="\033[1;31m[ERROR]\033[0m"

# Pre-flight: the mount point must be configured explicitly (no default)
if [ -z "${WEATHER_CACHE_MOUNT:-}" ]; then
    echo -e "${ERR} WEATHER_CACHE_MOUNT is not set. Export it to the mount point that hosts the cache. Aborting." >&2
    exit 1
fi

CACHE_MOUNT="${WEATHER_CACHE_MOUNT}"
CACHE_ROOT="${WEATHER_CACHE_ROOT:-${CACHE_MOUNT}/cache/weather}"
LOCAL_CACHE="${HOME}/.cache"

# Pre-flight: validate the configured mount point is mounted
if ! mountpoint -q "${CACHE_MOUNT}" 2>/dev/null; then
    echo -e "${ERR} ${CACHE_MOUNT} is not mounted. Aborting." >&2
    exit 1
fi

# Ensure cache root exists and is owned by current user
if [ ! -d "${CACHE_ROOT}" ]; then
    echo -e "${LABEL} Creating ${CACHE_ROOT}"
    mkdir -p "${CACHE_ROOT}"
fi

# Helper: migrate a path to a symlink at the same location pointing to CACHE_ROOT/<sub>
migrate_cache() {
    local name="$1"
    local source="${LOCAL_CACHE}/${name}"
    local target="${CACHE_ROOT}/${name}"

    # 1. If symlink already correct, no-op
    if [ -L "${source}" ] && [ "$(readlink "${source}")" = "${target}" ]; then
        echo -e "${LABEL} ${name}: already migrated → ${target}"
        return 0
    fi

    # 2. If source is a real dir/file and target does not exist → move contents
    if [ ! -L "${source}" ] && [ -e "${source}" ]; then
        if [ ! -e "${target}" ]; then
            echo -e "${LABEL} ${name}: moving from SSD → HDD"
            mkdir -p "$(dirname "${target}")"
            mv "${source}" "${target}"
        else
            # Both exist and source is not a symlink → refuse to clobber
            echo -e "${ERR} ${name}: both SSD source and HDD target exist." >&2
            echo -e "${ERR}   source: ${source}" >&2
            echo -e "${ERR}   target: ${target}" >&2
            echo -e "${ERR}   Please inspect manually before re-running." >&2
            exit 1
        fi
    elif [ ! -L "${source}" ] && [ ! -e "${source}" ]; then
        # Source does not exist → ensure parent dir + create target if needed
        echo -e "${LABEL} ${name}: source absent, preparing empty target"
        mkdir -p "$(dirname "${target}")"
        if [ ! -e "${target}" ]; then
            # For files, touch; for dirs in name list below, mkdir
            case "${name}" in
                .weather_cache) touch "${target}" ;;
                *) mkdir -p "${target}" ;;
            esac
        fi
    fi

    # 2b. A symlink that points somewhere else is never clobbered
    if [ -L "${source}" ] && [ "$(readlink "${source}")" != "${target}" ]; then
        echo -e "${ERR} ${name}: ${source} is a symlink to $(readlink "${source}"), expected ${target}." >&2
        echo -e "${ERR}   Please inspect manually before re-running." >&2
        exit 1
    fi

    # 3. Create the symlink
    ln -s "${target}" "${source}"
    echo -e "${LABEL} ${name}: symlinked ${source} → ${target}"
}

# Ensure ~/.cache exists
mkdir -p "${LOCAL_CACHE}"

# Migrate each cache
migrate_cache "rbn"
migrate_cache ".weather_cache"
migrate_cache "ms-playwright"

# Post-flight verification
echo ""
echo -e "${LABEL} Post-migration state:"
for name in rbn .weather_cache ms-playwright; do
    if [ -L "${LOCAL_CACHE}/${name}" ]; then
        link_target=$(readlink "${LOCAL_CACHE}/${name}")
        echo "  ${LOCAL_CACHE}/${name} → ${link_target}"
    else
        echo -e "  ${WARN} ${LOCAL_CACHE}/${name} is NOT a symlink"
    fi
done

echo ""
echo -e "${LABEL} Done. Re-run safely to verify idempotency."