# Weather

![License](https://img.shields.io/badge/license-GPLv3-blue.svg)
![Version](https://img.shields.io/badge/version-1.0.0-green.svg)
![Python](https://img.shields.io/badge/language-Python-lima.svg)
![Bash](https://img.shields.io/badge/language-Bash-lima.svg)
![Platform](https://img.shields.io/badge/platform-linux%20%7C%20wayland-orange.svg)

A weather scraper that emits JSON compatible with the
[Waybar](https://github.com/Alexays/Waybar) module protocol. Two parallel
implementations:

| Script | Language | Source | Method |
|--------|----------|--------|--------|
| `Weather.sh` | Bash | wttr.in | `curl` with a 29 min cache |
| `Weather.py` → `Weather_core.py` | Python | weather.com | headless Playwright |

## ✨ Features

- **Waybar-ready JSON:** emits `text`, `alt`, `tooltip` (Pango markup with
  extended details) and `class`.
- **Persistent polling wrapper:** `Weather.py` re-launches `Weather_core.py`
  inside the configured virtualenv and loops once per hour, with
  connectivity-aware retries that back off up to 15 minutes while offline.
- **No hardcoded location:** the locale and city live in
  `~/.config/location_weather.conf`, loaded by both implementations.
- **Bash fallback:** `Weather.sh` queries wttr.in with `curl` and a 29 min cache
  when the Python scraper cannot run.
- **Optional cache offload:** scripts migrate Weather and Brave Browser caches
  to another disk via symlinks.

## 📦 Requirements & Dependencies

### Core

- Python 3 with `playwright` and its paired Chromium (see
  `requirements.txt`).
- `~/.local/share/.virtualenvs/weather` virtualenv (exact name required by the
  wrapper).
- `curl` for the `Weather.sh` fallback.
- `~/.config/location_weather.conf` for the locale.

### Optional

- Node.js `>=20` and pnpm for the optional `@playwright/mcp` manifest.
- Nerd Font installed and set as Waybar `font-family` for the icons.
- A mounted secondary disk for the cache-offload scripts.

## 🛠 Build and Installation

### 1. Create the virtualenv (exact name the wrapper expects)

```bash
/usr/bin/python3 -m venv ~/.local/share/.virtualenvs/weather
```

### 2. Install Python dependencies

```bash
~/.local/share/.virtualenvs/weather/bin/pip install -r requirements.txt
```

### 3. Provision the Chromium binary paired with Playwright

```bash
~/.local/share/.virtualenvs/weather/bin/playwright install chromium
```

> This downloads ~150 MB of Chromium for Testing paired with the driver.
> The binary lives in `~/.cache/ms-playwright/chromium-XXXX/`.

### 4. Test manually

```bash
~/.local/share/.virtualenvs/weather/bin/python3 /path/to/Weather.py
# → must print valid JSON with weather data
```

## ⚙️ Configuration

The locale is configured in `~/.config/location_weather.conf` (see
`examples/location_weather.conf.example`):

- `WEATHER_URL` — locale path on weather.com (after
  `https://weather.com/<lang-region>`), for example
  `/us/illinois/springfield/today`.
- `WEATHER_CITY` — used by the `wttr.in` fallback; when absent, wttr.in uses
  the location derived from the IP address.

Without a configuration file, the Python scraper aborts with an error and only
the `Weather.sh` fallback can operate.

## 🚀 Usage

In `~/.config/waybar/config.jsonc`:

```jsonc
"custom/weather": {
  "exec": "~/.local/share/.virtualenvs/weather/bin/python3 /path/to/Weather.py",
  "format": "{text}",
  "interval": 3600,
  "return-type": "json",
  "tooltip": true
}
```

`Weather.py` is a persistent process: it prints one JSON line per cycle and
sleeps 3600 s between refreshes (Waybar's `interval` would only apply if the
command exited after each run). To change the cadence, edit the `sleep` in the
loop in `Weather.py`.

## 🗄 Cache offload (Waybar)

Optionally the following caches are migrated to another disk via symlinks in
`~/.cache/`. The mount point is mandatory and is set with
`WEATHER_CACHE_MOUNT` (no default; the script aborts if missing);
`WEATHER_CACHE_ROOT` (cache root directory) is optional and defaults to
`${WEATHER_CACHE_MOUNT}/cache/weather`:

| Symlink in `~/.cache/` | Target |
|------------------------|--------|
| `rbn/` | `${WEATHER_CACHE_ROOT}/rbn/` (`Weather.sh` cache, 29 min TTL) |
| `.weather_cache` | `${WEATHER_CACHE_ROOT}/.weather_cache` (plain text, readable) |
| `ms-playwright/` | `${WEATHER_CACHE_ROOT}/ms-playwright/` (Chromium binary) |

### Cache provisioning

```bash
WEATHER_CACHE_MOUNT=/mnt/yourdisk ./bin/setup-cache.sh
```

The script is **idempotent**: it detects when the symlinks already exist and
becomes a no-op. It requires `WEATHER_CACHE_MOUNT` to be defined, checks that
it is mounted and aborts if it is missing or not mounted. If an existing
symlink points elsewhere, it refuses to touch it and reports it.

### Manual rollback

If you need to revert:

```bash
rm ~/.cache/rbn ~/.cache/.weather_cache ~/.cache/ms-playwright
mv "${WEATHER_CACHE_ROOT:-${WEATHER_CACHE_MOUNT}/cache/weather}/"* ~/.cache/
```

## 🦁 Brave Browser — Cache Split (Optional)

This repository also provisions a split-cache for **Brave Browser**, driven by
the same principle of offloading write-heavy work from the system SSD:

| Cache | Location | Rationale |
|-------|----------|-----------|
| HTTP Cache (~1.3 GB) | HDD (`${BRAVE_CACHE_ROOT:-${BRAVE_CACHE_MOUNT}/cache/brave_cache}/`) | Frequency drops after warm-up |
| Code Cache (V8 bytecode, ~300 MB) | SSD | Constant reads, critical for performance |
| GPUCache, Service Workers | SSD | Critical for rendering |

### Brave configuration

```bash
BRAVE_CACHE_MOUNT=/mnt/yourdisk ./bin/setup-brave-cache.sh
```

The script creates `~/.config/brave-flags.conf` with `--disk-cache-dir`
pointing to the HDD. `BRAVE_CACHE_MOUNT` is mandatory (no default; the script
aborts if missing) and `BRAVE_CACHE_ROOT` is optional, defaulting to
`${BRAVE_CACHE_MOUNT}/cache/brave_cache`. This file is read by the
`/usr/bin/brave` wrapper before launching the real binary.

**Action required after running:**
1. Close all Brave windows.
2. Relaunch Brave — the new cache path takes effect.
3. Verify by browsing sites:
   `ls -la "${BRAVE_CACHE_ROOT:-${BRAVE_CACHE_MOUNT}/cache/brave_cache}/Default/Cache/Cache_Data"`
   must grow; `du -sh ~/.cache/BraveSoftware/.../Default/Cache` must level off.

### Brave rollback

```bash
# 1. Remove the flag from ~/.config/brave-flags.conf
sed -i '/--disk-cache-dir=/d' ~/.config/brave-flags.conf
# 2. Restart Brave
```

## 🏗 Architecture

```
Weather/
├── Weather.sh            # Bash implementation (wttr.in)
├── Weather.py            # Wrapper that re-executes inside the venv
├── Weather_core.py       # Playwright scraping logic
├── requirements.txt      # Python dependencies
├── examples/             # location_weather.conf.example
├── bin/
│   ├── setup-cache.sh        # Weather project cache provisioning
│   └── setup-brave-cache.sh  # Brave Browser split-cache setup
├── package.json          # Optional Node manifest (Playwright MCP)
├── pnpm-lock.yaml        # Node lockfile
├── VERSION               # Project version
├── LICENSE               # GPL-3.0
└── README.md             # This file
```

Runtime data is stored outside the repository:

| Path | Purpose |
|------|---------|
| `~/.config/location_weather.conf` | Locale (`WEATHER_URL`, `WEATHER_CITY`) |
| `~/.local/share/.virtualenvs/weather` | Python virtualenv used by the wrapper |
| `~/.cache/rbn`, `~/.cache/.weather_cache`, `~/.cache/ms-playwright` | Symlinked runtime caches |

## 🧰 Troubleshooting

| Symptom | Probable cause | Fix |
|---------|----------------|-----|
| `Error fetching weather data` | No network or weather.com down | Retry; the wrapper prints an error JSON |
| `Python virtualenv not found` | venv not created | Run installation step 1 |
| `data-testid` selectors return no data | Weather.com redesigned its DOM | Inspect manually and adjust selectors |
| Broken glyphs for icons | Waybar without Nerd Font | Install a [Nerd Font](https://www.nerdfonts.com/) and set `font-family` |

## 🙏 Credits & Attribution

This project builds on the work of others; the chain of authorship is:

- **Surendrajat** — original author of the weather.com scraper: the
  [weather.py gist](https://gist.github.com/Surendrajat/ff3876fd2166dd86fb71180f4e9342d7)
  with `PyQuery`, the `data-testid` selectors, and the `weather_icons` map
  (`sunnyDay`, `clearNight`, `cloudyFoggyDay`, …, `severe`, `default`).
- **JaKooLit** — distributed an adapted copy in
  [Hyprland-Dots](https://github.com/JaKooLit/Hyprland-Dots)
  (`config/hypr/UserScripts/Weather.py`), which carried the gist URL as
  `# original code`; it also introduced the `weather.com/en-PH` base URL used
  here. JaKooLit later replaced it with an unrelated Open-Meteo rewrite.
- **Manu-bytes** — current rewrite: headless Playwright launch,
  configuration externalized to `~/.config/location_weather.conf`, Bash
  fallback, venv wrapper, cache-offload scripts, and this repository.

## 🤝 Contributing & Support

<div align="left">
  <h3>Ways to support:</h3>

<p>
    🌟 <b>Star this repository:</b> It helps more people find this module.<br>
    🐞 <b>Open an issue:</b> Report bugs or suggest new features.
  </p>

<div align="center">
    <p>If this module was useful, consider supporting its maintenance.</p>
    <table align="center" style="border: none;">
      <tr>
        <td align="center" style="border: none; padding: 20px;">
          <a href="https://tecito.app/manubytes">
            <img src=".github/assets/coffee.svg" alt="Buy Me A Tea" height="80">
            <br><i>Buy me a tea</i>
        </a>
        </td>
        <td align="center" style="border: none; padding: 20px;">
          <img src=".github/assets/EVM.svg" alt="Ethereum Virtual Machine" height="40">
          <br>
          <a href="https://optimistic.etherscan.io/address/0x5447BdD6445Ea43Fd518835cb6c1bEe0b6D8558C" target="_blank" rel="noopener noreferrer">
            <kbd>0x5447BdD6445Ea43Fd518835cb6c1bEe0b6D8558C</kbd><small>📋</small>
          </a>
          <br><small>Supports:</small>
          <br><small>ETH, BSC, Polygon, OPtimism, Arbitrum, Mantle.</small>
        </td>
      </tr>
    </table>
  </div>
</div>

______________________________________________________________________

## 📄 License

This project is licensed under the GNU GPL version 3 or later. Refer to the
[LICENSE](./LICENSE) file for details.

Copyright © 2026 **Manu-bytes**.

Original scraper code by **Surendrajat** (gist linked above), distributed in
adapted form by **JaKooLit**, modified and refactored by **Manu-bytes**.
