# SPDX-FileCopyrightText: 2026 Doist Ltd. and contributors
# SPDX-License-Identifier: BSD-3-Clause

"""Run the cohort UI locally against synthetic data.

    uv run python examples/cohort_demo.py

Starts a throwaway `redis-server` on a free port (data lives in a temp dir and
is gone when the demo exits), seeds ~200 days of made-up product analytics,
and serves the cohort form + results at http://127.0.0.1:8099/.

Pass `--redis-port` to seed an already-running Redis instead. Don't point it
at the port the test suite uses (6399): the tests refuse to run when they find
more than a handful of existing bitmapist keys.

The data is generated with whole-population bitmaps (Python ints, one bit per
user) instead of one `mark_event` call per user and day, so seeding takes
seconds rather than minutes. Key names come from bitmapist's own
Day/Week/MonthEvents classes, so the cohort code reads them exactly as it
reads real data.
"""

from __future__ import annotations

import argparse
import atexit
import bisect
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlparse

from bitmapist import (
    DayEvents,
    MonthEvents,
    WeekEvents,
    get_event_names,
    get_redis,
    setup_redis,
)
from bitmapist.cohort import (
    get_dates_data,
    get_funnel_data,
    render_csv_data,
    render_html_data,
    render_html_form,
    render_html_funnel,
)

SYSTEM = "default"

# --- Event catalog
#
# A generic productivity app. Groups mirror how real cohort pages organize
# hundreds of events; every event listed here gets seeded.

LANGUAGES = [
    ("English", "en", 0.45),
    ("German", "de", 0.08),
    ("Spanish", "es", 0.08),
    ("French", "fr", 0.06),
    ("Japanese", "ja", 0.06),
    ("Portuguese", "pt", 0.05),
    ("Italian", "it", 0.04),
    ("Dutch", "nl", 0.03),
    ("Korean", "ko", 0.03),
    ("Chinese", "zh", 0.03),
    ("Russian", "ru", 0.03),
    ("Polish", "pl", 0.02),
    ("Swedish", "sv", 0.02),
    ("Turkish", "tr", 0.02),
]

# (label, event, share of users who ever use it, chance they use it on an active day)
FEATURES = [
    ("Filters used", "feature:filters", 0.30, 0.25),
    ("Labels used", "feature:labels", 0.40, 0.30),
    ("Priorities set", "feature:priorities", 0.55, 0.35),
    ("Search used", "feature:search", 0.60, 0.20),
    ("Quick add used", "feature:quick_add", 0.70, 0.50),
    ("Natural language dates", "feature:natural_dates", 0.65, 0.45),
    ("Template imported", "feature:templates", 0.20, 0.02),
    ("Dark theme enabled", "feature:dark_theme", 0.35, 0.05),
    ("Keyboard shortcuts", "feature:keyboard_shortcuts", 0.25, 0.40),
    ("Activity log viewed", "feature:activity_log", 0.15, 0.08),
    ("Widget added", "feature:widgets", 0.18, 0.03),
    ("Location reminder", "feature:location_reminders", 0.05, 0.05),
    ("Calendar layout", "feature:calendar_layout", 0.22, 0.30),
    ("Upcoming view", "feature:upcoming_view", 0.50, 0.35),
    ("Today view", "feature:today_view", 0.85, 0.70),
    ("Reached inbox zero", "feature:inbox_zero", 0.25, 0.10),
    ("CSV import", "feature:import_csv", 0.04, 0.01),
    ("Backup exported", "feature:export_backup", 0.03, 0.01),
    ("Printed a list", "feature:print", 0.02, 0.01),
    ("Offline edits synced", "feature:offline_mode", 0.30, 0.10),
    ("Share extension", "feature:share_extension", 0.20, 0.08),
    ("Voice input", "feature:voice_input", 0.06, 0.10),
    ("Watch app", "feature:watch_app", 0.04, 0.30),
    ("Email forwarding", "feature:email_forwarding", 0.08, 0.06),
]

GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Sign up",
        [
            ("Signed up (All)", "user:signup"),
            ("Signed up (Web)", "user:signup:web"),
            ("Signed up (iOS)", "user:signup:ios"),
            ("Signed up (Android)", "user:signup:android"),
            ("Signed up via invite", "user:signup:invite"),
        ],
    ),
    (
        "Account",
        [
            ("Verified email", "user:verified"),
            ("Deleted account", "user:deleted"),
        ],
    ),
    (
        "Active",
        [
            ("Active (All)", "active"),
            ("Active (Free)", "active:free"),
            ("Active (Pro)", "active:pro"),
            ("Active (Business)", "active:business"),
            ("Active (Web)", "active:web"),
            ("Active (iOS)", "active:ios"),
            ("Active (Android)", "active:android"),
            ("Active (macOS)", "active:macos"),
            ("Active (Windows)", "active:windows"),
        ],
    ),
    (
        "Billing",
        [
            ("Trial started", "billing:trial_started"),
            ("Upgraded to Pro", "billing:upgraded:pro"),
            ("Upgraded to Business", "billing:upgraded:business"),
            ("Downgraded to Free", "billing:downgraded"),
        ],
    ),
    (
        "Tasks",
        [
            ("Task added", "task:added"),
            ("Task completed", "task:completed"),
            ("Recurring task added", "task:recurring_added"),
            ("Due date set", "task:due_date_set"),
            ("Task assigned", "task:assigned"),
            ("Task commented", "task:commented"),
            ("Reminder added", "task:reminder_added"),
        ],
    ),
    (
        "Projects",
        [
            ("Project created", "project:created"),
            ("Project shared", "project:shared"),
            ("Project archived", "project:archived"),
            ("Section created", "section:created"),
            ("Board view used", "project:board_view"),
        ],
    ),
    (
        "Collaboration",
        [
            ("Invite sent", "invite:sent"),
            ("Invite accepted", "invite:accepted"),
            ("Team created", "team:created"),
            ("Team member joined", "team:member_joined"),
        ],
    ),
    (
        "AI assistant",
        [
            ("Assistant connected", "assistant:connected"),
            ("Assistant active", "assistant:active"),
            ("Assistant tool call", "assistant:tool_call"),
        ],
    ),
    (
        "Integrations & add-ons",
        [
            ("Calendar sync <beta>", "integration:calendar"),
            ("Email add-on installed", "integration:email"),
            ("Chat integration installed", "integration:chat"),
        ],
    ),
    (
        "Milestones",
        [
            ("Completed 10 tasks", "milestone:10_tasks"),
            ("7-day streak", "milestone:7_day_streak"),
        ],
    ),
    ("Features", [(label, event) for label, event, _, _ in FEATURES]),
    (
        "Language",
        [(f"Language: {name}", f"user:lang:{code}") for name, code, _ in LANGUAGES],
    ),
]

ALL_EVENTS = {event for _, options in GROUPS for _, event in options}


def selections() -> list:
    """The catalog in the shape `render_html_form` takes."""
    out: list = []
    for title, options in GROUPS:
        out.append(f"--- {title}")
        out.extend(options)
    return out


SHORTCUTS: list[tuple[str, dict[str, Any]]] = [
    (
        "Funnel: sign up → Pro, by week",
        {
            "mode": "funnel",
            "funnel": [
                "user:signup",
                "user:verified",
                "task:added",
                "task:completed",
                "billing:trial_started",
                "billing:upgraded:pro",
            ],
            "time_group": "weeks",
            "num_results": "12",
            "funnel_window": "3",
        },
    ),
    (
        "Signups → Active, by day",
        {"select1": "user:signup", "select2": "active", "time_group": "days"},
    ),
    (
        "Signups → Active, by week",
        {
            "select1": "user:signup",
            "select2": "active",
            "time_group": "weeks",
            "num_results": "24",
        },
    ),
    (
        "Web signups → Active",
        {
            "select1": "user:signup:web",
            "select2": "active",
            "time_group": "weeks",
            "num_results": "24",
        },
    ),
    (
        "Assistant connected → Assistant active",
        {
            "select1": "assistant:connected",
            "select2": "assistant:active",
            "time_group": "days",
        },
    ),
    (
        "Upgraded to Pro → Active (Pro)",
        {
            "select1": "billing:upgraded:pro",
            "select2": "active:pro",
            "time_group": "weeks",
            "num_results": "24",
        },
    ),
    (
        "Web signups AND Verified AND Invited → Task completed",
        {
            "select1": ["user:signup:web", "user:verified", "user:signup:invite"],
            "select2": "task:completed",
            "time_group": "weeks",
            "num_results": "24",
        },
    ),
    (
        "Signups AND Verified → Task completed (counts)",
        {
            "select1": "user:signup",
            "select1b": "user:verified",
            "select2": "task:completed",
            "time_group": "days",
            "as_percent": "0",
        },
    ),
]


# --- Synthetic data


class Masks:
    """Random bitmasks over user ids, as Python ints (bit i = user i)."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)

    def density(self, n: int, p: float, precision: int = 12) -> int:
        """A mask over ids [0, n) where each bit is set with probability ~p.

        Built from fair coin flips: walking p's binary expansion from the least
        significant bit, OR in a random mask for a 1 and AND one in for a 0.
        """
        q = round(p * (1 << precision))
        if q <= 0 or n <= 0:
            return 0
        if q >= 1 << precision:
            return (1 << n) - 1
        while not q & 1:
            q >>= 1
            precision -= 1
        m = 0
        for k in range(precision):
            r = self.rng.getrandbits(n)
            m = (m | r) if (q >> k) & 1 else (m & r)
        return m

    def partition(self, n: int, shares: list[float]) -> list[int]:
        """Split ids [0, n) into disjoint masks with roughly the given shares."""
        remaining = (1 << n) - 1
        left = 1.0
        out = []
        for share in shares:
            take = (
                remaining & self.density(n, min(1.0, share / left)) if left > 0 else 0
            )
            remaining &= ~take
            left -= share
            out.append(take)
        return out


def survival(t: int, floor: float) -> float:
    """Share of a cohort still around t days after signing up."""
    return floor + (1 - floor) * (1 + t) ** -0.55


HORIZONS = [1, 2, 3, 4, 5, 6, 7, 10, 14, 21, 30, 45, 60, 90, 120, 180, 270, 365]


@dataclass
class Cohort:
    start: int
    size: int
    tiers: list[int]  # tiers[k]: users still around after HORIZONS[k-1] days


def generate(days: int, signups: int, seed: int) -> dict[str, dict[date, int]]:
    """Return {event: {day: user bitmap}} for `days` days ending today."""
    masks = Masks(seed)
    rng = masks.rng
    today = datetime.now(tz=UTC).date()
    first = today - timedelta(days=days - 1)
    # Retention improves for cohorts after this day, so the charts have a story.
    launch = today - timedelta(days=min(75, days // 3))

    sizes = []
    for d in range(days):
        day = first + timedelta(days=d)
        growth = 0.7 + 0.6 * d / max(days - 1, 1)
        weekend = 0.65 if day.weekday() >= 5 else 1.0
        sizes.append(
            max(1, round(signups * growth * weekend * rng.uniform(0.85, 1.15)))
        )
    total = sum(sizes)

    # Stable user traits.
    power = masks.density(total, 0.25)
    web, ios, android, macos, windows = masks.partition(
        total, [0.45, 0.25, 0.20, 0.06, 0.04]
    )
    platform = {
        "web": web | masks.density(total, 0.30),
        "ios": ios | (macos & masks.density(total, 0.5)),
        "android": android,
        "macos": macos | (web & masks.density(total, 0.05)),
        "windows": windows | (web & masks.density(total, 0.08)),
    }
    langs = dict(
        zip(
            [c for _, c, _ in LANGUAGES],
            masks.partition(total, [s for _, _, s in LANGUAGES]),
            strict=False,
        )
    )
    invited = masks.density(total, 0.12)
    verifies = masks.density(total, 0.78)
    pro_buyers = masks.density(total, 0.10)
    business_buyers = masks.density(total, 0.04) & ~pro_buyers
    assistant_users = masks.density(total, 0.18)
    sharers = masks.density(total, 0.20)
    team_admins = sharers & masks.density(total, 0.15)
    adopters = {event: masks.density(total, share) for _, event, share, _ in FEATURES}
    integrations = {
        "integration:calendar": masks.density(total, 0.10),
        "integration:email": masks.density(total, 0.05),
        "integration:chat": masks.density(total, 0.04),
    }

    cohorts: list[Cohort] = []
    start = 0
    for d, size in enumerate(sizes):
        floor = 0.10 if first + timedelta(days=d) < launch else 0.15
        floor *= rng.uniform(0.85, 1.15)
        tiers = [((1 << size) - 1) << start]
        prev = 1.0
        for h in HORIZONS:
            s = survival(h, floor)
            tiers.append(tiers[-1] & (masks.density(size, s / prev) << start))
            prev = s
        cohorts.append(Cohort(start, size, tiers))
        start += size

    events: dict[str, dict[date, int]] = defaultdict(dict)
    pro = business = connected = reached10 = streak = deleted = teams = 0

    def put(event: str, day: date, bits: int) -> None:
        if bits:
            events[event][day] = bits

    for d in range(days):
        day = first + timedelta(days=d)
        n = cohorts[d].start + cohorts[d].size
        new = cohorts[d].tiers[0]
        weekend = day.weekday() >= 5

        around = 0
        for c in range(d):
            age = d - c
            k = bisect.bisect_right(HORIZONS, age)
            around |= cohorts[c].tiers[k]
        around &= ~deleted
        engaged = (around & power & masks.density(n, 0.85 if not weekend else 0.7)) | (
            around & ~power & masks.density(n, 0.45 if not weekend else 0.3)
        )
        active = engaged | new

        put("user:signup", day, new)
        put("user:signup:web", day, new & platform["web"] & ~(ios | android))
        put("user:signup:ios", day, new & ios)
        put("user:signup:android", day, new & android)
        put("user:signup:invite", day, new & invited)
        put("invite:accepted", day, new & invited)
        put("user:verified", day, new & verifies)

        gone = around & ~active & masks.density(n, 0.0008)
        deleted |= gone
        put("user:deleted", day, gone)

        new_pro = active & pro_buyers & ~pro & masks.density(n, 0.012)
        new_business = active & business_buyers & ~business & masks.density(n, 0.008)
        downgraded = pro & ~active & masks.density(n, 0.003)
        pro = (pro | new_pro) & ~downgraded
        business |= new_business
        put(
            "billing:trial_started",
            day,
            active
            & (pro_buyers | business_buyers)
            & ~pro
            & ~business
            & masks.density(n, 0.01),
        )
        put("billing:upgraded:pro", day, new_pro)
        put("billing:upgraded:business", day, new_business)
        put("billing:downgraded", day, downgraded)

        put("active", day, active)
        put("active:pro", day, active & pro)
        put("active:business", day, active & business)
        put("active:free", day, active & ~pro & ~business)
        for name, users in platform.items():
            put(f"active:{name}", day, active & users)

        added = active & masks.density(n, 0.8)
        put("task:added", day, added)
        put("task:completed", day, active & masks.density(n, 0.65))
        put("task:recurring_added", day, added & masks.density(n, 0.12))
        put("task:due_date_set", day, added & masks.density(n, 0.55))
        put("task:assigned", day, added & sharers & masks.density(n, 0.3))
        put("task:commented", day, active & sharers & masks.density(n, 0.2))
        put(
            "task:reminder_added", day, added & (pro | business) & masks.density(n, 0.3)
        )

        put(
            "project:created",
            day,
            active & masks.density(n, 0.06) | new & masks.density(n, 0.6),
        )
        put("project:shared", day, active & sharers & masks.density(n, 0.03))
        put("project:archived", day, active & masks.density(n, 0.02))
        put("section:created", day, active & masks.density(n, 0.05))
        put("project:board_view", day, active & masks.density(n, 0.12))

        put("invite:sent", day, active & sharers & masks.density(n, 0.04))
        new_teams = active & team_admins & ~teams & masks.density(n, 0.01)
        teams |= new_teams
        put("team:created", day, new_teams)
        put("team:member_joined", day, new & invited & masks.density(n, 0.4))

        if day >= launch:
            new_connected = (
                active & assistant_users & ~connected & masks.density(n, 0.03)
            )
            connected |= new_connected
            assistant_active = active & connected & masks.density(n, 0.55)
            put("assistant:connected", day, new_connected)
            put("assistant:active", day, assistant_active)
            put("assistant:tool_call", day, assistant_active & masks.density(n, 0.85))

        for event, users in integrations.items():
            put(event, day, active & users & masks.density(n, 0.02))

        new10 = (
            active
            & ~reached10
            & masks.density(n, 0.05)
            & (power | masks.density(n, 0.4))
        )
        reached10 |= new10
        put("milestone:10_tasks", day, new10)
        new_streak = active & power & ~streak & masks.density(n, 0.03)
        streak |= new_streak
        put("milestone:7_day_streak", day, new_streak)

        for _, event, _, daily in FEATURES:
            put(event, day, active & adopters[event] & masks.density(n, daily))
        for code, users in langs.items():
            put(f"user:lang:{code}", day, active & users)

    assert set(events) <= ALL_EVENTS, set(events) - ALL_EVENTS
    return events


# Redis bitmaps are MSB-first within each byte; Python ints are LSB-first.
_REVERSE_BITS = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


def to_redis_bitmap(bits: int) -> bytes:
    return bits.to_bytes((bits.bit_length() + 7) // 8, "little").translate(
        _REVERSE_BITS
    )


def seed(days: int, signups: int, seed_value: int) -> None:
    started = time.monotonic()
    events = generate(days, signups, seed_value)

    weeks: dict[str, int] = defaultdict(int)
    months: dict[str, int] = defaultdict(int)
    pipe = get_redis(SYSTEM).pipeline(transaction=False)
    keys = size = 0

    def write(key: str, bits: int) -> None:
        nonlocal keys, size
        payload = to_redis_bitmap(bits)
        pipe.set(key, payload)
        keys += 1
        size += len(payload)
        if keys % 2000 == 0:
            pipe.execute()

    for event, per_day in events.items():
        for day, bits in per_day.items():
            write(DayEvents(event, day.year, day.month, day.day).redis_key, bits)
            iso_year, iso_week, _ = day.isocalendar()
            weeks[WeekEvents(event, iso_year, iso_week).redis_key] |= bits
            months[MonthEvents(event, day.year, day.month).redis_key] |= bits
    for key, bits in (*weeks.items(), *months.items()):
        write(key, bits)
    pipe.execute()

    # Read the latest day, week and month back through bitmapist, so a wrong
    # bit order or a bad rollup fails here instead of showing odd numbers.
    day, day_bits = max(events["active"].items())
    iso_year, iso_week, _ = day.isocalendar()
    week = WeekEvents("active", iso_year, iso_week, system=SYSTEM)
    month = MonthEvents("active", day.year, day.month, system=SYSTEM)
    checks: list[tuple[Any, int]] = [
        (DayEvents("active", day.year, day.month, day.day, system=SYSTEM), day_bits),
        (week, weeks[week.redis_key]),
        (month, months[month.redis_key]),
    ]
    for stored, bits in checks:
        ids = {i for i, bit in enumerate(reversed(bin(bits)[2:])) if bit == "1"}
        assert set(stored.get_uuids()) == ids, f"{stored.redis_key} reads back wrong"

    print(
        f"Seeded {len(events)} events, {keys} keys, {size / 1e6:.0f} MB "
        f"in {time.monotonic() - started:.1f}s",
        flush=True,
    )


# --- Redis


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_redis() -> int:
    # Same override the test suite honours.
    binary = os.environ.get("BITMAPIST_REDIS_SERVER_PATH") or shutil.which(
        "redis-server"
    )
    if not binary:
        sys.exit(
            "redis-server not found. Install it (`brew install redis`), or start one with "
            "`BITMAPIST_REDIS_PORT=6398 docker compose up -d redis` and rerun with --redis-port 6398."
        )
    port = free_port()
    workdir = tempfile.mkdtemp(prefix="bitmapist-cohort-demo-")
    proc = subprocess.Popen(
        [
            binary,
            "--port",
            str(port),
            "--bind",
            "127.0.0.1",
            "--dir",
            workdir,
            "--save",
            "",
            "--appendonly",
            "no",
        ],
        stdout=subprocess.DEVNULL,
    )

    def stop() -> None:
        proc.terminate()
        proc.wait(timeout=5)
        shutil.rmtree(workdir, ignore_errors=True)

    atexit.register(stop)
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return port
        except OSError:
            time.sleep(0.1)
    sys.exit(f"redis-server didn't start on port {port}")


# --- Web


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cohort demo</title>
<style>
  /* Styled like a typical internal admin page, so the fragment is seen the
     way hosts embed it: fonts forced onto every div, a grey form panel and
     the host's own submit button rule. */
  body {{ margin: 0; padding: 1em 20px 3em; background: #eee; }}
  body, div, td, th, h2, h3, h4 {{ font-family: sans-serif; font-size: small; color: #333; }}
  a {{ color: #db4c3f; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  header h1 {{ font-size: 16px; margin: 0 0 8px; }}
  header nav a {{ margin-right: 14px; }}
  main {{ margin-top: 16px; padding: 20px 24px; background: #fff; border: 1px solid #ccc; }}
  form.cohort_form {{ width: 100% !important; max-width: 1200px; }}
  .cohort_form {{ background-color: #eee; padding: 8px 0; border-radius: 4px; margin-bottom: 16px; }}
  .cohort_form input[type='submit'] {{ font-size: 14px; color: white; line-height: 1.7; border: 1px solid rgba(0, 0, 0, 0.1); border-radius: 3px; background-color: #555; padding: 5px 15px; }}
</style>
</head>
<body>
<header>
  <h1>bitmapist cohort demo <small style="font-weight: normal; color: #777">synthetic data, {days} days</small></h1>
  <nav>{shortcuts}</nav>
</header>
<main>
{form}
{data}
</main>
</body>
</html>
"""

TIME_GROUPS = {"days", "weeks", "months", "years"}


def make_handler(days: int) -> type[BaseHTTPRequestHandler]:
    catalog = selections()
    shortcuts = " ".join(
        f'<a href="/?{urlencode(params, doseq=True)}">{escape(label)}</a>'
        for label, params in SHORTCUTS
    )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            # Blank values kept: an empty funnel step is reported, not skipped.
            params = parse_qs(url.query, keep_blank_values=True)
            q = {k: v[-1] for k, v in params.items()}

            # Each side is a multi-select, so its events arrive as repeated
            # params. select1b/select2b still come from older links.
            picks: dict[str, Any] = {
                name: [event for event in params.get(name, []) if event in ALL_EVENTS]
                for name in ("select1", "select1b", "select2", "select2b")
            }
            time_group = (
                q.get("time_group") if q.get("time_group") in TIME_GROUPS else None
            )
            options: dict[str, Any] = {
                "time_group": time_group or "days",
                "as_percent": q.get("as_percent", "1") != "0",
                "num_results": _int(q.get("num_results"), 31, 1, 104),
                "num_of_rows": _int(q.get("num_of_rows"), 12, 1, 48),
                "start_date": _date(q.get("start_date")),
            }

            mode: Literal["cohort", "funnel"] = (
                "funnel" if q.get("mode") == "funnel" else "cohort"
            )
            # In order, as submitted: the funnel's steps are its repeated
            # `funnel` params, and the form shows them back as they were.
            steps = params.get("funnel", [])
            window = _int(q.get("funnel_window"), 3, 0, 30)

            data = ""
            if mode == "funnel":
                unknown = [
                    event for event in steps if event and event not in ALL_EVENTS
                ]
                if unknown:
                    data = _error(f"Unknown funnel event: {', '.join(unknown)}")
                elif any(steps) and time_group:
                    try:
                        funnel_data = get_funnel_data(
                            steps,
                            system=SYSTEM,
                            time_group=options["time_group"],
                            num_results=options["num_results"],
                            window=window,
                            start_date=options["start_date"],
                        )
                    except ValueError as error:
                        data = _error(str(error))
                    else:
                        data = render_html_funnel(funnel_data, catalog)
            elif picks["select1"] and picks["select2"] and time_group:
                dates_data = get_dates_data(system=SYSTEM, **picks, **options)
                if q.get("export_csv"):
                    self._send(
                        render_csv_data(dates_data, **options),
                        "text/csv; charset=utf-8",
                    )
                    return
                data = render_html_data(dates_data, **options)

            form = render_html_form(
                "/",
                selections1=catalog,
                selections2=catalog,
                **picks,
                **options,
                mode=mode,
                funnel=steps,
                funnel_selections=catalog,
                funnel_window=window,
            )
            self._send(
                PAGE.format(days=days, shortcuts=shortcuts, form=form, data=data),
                "text/html; charset=utf-8",
            )

        def _send(self, body: str, content_type: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(f"{self.address_string()} {format % args}\n")

    return Handler


def _error(message: str) -> str:
    # Marked as funnel output, so switching to Cohort hides it with the results.
    return (
        f'<p style="color: #c3392c" data-cohort-results="funnel">{escape(message)}</p>'
    )


def _date(value: str | None) -> str | None:
    """`value` if it's a real YYYY-MM-DD date, else None."""
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return None


def _int(value: str | None, default: int, low: int, high: int) -> int:
    try:
        return min(high, max(low, int(value))) if value else default
    except ValueError:
        return default


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--port", type=int, default=8099, help="HTTP port (default: 8099)"
    )
    parser.add_argument(
        "--redis-port",
        type=int,
        help="use this Redis instead of starting a throwaway one",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=200,
        help="days of history to generate (default: 200)",
    )
    parser.add_argument(
        "--signups",
        type=int,
        default=120,
        help="average signups per day (default: 120)",
    )
    parser.add_argument("--seed", type=int, default=7, help="random seed (default: 7)")
    parser.add_argument(
        "--no-seed",
        action="store_true",
        help="serve whatever is already in --redis-port",
    )
    args = parser.parse_args(argv)

    if args.no_seed and args.redis_port is None:
        parser.error("--no-seed needs --redis-port")
    if args.days < 1 or args.signups < 1:
        parser.error("--days and --signups must be at least 1")
    # Exit normally on `kill`, so atexit stops the throwaway Redis too.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    redis_port = args.redis_port or start_redis()
    setup_redis(SYSTEM, "127.0.0.1", redis_port)
    if not args.no_seed:
        # Seeding SETs whole bitmaps, which would replace real data.
        if args.redis_port and get_event_names(SYSTEM):
            parser.error(
                f"Redis on port {redis_port} already has bitmapist keys and seeding "
                "would overwrite them. Point --redis-port at an empty Redis, or pass "
                "--no-seed to browse what's there."
            )
        seed(args.days, args.signups, args.seed)

    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.days))
    print(
        f"Cohort demo on http://127.0.0.1:{args.port}/ (Redis on port {redis_port}). Ctrl-C to stop.",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
