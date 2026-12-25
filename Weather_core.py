#!/usr/bin/env python3

# original code https://gist.github.com/Surendrajat/ff3876fd2166dd86fb71180f4e9342d7
# Distributed by JaKooLit
# Modified by Manu-bytes
# Refactored: Single headless Playwright launch (Playwright-managed Chromium).
# CDP mode and /opt/chrome fallback removed — the binary is provisioned via
# `playwright install chromium` and tracked in requirements.txt.

import json
import os
import re
import sys
from datetime import datetime

from playwright.sync_api import sync_playwright

# weather icons (Nerd Fonts)
weather_icons = {
    "sunnyDay": "󰖙",
    "clearNight": "󰖔",
    "cloudyFoggyDay": "",
    "cloudyFoggyNight": "",
    "rainyDay": "",
    "rainyNight": "",
    "snowyIcyDay": "",
    "snowyIcyNight": "",
    "severe": "",
    "default": "",
}

# Location is read from ~/.config/location_weather.conf (WEATHER_URL must hold
# the locale path after the base URL). The BASE is fixed here; the location
# is what changes between municipalities.
WEATHER_BASE = "https://weather.com/en-PH"
url = ""  # resolved at runtime via _load_weather_url() right before page.goto


def _load_weather_url():
    """Return the configured weather URL, or raise with a clear instruction."""
    cfg_path = os.path.expanduser("~/.config/location_weather.conf")
    if not os.path.isfile(cfg_path):
        raise SystemExit(
            f"weather: configuration file not found: {cfg_path}\n"
            "  Create the file with: WEATHER_URL=/your/locale/path/today\n"
            "  See Weather/examples/location_weather.conf.example for the format."
        )
    weather_url = ""
    with open(cfg_path, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("WEATHER_URL="):
                weather_url = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                break
    if not weather_url:
        raise SystemExit(
            f"weather: WEATHER_URL missing in {cfg_path}\n"
            "  Set: WEATHER_URL=/your/locale/path/today"
        )
    return WEATHER_BASE + weather_url


# F to C conversion
def f_to_c(f):
    try:
        f_val = float(f)
        return round((f_val - 32) * 5 / 9)
    except (ValueError, TypeError):
        return f


# Extract numeric value from text like "80°" or "74%"
def extract_number(text):
    if not text:
        return ""
    match = re.search(r"[\d.]+", text)
    return match.group() if match else ""


# Map weather status text to icon key
def get_status_code(status_text):
    s = status_text.lower()
    if "sunny" in s or ("clear" in s and "night" not in s):
        return "sunnyDay"
    elif "clear" in s and "night" in s:
        return "clearNight"
    elif "cloud" in s or "overcast" in s:
        return "cloudyFoggyDay" if "night" not in s else "cloudyFoggyNight"
    elif "rain" in s or "shower" in s or "drizzle" in s:
        return "rainyDay" if "night" not in s else "rainyNight"
    elif "snow" in s or "ice" in s or "sleet" in s:
        return "snowyIcyDay" if "night" not in s else "snowyIcyNight"
    elif "severe" in s or "warning" in s or "thunder" in s:
        return "severe"
    return "default"


# Moon phase icons
moon_icons = {
    "Waning Gibbous": "🌖",
    "Waning Crescent": "🌘",
    "Waxing Crescent": "🌒",
    "Waxing Gibbous": "🌔",
    "New": "🌑",
    "Full": "🌕",
    "First Quarter": "🌓",
    "Last Quarter": "🌗",
}


def get_moon_icon(phase_text):
    for key, icon in moon_icons.items():
        if key.lower() in phase_text.lower():
            return icon
    return "🌑"


try:
    with sync_playwright() as p:
        # Single headless launch using Playwright-managed Chromium.
        # Binary is provisioned by `playwright install chromium` (see requirements.txt).
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        page.goto(
            url := _load_weather_url(), wait_until="domcontentloaded", timeout=30000
        )

        # Wait for temperature to render; retry briefly if weather.com
        # initially serves placeholder "--" values.
        max_retries = 2
        for attempt in range(max_retries):
            page.wait_for_selector('[data-testid="TemperatureValue"]', timeout=10000)
            temps_check = page.evaluate("""() => {
                const els = document.querySelectorAll('[data-testid="TemperatureValue"]');
                return Array.from(els).map(el => el.textContent.trim());
            }""")
            has_real_data = any(t != "--" and t for t in temps_check)
            if has_real_data:
                break
            if attempt < max_retries - 1:
                page.wait_for_timeout(3000)

        # Extract all data via evaluate (more reliable than locators)
        data = page.evaluate("""() => {
            const result = {};

            // All temperature values
            const allTemps = Array.from(document.querySelectorAll('[data-testid="TemperatureValue"]'));
            result.allTemps = allTemps.map(el => el.textContent.trim());

            // Weather status - find paragraph with weather condition text
            const weatherWords = ['cloudy', 'sunny', 'clear', 'rain', 'storm', 'fair', 'partly',
                'showers', 'thunder', 'drizzle', 'snow', 'fog', 'mist', 'overcast', 'mostly'];
            const allP = Array.from(document.querySelectorAll('p'));
            for (const el of allP) {
                const t = el.textContent.trim();
                if (t && t.length > 2 && t.length < 30 && !t.includes('°') && !t.includes('%')) {
                    const lower = t.toLowerCase();
                    if (weatherWords.some(w => lower.includes(w))) {
                        result.status = t;
                        break;
                    }
                }
            }
            if (!result.status) result.status = 'N/A';

            // Wind - get text without SVG content
            const windEl = document.querySelector('[data-testid="Wind"]');
            if (windEl) {
                // Remove SVG text content
                const clone = windEl.cloneNode(true);
                const svgs = clone.querySelectorAll('svg');
                svgs.forEach(s => s.remove());
                result.wind = clone.textContent.trim();
            } else {
                result.wind = 'N/A';
            }

            // Humidity
            const humEl = document.querySelector('[data-testid="PercentageValue"]');
            result.humidity = humEl ? humEl.textContent.trim() : 'N/A';

            // Visibility
            const visEl = document.querySelector('[data-testid="VisibilityValue"]');
            result.visibility = visEl ? visEl.textContent.trim() : 'N/A';

            // UV Index
            const uvEl = document.querySelector('[data-testid="UVIndexValue"]');
            result.uv = uvEl ? uvEl.textContent.trim() : 'N/A';

            // Air Quality
            const aqiEl = document.querySelector('[data-testid="AirQualityValue"]');
            result.aqi = aqiEl ? aqiEl.textContent.trim() : 'N/A';

            // Moon Phase - find the value next to "Moon Phase" label
            const allPMoon2 = Array.from(document.querySelectorAll('p'));
            for (let i = 0; i < allPMoon2.length; i++) {
                if (allPMoon2[i].textContent.trim() === 'Moon Phase') {
                    // The next sibling element or the value in the same container
                    const container = allPMoon2[i].closest('[class*="flex-row"]') || allPMoon2[i].parentElement;
                    if (container) {
                        // Get all p elements in the container, find the one that's not "Moon Phase"
                        const containerPs = Array.from(container.querySelectorAll('p'));
                        for (const p of containerPs) {
                            const t = p.textContent.trim();
                            if (t && t !== 'Moon Phase' && t.length > 2) {
                                result.moon = t;
                                break;
                            }
                        }
                    }
                    break;
                }
            }
            if (!result.moon) result.moon = '';

            // Chance of Rain
            const corP = Array.from(document.querySelectorAll('p')).find(el =>
                el.textContent.trim() === 'Chance of Rain'
            );
            if (corP) {
                const parent = corP.parentElement;
                result.chanceOfRain = parent ? parent.textContent.replace('Chance of Rain', '').trim() : '';
            } else {
                result.chanceOfRain = '';
            }

            return result;
        }""")

        context.close()
        browser.close()

except Exception as e:
    print(f"Error fetching weather data: {e}", file=sys.stderr)
    out_data = {
        "text": "Error",
        "alt": "Fetch Error",
        "tooltip": "Could not fetch weather data",
        "class": "default",
    }
    print(json.dumps(out_data))
    sys.exit(1)

# Process temperatures
all_temps = data.get("allTemps", [])
# Filter out "--" values and extract numbers
real_temps = [extract_number(t) for t in all_temps if t != "--" and t]
real_temps = [t for t in real_temps if t]  # Remove empty strings

if real_temps:
    # Main display temps come first, then current-conditions (feels, high, low)
    temp_f = real_temps[0]
    temp_feel_f = real_temps[1] if len(real_temps) > 1 else "--"
    temp_max_f = real_temps[2] if len(real_temps) > 2 else "--"
    temp_min_f = real_temps[3] if len(real_temps) > 3 else "--"
else:
    temp_f = "--"
    temp_feel_f = "--"
    temp_max_f = "--"
    temp_min_f = "--"

temp = f_to_c(temp_f)
temp_feel = f_to_c(temp_feel_f)
temp_max = f_to_c(temp_max_f)
temp_min = f_to_c(temp_min_f)

temp_feel_text = f"Feels like {temp_feel}°C"
temp_min_max = f"  {temp_min}°C\t\t  {temp_max}°C"

# Status
status_raw = data.get("status", "N/A")
status = status_raw[:16] + ".." if len(status_raw) > 17 else status_raw
status_code = get_status_code(status_raw)
icon = weather_icons.get(status_code, weather_icons["default"])

# Wind
wind_text = f"  {data.get('wind', 'N/A')}"

# Humidity
humidity_text = f"  {data.get('humidity', 'N/A')}"

# Visibility
vis_text = f"  {data.get('visibility', 'N/A')}"

# UV Index
uv_raw = data.get("uv", "N/A")
uv_num = (
    extract_number(uv_raw.split("of")[0].strip())
    if "of" in uv_raw
    else extract_number(uv_raw)
)
if not uv_num:
    uv_index_case = "Unknown"
else:
    uv_val = int(float(uv_num))
    if uv_val <= 2:
        uv_index_case = "Low"
    elif uv_val <= 5:
        uv_index_case = "Moderate"
    elif uv_val <= 7:
        uv_index_case = "High"
    elif uv_val <= 10:
        uv_index_case = "Very High"
    else:
        uv_index_case = "Extreme"
uv_text = f"󱟾  {uv_index_case}"

# Air Quality
aqi_value = data.get("aqi", "N/A")

# Moon Phase
moon_raw = data.get("moon", "")
moon_icon = get_moon_icon(moon_raw) if moon_raw else "🌑"
moon_phase = f"{moon_icon} {moon_raw}" if moon_raw else "🌑 Moon"

# Chance of Rain
cor = data.get("chanceOfRain", "")
prediction = f"\n\n (hourly) {cor}" if cor else ""

# tooltip text
tooltip_text = (
    f"<span size='x-large'>{icon} {temp}°C</span>\n"
    f"<b>{status}</b>\n"
    f"<small>{temp_feel_text}</small>\n\n"
    f"<b>{temp_min_max}</b>\n"
    f"{wind_text}\t{humidity_text}\n"
    f"{vis_text}\t{uv_text}\n"
    f"AQI {aqi_value}\n"
    f"{moon_phase}\n"
    f"<i>{prediction}</i>"
)

# print waybar module data
out_data = {
    "text": f"{icon}  {temp}°C",
    "alt": status,
    "tooltip": tooltip_text,
    "class": status_code,
}

print(json.dumps(out_data))

simple_weather = (
    f"{icon}  {status}\n"
    + f"  {temp}°C ({temp_feel_text})\n"
    + f"{wind_text} \n"
    + f"{humidity_text} \n"
    + f"{vis_text} \n"
    + f"AQI {aqi_value}\n"
    + f"{uv_text}\n"
    + f"{moon_phase}\n"
)
try:
    with open(os.path.expanduser("~/.cache/.weather_cache"), "w") as file:
        file.write(simple_weather)
except OSError as e:
    print(f"Warning: Could not write weather cache: {e}", file=sys.stderr)
