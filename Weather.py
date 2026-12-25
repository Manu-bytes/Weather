#!/usr/bin/env python3
"""Wrapper for Weather_core.py using an isolated Python virtual environment.

This wrapper allows Waybar or other users to execute Weather.py directly.
It resolves symbolic links to locate the actual script directory and invokes
Weather_core.py through the configured virtual environment interpreter.
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

# Polling and retry configuration
POLLING_INTERVAL = 3600  # Normal polling interval: 1 hour
INITIAL_RETRY_INTERVAL = 180  # Initial connectivity retry interval: 3 minutes
RETRY_INCREMENT = 120  # Increase retry interval by 2 minutes
MAX_RETRY_INTERVAL = 900  # Maximum retry interval: 15 minutes

# Lightweight endpoint used to verify external Internet connectivity
CONNECTIVITY_URL = "https://www.google.com/generate_204"
CONNECTIVITY_TIMEOUT = 10


# Resolve symbolic links to determine the actual script location
real_path = os.path.realpath(__file__)
script_dir = os.path.dirname(real_path)

venv_python = os.path.expanduser("~/.local/share/.virtualenvs/weather/bin/python3")
core_script = os.path.join(script_dir, "Weather_core.py")


def print_error(text, tooltip):
    """Print a Waybar-compatible JSON status message."""
    print(
        json.dumps(
            {
                "text": text,
                "tooltip": tooltip,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


def has_internet_connection():
    """Check whether external Internet connectivity is currently available.

    A lightweight HTTPS request is used instead of checking only for the
    presence of a network interface, since an interface may exist without
    providing actual Internet access.
    """
    try:
        request = urllib.request.Request(
            CONNECTIVITY_URL,
            method="GET",
            headers={"User-Agent": "Weather-wrapper/1.0"},
        )

        with urllib.request.urlopen(
            request,
            timeout=CONNECTIVITY_TIMEOUT,
        ) as response:
            return 200 <= response.status < 400

    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        socket.timeout,
        TimeoutError,
        OSError,
    ):
        return False


def execute_core():
    """Execute Weather_core.py and return the completed subprocess result."""
    return subprocess.run(
        [venv_python, core_script] + sys.argv[1:],
        capture_output=True,
        text=True,
        check=False,
    )


# Validate that the configured virtual environment interpreter exists
if not os.path.exists(venv_python):
    print_error(
        "Error",
        "Python virtual environment not found",
    )
    sys.exit(1)


# Validate that the core script exists
if not os.path.isfile(core_script):
    print_error(
        "Error",
        f"Weather_core.py not found: {core_script}",
    )
    sys.exit(1)


# Initialize the connectivity retry interval
retry_interval = INITIAL_RETRY_INTERVAL


while True:
    # Check connectivity immediately before invoking the core script.
    if not has_internet_connection():
        print_error(
            "󰅛",
            (f"No Internet connection. Retrying in {retry_interval // 60} minutes."),
        )

        time.sleep(retry_interval)

        # Apply progressive backoff: 3, 5, 7, 9 minutes, etc.
        retry_interval = min(
            retry_interval + RETRY_INCREMENT,
            MAX_RETRY_INTERVAL,
        )

        # Restart the loop without invoking Weather_core.py.
        continue

    # Connectivity has been restored; reset the retry backoff.
    retry_interval = INITIAL_RETRY_INTERVAL

    try:
        result = execute_core()

        # Forward the core script's standard output to Waybar.
        if result.stdout.strip():
            print(result.stdout.strip(), flush=True)

        # Send diagnostic output to stderr instead of Waybar's normal output.
        if result.stderr.strip():
            print(
                result.stderr.strip(),
                file=sys.stderr,
                flush=True,
            )

    except (subprocess.SubprocessError, OSError) as error:
        # Report execution failures without terminating the polling loop.
        print_error(
            "",
            f"Execution failed: {error}",
        )

    # Return to the normal one-hour polling interval after execution.
    time.sleep(POLLING_INTERVAL)
