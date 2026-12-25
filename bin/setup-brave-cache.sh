#!/usr/bin/env bash
# bin/setup-brave-cache.sh — Configure Brave Browser HTTP cache on HDD.
#
# Strategy: route HTTP cache (1+ GB, low-frequency after warm-up) to the
# magnetic disk while keeping hot caches
# (Code Cache, GPUCache, Service Workers) on the SSD for low-latency
# access. Implemented via Brave's official ~/.config/brave-flags.conf
# mechanism (read by /usr/bin/brave wrapper script).
#
# Assumes the mount point is mounted (fail-fast by design).
# BRAVE_CACHE_MOUNT is required (no default); BRAVE_CACHE_ROOT overrides
# the root default ${BRAVE_CACHE_MOUNT}/cache/brave_cache.
# Idempotent: re-running on an already-configured state is a no-op.

set -euo pipefail

# Configuration
LABEL="\033[1;36m[setup-brave]\033[0m"
WARN="\033[1;33m[WARN]\033[0m"
ERR="\033[1;31m[ERROR]\033[0m"

# Pre-flight: the mount point must be configured explicitly (no default)
if [ -z "${BRAVE_CACHE_MOUNT:-}" ]; then
    echo -e "${ERR} BRAVE_CACHE_MOUNT is not set. Export it to the mount point that hosts the cache. Aborting." >&2
    exit 1
fi

HDD_MOUNT="${BRAVE_CACHE_MOUNT}"
HDD_CACHE_ROOT="${BRAVE_CACHE_ROOT:-${HDD_MOUNT}/cache/brave_cache}"
DEFAULT_PROFILE_DIR="${HDD_CACHE_ROOT}/Default/Cache"
FLAGS_CONF="${HOME}/.config/brave-flags.conf"

# Pre-flight: validate the configured mount point is mounted
if ! mountpoint -q "${HDD_MOUNT}" 2>/dev/null; then
    echo -e "${ERR} ${HDD_MOUNT} is not mounted. Aborting." >&2
    exit 1
fi

# Pre-flight: validate /usr/bin/brave wrapper exists
if [ ! -x /usr/bin/brave ]; then
    echo -e "${ERR} /usr/bin/brave not found. Is Brave installed?" >&2
    exit 1
fi

# Step 1: Ensure HDD target directory exists
if [ ! -d "${DEFAULT_PROFILE_DIR}" ]; then
    echo -e "${LABEL} Creating ${DEFAULT_PROFILE_DIR}"
    mkdir -p "${DEFAULT_PROFILE_DIR}"
else
    echo -e "${LABEL} HDD target already exists: ${DEFAULT_PROFILE_DIR}"
fi

# Step 2: Compose the flags configuration
EXPECTED_FLAG="--disk-cache-dir=${DEFAULT_PROFILE_DIR}"

# Ensure ~/.config exists
mkdir -p "$(dirname "${FLAGS_CONF}")"

# If flags file exists, check for the flag; otherwise create it
if [ -f "${FLAGS_CONF}" ]; then
    if grep -qF -- "${EXPECTED_FLAG}" "${FLAGS_CONF}"; then
        echo -e "${LABEL} Flag already present in ${FLAGS_CONF}"
    else
        echo -e "${LABEL} Appending flag to existing ${FLAGS_CONF}"
        echo "" >> "${FLAGS_CONF}"
        echo "# Added by bin/setup-brave-cache.sh" >> "${FLAGS_CONF}"
        echo "${EXPECTED_FLAG}" >> "${FLAGS_CONF}"
    fi
else
    echo -e "${LABEL} Creating ${FLAGS_CONF} with split-cache strategy"
    cat > "${FLAGS_CONF}" <<EOF
# Brave Browser command-line flags
# Read by /usr/bin/brave wrapper script before exec'ing /opt/brave-bin/brave
#
# Strategy: route HTTP cache (large, low-frequency after warm-up) to HDD
# while keeping hot caches (Code Cache, GPUCache, Service Workers) on SSD
# for low-latency access. The HDD target mirrors the SSD profile layout
# so Brave treats it as the canonical cache location.

# Move HTTP cache to the magnetic disk (${HDD_CACHE_ROOT})
${EXPECTED_FLAG}

# Optional: cap cache size to prevent unbounded growth on the HDD
# Currently commented out — adjust if HDD space becomes constrained.
# --disk-cache-size=1073741824
EOF
fi

# Step 3: Verify the wrapper will read the flag correctly
echo ""
echo -e "${LABEL} Verification: flags Brave will receive on next launch"
CONF_LIST=()
FLAG_LIST=()
mapfile -t CONF_LIST < "${FLAGS_CONF}"
for CONF_LINE in "${CONF_LIST[@]}"; do
    if ! [[ "${CONF_LINE}" =~ ^[[:space:]]*(#|$) ]]; then
        FLAG_LIST+=("${CONF_LINE}")
    fi
done
printf '  - %s\n' "${FLAG_LIST[@]}"

# Step 4: Post-flight summary
echo ""
echo -e "${LABEL} Setup complete. Action required:"
echo "  1. Close all Brave windows."
echo "  2. Relaunch Brave — the new cache path takes effect on next start."
echo "  3. Verify: navigate to a few sites, then check:"
echo "     ls -la ${DEFAULT_PROFILE_DIR}/Cache_Data  (should grow)"
echo "     du -sh ~/.cache/BraveSoftware/.../Default/Cache  (should plateau/shrink)"
echo ""
echo -e "${WARN} Note: Brave must be fully closed before relaunching for the"
echo "  new --disk-cache-dir to take effect."

# Rollback instruction
cat <<ROLLBACK

To rollback (revert HTTP cache to SSD):
  1. Remove the --disk-cache-dir line from ~/.config/brave-flags.conf
  2. Restart Brave
  3. (Optional) Delete ${HDD_CACHE_ROOT}/Default/Cache contents
ROLLBACK