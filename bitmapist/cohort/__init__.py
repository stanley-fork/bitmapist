"""
bitmapist.cohort
~~~~~~~~~~~~~~~~
Implements cohort analytics on top of the data stored in bitmapist.

This library makes it possible to implement real-time, highly scalable analytics that can answer following questions:

* Generate a cohort table over real-time data stored in bitmapist
* How many % of users that were active last [days, weeks, months] are still active?
* How many % of users that performed action X also performed action Y (and this over time)

A screenshot of the library in action:
https://d2dq6e731uoz0t.cloudfront.net/d5b299fafecc15eb3ea9f7f12f70a061/as/cohort.png

If you want to read more about cohort please read following:
* http://en.wikipedia.org/wiki/Cohort_(statistics)
* https://mixpanel.com/docs/learn-the-features/retention-overview [ I was inspired by this, but didn't want to pay the steep price ]


Examples
========

Mark user 123 as active and mark some other events::

    from bitmapist import mark_event

    mark_event('active', 123)
    mark_event('song:add', 123)
    mark_event('song:play', 123)

Generate the form that makes it easy to query the bitmapist database::

    html_form = bitmapist_cohort.render_html_form(
        action_url='/_Cohort',
        selections1=[ ('Are Active', 'active'), ],
        selections2=[ ('Played song', 'song:play'), ],
        time_group='days',
        select1='active',
        select2='song:play'
    )

    # action_url is the action URL of the <form> element
    # selections1, selections2 specifies the events that the user can select in the form
    # time_group can be `days`, `weeks` or `months`
    # select1, select2 specifies the current selected events in the <form>

Get the data and render it via HTML::

    dates_data = bitmapist_cohort.get_dates_data(select1='active',
                                                 select2='song:play',
                                                 time_group='days',
                                                 system='default')

    html_data = bitmapist_cohort.render_html_data(dates_data,
                                                  time_group='days')

    # All the arguments should come from the FORM element (html_form)
    # but to make things more clear I have filled them in directly

:copyright: 2012 by Doist Ltd.
:developer: Amir Salihefendic ( http://amix.dk )
:license: BSD-3-Clause
"""

import json
import math
from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, date, datetime, timedelta
from os import path
from typing import Any, Literal
from uuid import uuid4

from dateutil.relativedelta import relativedelta
from mako.lookup import TemplateLookup
from redis.client import Pipeline, Redis

from bitmapist import (
    BitOpAnd,
    BitOperation,
    DayEvents,
    GenericPeriodEvents,
    MonthEvents,
    System,
    WeekEvents,
    YearEvents,
    _bitop_key_prefix,
    _bitop_keys,
    delete_runtime_bitop_keys,
    get_redis,
)

# (title, section, [(label, event), ...]); searching matches the section name.
OptionGroup = tuple[str | None, str, list[tuple[str, str]]]
# A (label, event) pair, or a '---' / '--- Title' separator.
Selection = str | Sequence[Any]
# One event name, several that must all match, or nothing.
EventNames = str | Iterable[str] | None
# What the cohort counts: one period's events, or several ANDed together.
_Events = GenericPeriodEvents | BitOperation
# Builds one period's events for an event name, e.g. `_day_events_fn`.
_EventsFn = Callable[[str, date, System], _Events]

# --- HTML rendering

# Tom Select is vendored (not loaded from a CDN) so the cohort form makes no
# third-party network calls at runtime and works offline. The assets are inlined
# into the fragment because the library has no static-serving mechanism of its
# own -- consumers just embed the string returned by render_html_form(). Note
# that inline tags still require the host's CSP to permit inline script/style
# (or that callers pass include_assets=False and load Tom Select themselves).
_TOM_SELECT_CSS = "tmpl/vendor/tom-select-2.3.1.default.min.css"
_TOM_SELECT_JS = "tmpl/vendor/tom-select-2.3.1.complete.min.js"

_VENDOR_CACHE: dict[str, str] = {}


def _read_vendor_asset(relative_path: str) -> str:
    if relative_path not in _VENDOR_CACHE:
        file_path = path.join(path.dirname(path.abspath(__file__)), relative_path)
        with open(file_path, encoding="utf-8") as f:
            _VENDOR_CACHE[relative_path] = f.read()
    return _VENDOR_CACHE[relative_path]


def render_html_form(
    action_url: str,
    selections1: Sequence[Selection],
    selections1b: Sequence[Selection] | None = None,
    selections2: Sequence[Selection] | None = None,
    selections2b: Sequence[Selection] | None = None,
    time_group: Literal["days", "weeks", "months", "years"] = "days",
    select1: EventNames = None,
    select1b: EventNames = None,
    select2: EventNames = None,
    select2b: EventNames = None,
    as_percent: bool = True,
    num_results: int = 31,
    num_of_rows: int = 12,
    start_date: str | None = None,
    include_assets: bool = True,
    mode: Literal["cohort", "funnel"] = "cohort",
    funnel: EventNames = None,
    funnel_selections: Sequence[Selection] | None = None,
    funnel_window: int = 3,
) -> str:
    """
    Render a HTML form that can be used to query the data in bitmapist.

    Each side of the query ("people who ..." and "came back to ...") is one
    multi-select: every event picked on a side must match (AND). The form
    submits them as repeated parameters (`select1=a&select1=b`), so the
    handler must read `select1` and `select2` as lists.

    :param :action_url The action URL of the <form> element. The form will always to a GET request.
    :param :selections1 A list of selections that the user can filter by, example `[ ('Are Active', 'active'), ]`.
        A `'--- Title'` string starts a section, shown as a header in the dropdown;
        searching its name (from the start of a word) finds every event in it. A
        bare `'---'` draws a divider inside the current section. The same applies
        to the other `selections*` lists.
    :param :selections1b Extra selections offered on the first side, example `[ ('in US', 'country:US'), ]`.
        Entries not already in `selections1` follow it in a group of their own.
    :param :selections2 A list of selections that the user can filter by, example `[ ('Played song', 'song:play'), ]`
    :param :selections2b Extra selections offered on the second side, example `[ ('Playlist', 'playlist:new'), ]`
    :param :time_group What data should be clustered by, can be `days`, `weeks`, `months`, `years`
    :param :select1 The selected event(s) on the first side: a string or a list
    :param :select1b Another selected event on the first side (optional, for older links)
    :param :select2 The selected event(s) on the second side: a string or a list
    :param :select2b Another selected event on the second side (optional, for older links)
    :param :include_assets Whether to inline the vendored Tom Select CSS/JS into
        the fragment. Defaults to `True`. Set to `False` when rendering more than
        one form on a page, or when the host page already loads Tom Select, to
        avoid shipping the library more than once. The searchable dropdowns still
        initialize as long as Tom Select is available on the page.
    :param :mode Which form to show first: `cohort` or `funnel`
    :param :funnel The funnel's steps, in order (see `get_funnel_data`)
    :param :funnel_selections The events a funnel step can be, like `selections1`.
        Passing it adds the Cohort | Funnel switch. The form then also submits
        `mode` (`cohort` or `funnel`), the funnel's steps as repeated `funnel`
        parameters in order (blank for an empty step), and `funnel_window`.
        Both modes' fields submit, so each keeps its events across runs.
    :param :funnel_window The funnel's window (see `get_funnel_data`)

    """
    selections2 = selections2 or selections1
    # As submitted, repeats included, so an error about step 3 finds a step 3.
    steps = (
        [funnel]
        if isinstance(funnel, str)
        else ["" if step is None else str(step) for step in funnel or []]
    )[:FUNNEL_MAX_STEPS]
    funnel_enabled = funnel_selections is not None

    return (
        get_lookup()
        .get_template("form_data.mako")
        .render(
            selections1=_option_groups_with_extra(selections1, selections1b),
            selections2=_option_groups_with_extra(selections2, selections2b),
            selected1=set(_event_names(select1, select1b)),
            selected2=set(_event_names(select2, select2b)),
            # Unique per render, so <label for> works with several forms on a page.
            form_id=f"cohort-{uuid4().hex[:8]}",
            time_group=time_group,
            action_url=action_url,
            as_percent=as_percent,
            num_results=int(num_results),
            num_of_rows=int(num_of_rows),
            start_date=start_date,
            include_assets=include_assets,
            funnel_enabled=funnel_enabled,
            mode="funnel" if funnel_enabled and mode == "funnel" else "cohort",
            funnel_groups=_option_groups(funnel_selections or []),
            # Always at least the minimum, so each row asks for a step.
            funnel_steps=steps + [""] * (FUNNEL_MIN_STEPS - len(steps)),
            funnel_min_steps=FUNNEL_MIN_STEPS,
            funnel_max_steps=FUNNEL_MAX_STEPS,
            funnel_window=int(funnel_window),
            funnel_window_options=_window_options(time_group, int(funnel_window)),
            tom_select_css=_read_vendor_asset(_TOM_SELECT_CSS)
            if include_assets
            else "",
            tom_select_js=_read_vendor_asset(_TOM_SELECT_JS) if include_assets else "",
        )
    )


def _option_groups_with_extra(
    selections: Sequence[Selection], extra: Sequence[Selection] | None
) -> list[OptionGroup]:
    """Groups for `selections`, then any options from `extra` it doesn't offer.

    The extras get groups of their own, so they never join the last section.
    """
    groups = _option_groups(selections)
    if not extra:
        return groups
    _option_groups(extra)  # reject malformed entries before any are dropped below
    offered = {item[1] for item in selections if not isinstance(item, str)}
    added: list[Selection] = []
    for item in extra:
        if isinstance(item, str):
            added.append(item)
        elif item[1] not in offered:  # also drops repeats within `extra`
            offered.add(item[1])
            added.append(item)
    return groups + _option_groups(["---", *added])


def _option_groups(selections: Iterable[Selection]) -> list[OptionGroup]:
    """Split a flat selections list into `(title, section, options)` groups.

    Options before the first separator get `None` as their title and render
    outside any `<optgroup>`. A `'--- Title'` starts a section. A bare `'---'`
    starts an untitled group, drawn as a divider inside the current section,
    whose events still match the section's name when searching. Empty groups
    (consecutive or trailing separators) are dropped.
    """
    groups: list[OptionGroup] = [(None, "", [])]
    section = ""
    for item in selections:
        if isinstance(item, str):
            if not item.startswith("---"):
                raise ValueError(
                    "Cohort selections must be (label, event) pairs or '---' "
                    f"separators, got {item!r}"
                )
            title = item.lstrip("-").strip()
            if not title and groups[-1][0] is not None and not groups[-1][2]:
                continue  # a divider right after a separator would hide its title
            section = title or section
            groups.append((title, section, []))
        else:
            groups[-1][2].append((str(item[0]), str(item[1])))
    return [group for group in groups if group[2]]


def render_html_data(
    dates_data: Iterable[Sequence[Any]],
    as_percent: bool = True,
    time_group: Literal["days", "weeks", "months", "years"] = "days",
    num_results: int = 31,
    num_of_rows: int = 12,
    start_date: str | None = None,
) -> str:
    """
    Render's data as HTML, inside a TABLE element, with a collapsible
    "Visualize" section above it that charts the same numbers.

    :param :dates_data The data that's returned by `get_dates_data`
    :param :as_percent Should the data be shown as percents or as counts. Defaults to `True`
    :param :time_group What is the data grouped by? Can be `days`, `weeks`, `months`, `years`
    """
    dates_data = list(dates_data)  # read twice below, so one-shot iterables work
    chart_data = _chart_data(dates_data, as_percent, time_group, num_of_rows)
    return (
        get_lookup()
        .get_template("table_data.mako")
        .render(
            dates_data=dates_data,
            as_percent=as_percent,
            time_group=time_group,
            num_results=num_results,
            num_of_rows=num_of_rows,
            start_date=start_date,
            complete=[row["complete"] for row in chart_data["rows"]],
            averages=chart_data["average"],
            chart_json=_script_json(chart_data),
        )
    )


_UNIT_NAMES = {
    "days": ("day", "days"),
    "weeks": ("week", "weeks"),
    "months": ("month", "months"),
    "years": ("year", "years"),
}


def render_html_funnel(
    funnel_data: dict[str, Any], selections: Sequence[Selection] | None = None
) -> str:
    """
    Render a funnel from `get_funnel_data` as HTML: a row per step, with how
    many people did it and every step before it.

    :param :funnel_data What `get_funnel_data` returned
    :param :selections The selections the steps were picked from, to label them
    """
    labels = {
        event: label
        for _title, _section, options in _option_groups(selections or [])
        for label, event in options
    }
    one, many = _UNIT_NAMES[funnel_data["time_group"]]
    window = funnel_data["window"]
    counted = funnel_data["counted"]
    steps = funnel_data["steps"]
    entrants = steps[0]["count"]

    rows = []
    for k, step in enumerate(steps):
        previous = steps[k - 1]["count"] if k else None
        rows.append(
            {
                "event": step["event"],
                "label": labels.get(step["event"], step["event"]),
                "count": step["count"],
                "of_entrants": _share(step["count"], entrants),
                "of_previous": None
                if previous is None
                else _share(step["count"], previous),
                "lost": None if previous is None else previous - step["count"],
            }
        )

    if window == 0:
        within = f"that same {one}"
    elif window == 1:
        within = f"that {one} or the next"
    else:
        within = f"that {one} or the next {window}"
    window_text = f"entry {one} only" if window == 0 else f"entry {one} + {window} more"
    left_out = funnel_data["periods"] - counted["count"]
    scope = None
    if counted["count"]:
        first, last = (
            _period_label(counted[end], funnel_data["time_group"])
            for end in ("first", "last")
        )
        scope = " · ".join(
            filter(
                None,
                [
                    f"{counted['count']} entry {one if counted['count'] == 1 else many}",
                    first if first == last else f"{first} – {last}",
                    f"window: {window_text}",
                    left_out == 1 and f"1 newer {one} left out (window still open)",
                    left_out > 1
                    and f"{left_out} newer {many} left out (windows still open)",
                ],
            )
        )

    if not counted["count"]:
        empty = (
            "No window in this range has closed yet. Pick an earlier start date or"
            " a shorter window."
            if window
            else f"No entry {one} in this range has ended yet. Pick an earlier start date."
        )
    elif not entrants:
        empty = (
            f"Nobody did step 1 in this entry {one}."
            if counted["count"] == 1
            else f"Nobody did step 1 in these entry {many}."
        )
    else:
        empty = None

    return (
        get_lookup()
        .get_template("funnel_data.mako")
        .render(
            rows=rows,
            entrants=entrants,
            matched=steps[-1]["count"],
            overall=_share(steps[-1]["count"], entrants),
            scope=scope,
            rule=(
                f"Each row counts unique people who did step 1 in an entry {one} and"
                f" every step up to that row in {within}, in any order."
            ),
            empty=empty,
        )
    )


def _period_label(iso_date: str, time_group: str) -> str:
    """How an entry period reads in the funnel's coverage line."""
    day = datetime.strptime(iso_date, "%Y-%m-%d")
    if time_group == "years":
        return f"{day:%Y}"
    if time_group == "months":
        return f"{day:%b %Y}"
    return f"{day.day} {day:%b %Y}"


_WINDOWS = (0, 1, 2, 3, 4, 6, 7, 12, 14, 30)


def _window_options(time_group: str, current: int) -> list[tuple[int, str]]:
    """The funnel window's choices, worded in `time_group`'s unit."""
    one = _UNIT_NAMES.get(time_group, _UNIT_NAMES["days"])[0]
    return [
        (n, f"Entry {one} only" if n == 0 else f"Entry {one} + {n} more")
        for n in sorted({*_WINDOWS, current})
    ]


def _share(part: int, whole: int | None) -> float | None:
    """`part` as a percentage of `whole`, or None when there's nothing to divide."""
    return 100 * part / whole if whole else None


def _script_json(data: Any) -> str:
    """JSON safe inside <script type="application/json">: nothing can close the tag."""
    return json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")


_PERIOD_UNITS = {"days": "Day", "weeks": "Week", "months": "Month", "years": "Year"}

# How many cohorts each side of "newest vs previous" averages: a full week
# of days (so weekdays don't skew it), a month of weeks, a quarter of months.
_COMPARE_WINDOW = {"days": 7, "weeks": 4, "months": 3, "years": 1}

# The periods the comparison panel leads with.
_KEY_PERIODS = {"days": [1, 7], "weeks": [1, 4], "months": [1, 3], "years": [1]}


def _period_key(dt: datetime, time_group: str) -> Any:
    """Identifies the day, ISO week, month or year that `dt` falls in."""
    if time_group == "days":
        return dt.date()
    if time_group == "weeks":
        return tuple(dt.isocalendar())[:2]
    if time_group == "months":
        return (dt.year, dt.month)
    return dt.year


def _shift(dt: datetime, time_group: str, periods: int) -> datetime:
    if time_group == "days":
        return dt + timedelta(days=periods)
    if time_group == "weeks":
        return dt + relativedelta(weeks=periods)
    if time_group == "months":
        return dt + relativedelta(months=periods)
    return dt + relativedelta(years=periods)


def _complete_periods(
    start: datetime, time_group: str, periods: int, now: datetime
) -> int:
    """How many of a cohort's periods, counting from its own, have already ended.

    The period containing `now` is still collecting events, so its numbers
    are lower than they'll end up; charting it would draw a fake drop.
    """
    current = _period_key(now, time_group)
    for k in range(periods):
        if _period_key(_shift(start, time_group, k), time_group) >= current:
            return k
    return periods


def _cohort_label(start: datetime, time_group: str) -> tuple[str, str]:
    """A cohort's (full, short) label for chart tooltips and axes."""
    if time_group == "days":
        return start.strftime("%d %b %Y"), start.strftime("%d %b")
    if time_group == "weeks":
        monday = start - timedelta(days=start.weekday())
        return monday.strftime("Week of %d %b %Y"), monday.strftime("%d %b")
    if time_group == "months":
        return start.strftime("%B %Y"), start.strftime("%b %Y")
    return start.strftime("%Y"), start.strftime("%Y")


def _chart_data(
    dates_data: Iterable[Sequence[Any]],
    as_percent: bool,
    time_group: str,
    num_of_rows: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    """What the Visualize charts plot, derived from `get_dates_data` rows.

    `values` keeps the table's gaps as `None` (no cohort, or no return event
    marked). `complete` counts the leading periods that have ended; `average`
    is the equal-weight mean of each period's complete, non-empty values.
    """
    now = now or datetime.now(tz=UTC)
    periods = int(num_of_rows) + 1
    rows = []
    for start, size, *cells in dates_data:
        label, short = _cohort_label(start, time_group)
        rows.append(
            {
                "label": label,
                "short": short,
                "size": size,
                "values": [None if v == "" else v for v in cells[:periods]],
                "complete": _complete_periods(start, time_group, periods, now),
            }
        )
    average, spread = [], []
    for k in range(periods):
        seen = sorted(
            row["values"][k]
            for row in rows
            if k < row["complete"] and row["values"][k] is not None
        )
        average.append(sum(seen) / len(seen) if seen else None)
        # The middle half of cohorts; too few cohorts make quartiles meaningless.
        spread.append(
            [_quantile(seen, 0.25), _quantile(seen, 0.75)] if len(seen) >= 4 else None
        )
    window = _COMPARE_WINDOW[time_group]
    return {
        "unit": _PERIOD_UNITS[time_group],
        "percent": bool(as_percent),
        "rows": rows,
        "average": average,
        "spread": spread,
        "window": window,
        "key_periods": [k for k in _KEY_PERIODS[time_group] if k < periods] or [0],
        "compare": [
            _compare(rows, k, window, bool(as_percent)) for k in range(periods)
        ],
    }


def _quantile(sorted_values: list, q: float) -> float:
    """Linear-interpolated quantile of an already sorted, non-empty list."""
    pos = (len(sorted_values) - 1) * q
    low, high = math.floor(pos), math.ceil(pos)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (pos - low)


def _compare(rows: list[dict], k: int, window: int, as_percent: bool) -> dict:
    """Newest `window` cohorts that finished period `k` vs the `window` before.

    Each side is the equal-weight mean of its cohorts' values, like the
    table's average row. In percent mode the change is flagged as noise when
    it's within a 95% interval for that difference of means, taking every
    cohort as a binomial draw at the pooled rate: a tiny cohort moves an
    equal-weight mean a lot, so it widens the interval accordingly.
    """
    finished = [row for row in rows if k < row["complete"]]
    recent, previous = finished[-window:], finished[-2 * window : -window]
    result: dict[str, Any] = {"period": k, "delta": None, "noise": False, "note": None}
    if len(previous) < window:
        result["note"] = f"Needs {2 * window} finished cohorts, has {len(finished)}"
        return result
    sides = {"recent": recent, "previous": previous}
    for name, side in sides.items():
        result[name] = {
            "from": side[0]["short"],
            "to": side[-1]["short"],
            "mean": None,
        }
    if any(row["values"][k] is None for side in sides.values() for row in side):
        result["note"] = "Some cohorts have no data for this period"
        return result
    for name, side in sides.items():
        result[name]["mean"] = sum(row["values"][k] for row in side) / window
    result["delta"] = result["recent"]["mean"] - result["previous"]["mean"]
    both = recent + previous
    if as_percent and all(row["size"] for row in both):
        returned = sum(row["values"][k] * row["size"] / 100 for row in both)
        p = min(1.0, max(0.0, returned / sum(row["size"] for row in both)))
        inverse_sizes = sum(1 / row["size"] for row in both)
        se = 100 * math.sqrt(p * (1 - p) * inverse_sizes) / window
        # <=: identical all-0% or all-100% windows have zero change and zero se.
        result["noise"] = abs(result["delta"]) <= 1.96 * se
    return result


def render_csv_data(
    dates_data: Iterable[Sequence[Any]],
    as_percent: bool = True,
    time_group: Literal["days", "weeks", "months", "years"] = "days",
    num_results: int = 31,
    num_of_rows: int = 12,
    start_date: str | None = None,
) -> str:
    """Render's data as CSV."""
    return (
        get_lookup()
        .get_template("table_data_csv.mako")
        .render(
            dates_data=dates_data,
            as_percent=as_percent,
            time_group=time_group,
            num_results=num_results,
            num_of_rows=num_of_rows,
            start_date=start_date,
        )
    )


# --- Data rendering


def get_dates_data(
    select1: EventNames,
    select2: EventNames,
    select1b: EventNames = None,
    select2b: EventNames = None,
    time_group: Literal["days", "weeks", "months", "years"] = "days",
    system: System = "default",
    as_percent: bool = True,
    num_results: int = 31,
    num_of_rows: int = 12,
    start_date: str | None = None,
) -> list[list[Any]]:
    """
    Fetch the data from bitmapist.

    :param :select1 The cohort's event, or a list of events that must all match
        (e.g. `active` or `['active', 'country:US']`)
    :param :select1b Another event to AND with `select1` (optional, kept for
        older callers; same as adding it to the `select1` list)
    :param :select2 The return event, or a list of events that must all match
        (e.g. `song:played`)
    :param :select2b Another event to AND with `select2` (optional)
    :param :time_group What is the data grouped by? Can be `days`, `weeks`, `months`, `years`
    :param :system What bitmapist should be used?
    :param :as_percent If `True` then percents as calculated and shown. Defaults to `True`
    :return A list of day data, formatted like `[[datetime, count], ...]`
    """
    num_results = int(num_results)
    num_of_rows = int(num_of_rows)

    events1 = _event_names(select1, select1b)
    events2 = _event_names(select2, select2b)
    if not events1 or not events2:
        raise ValueError(
            "get_dates_data needs at least one event in select1 and in select2"
        )

    if start_date:
        now = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=UTC)
        now = now + timedelta(days=num_results - 1)
    else:
        now = datetime.now(tz=UTC)

    # Days
    if time_group == "days":
        fn_get_events = _day_events_fn

        date_range = num_results
        now = now - timedelta(days=num_results - 1)

        def timedelta_inc(delta: int) -> relativedelta | timedelta:
            return timedelta(days=delta)

    # Weeks
    elif time_group == "weeks":
        fn_get_events = _weeks_events_fn

        date_range = num_results
        now = now - relativedelta(weeks=num_results - 1)

        def timedelta_inc(delta: int) -> relativedelta | timedelta:
            return relativedelta(weeks=delta)

    # Months
    elif time_group == "months":
        fn_get_events = _month_events_fn

        date_range = num_results
        now = now - relativedelta(months=num_results - 1)
        now -= timedelta(days=now.day - 1)

        def timedelta_inc(delta: int) -> relativedelta | timedelta:
            return relativedelta(months=delta)

    # Years
    elif time_group == "years":
        fn_get_events = _year_events_fn

        num_results = 3

        date_range = num_results
        now = now - relativedelta(years=num_results - 1)

        def timedelta_inc(delta: int) -> relativedelta | timedelta:
            return relativedelta(years=delta)

    dates = []

    for _i in range(date_range):
        result: list[Any] = [now]

        # events for select1 (+select1b)
        select1_events = _all_of(events1, fn_get_events, now, system)

        select1_count = len(select1_events)
        result.append(select1_count)

        # Move in time
        for t_delta in range(num_of_rows + 1):
            if select1_count == 0:
                result.append("")
                continue

            delta_now = now + timedelta_inc(t_delta)

            # events for select2 (+select2b)
            select2_events = _all_of(events2, fn_get_events, delta_now, system)

            if not select2_events.has_events_marked():
                result.append("")
                continue

            both_events = BitOpAnd(system, select1_events, select2_events)
            both_count = len(both_events)

            # Append to result
            if both_count == 0:
                result.append(0.0)
            elif as_percent:
                result.append((float(both_count) / float(select1_count)) * 100)
            else:
                result.append(both_count)

        dates.append(result)
        now = now + timedelta_inc(1)

    # clean up results of BitOps
    delete_runtime_bitop_keys()

    return dates


# --- Funnels

FUNNEL_MIN_STEPS = 2
FUNNEL_MAX_STEPS = 8

TimeGroup = Literal["days", "weeks", "months", "years"]


def get_funnel_data(
    steps: Sequence[str],
    time_group: TimeGroup = "days",
    system: System = "default",
    num_results: int = 31,
    window: int = 3,
    start_date: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Count how many people reach each step of an any-order funnel.

    Someone matches step k when, in one entry period, they did `steps[0]` and
    every step up to k in that period or the `window` periods after it.
    Bitmaps say whether someone did an event in a period, not when within it,
    so the order of the steps isn't checked. Taking the union over entry
    periods counts each person once, however often they did step 1.

    Only entry periods whose window has ended are counted: a window that's
    still open would show a drop that isn't real yet. Without `start_date`,
    the range is the `num_results` newest entry periods whose window has ended.

    :param :steps 2 to 8 distinct event names, in funnel order
    :param :time_group The period: `days`, `weeks`, `months` or `years`
    :param :system The bitmapist system to read; a pipeline won't do, since
        counts are read as it goes
    :param :num_results How many entry periods the range has
    :param :window How many periods after the entry period count, from 0
    :param :start_date The first entry period, as `YYYY-MM-DD`
    :param :now The current time; defaults to now
    :return A dict with the `steps` (each `{"event", "count"}`), the
        `time_group` and `window`, the range's `periods` that have started, and
        the entry periods `counted` because their window has ended (`{"count",
        "first", "last"}`, dates as `YYYY-MM-DD`)
    """
    if isinstance(steps, str):
        raise TypeError("steps must be a list of event names, not one string")
    names = list(steps)
    if not FUNNEL_MIN_STEPS <= len(names) <= FUNNEL_MAX_STEPS:
        raise ValueError(
            f"A funnel needs {FUNNEL_MIN_STEPS} to {FUNNEL_MAX_STEPS} steps, not {len(names)}."
        )
    for k, name in enumerate(names):
        if not name:
            raise ValueError(f"Choose an event for step {k + 1}.")
        if name in names[:k]:
            raise ValueError(
                f"Steps {names.index(name) + 1} and {k + 1} both use {name}."
                " Each step needs its own event."
            )
    if time_group not in _EVENTS_FNS:
        raise ValueError(f"Unknown time_group {time_group!r}")
    num_results = int(num_results)
    window = int(window)
    if num_results < 1 or window < 0:
        raise ValueError("num_results must be at least 1 and window at least 0")

    _client(system)  # reject a pipeline whether or not any window has closed

    # Bitmap periods are UTC, so compare in UTC whatever zone `now` is in.
    now = (now or datetime.now(tz=UTC)).astimezone(UTC)
    current = _period_start(now, time_group)
    start = None
    if start_date:
        start = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=UTC)
        if start.date() > now.date():
            raise ValueError(f"Start date {start_date} is in the future.")
    try:
        if start:
            first = _period_start(start, time_group)
        else:
            # The newest entry period whose window has ended, and the ones before.
            newest = _shift(current, time_group, -(window + 1))
            first = _shift(newest, time_group, -(num_results - 1))
        entries = []
        for i in range(num_results):
            entry = _shift(first, time_group, i)
            if entry > current:
                break  # later entries can't have a closed window either
            entries.append(entry)
        # A window has ended once the period after its last one has started.
        closed = [
            entry for entry in entries if _shift(entry, time_group, window) < current
        ]
    except (OverflowError, ValueError):
        raise ValueError(
            f"window {window} and num_results {num_results} reach past year 1 or 9999"
        ) from None

    counts = [0] * len(names)
    if closed:
        counts = _count_funnel(names, closed, window, time_group, system)
    return {
        "time_group": time_group,
        "window": window,
        "periods": len(entries),
        "counted": {
            "count": len(closed),
            "first": closed[0].strftime("%Y-%m-%d") if closed else None,
            "last": closed[-1].strftime("%Y-%m-%d") if closed else None,
        },
        "steps": [
            {"event": name, "count": count}
            for name, count in zip(names, counts, strict=True)
        ],
    }


def _count_funnel(
    names: list[str],
    entries: list[datetime],
    window: int,
    time_group: str,
    system: System,
) -> list[int]:
    """Step counts over `entries`: per entry period, each step narrows the last."""
    fn_get_events = _EVENTS_FNS[time_group]
    scratch = _Scratch(system)
    # Bitmaps this call built as its own, by event and period start, so each
    # is built once however many entry windows reach it.
    owned: dict[tuple[str, datetime], str] = {}
    unions: list[str | None] = [None] * len(names)

    def build(name: str, when: datetime) -> str:
        if name in CUSTOM_HANDLERS:
            # A handler's BitOps would be named after their operands, shared
            # with every request that builds the same ones and could delete them
            # mid-read: name them as this call's own, copy the result, and
            # delete what the handler built.
            prefix = f"{scratch.prefix}_handler_"
            try:
                with _bitop_key_prefix(prefix, ttl=_SCRATCH_TTL):
                    built = fn_get_events(name, when, system).redis_key
                # bitmapist-server's BITOP OR takes two sources at least.
                return scratch.combine("OR", [built, built])
            finally:
                _drop_bitop_keys(prefix)
        # `YearEvents` ORs the 12 months under a shared key.
        months = [
            MonthEvents(name, when.year, month, system).redis_key
            for month in range(1, 13)
        ]
        return scratch.combine("OR", months)

    def key_of(name: str, when: datetime) -> str:
        """The key of `name`'s bitmap for the period starting at `when`."""
        if name not in CUSTOM_HANDLERS and time_group != "years":
            return fn_get_events(name, when, system).redis_key
        if (name, when) not in owned:
            owned[name, when] = build(name, when)
        return owned[name, when]

    def add_to_union(k: int, chain: str) -> None:
        union = unions[k]
        unions[k] = chain if union is None else scratch.combine("OR", [union, chain])

    try:
        for entry in entries:
            # Entries go forward and windows only look ahead, so earlier
            # periods are done with.
            for period in [period for period in owned if period[1] < entry]:
                del owned[period]
            chain = key_of(names[0], entry)
            if scratch.count(chain):
                add_to_union(0, chain)
                for k, name in enumerate(names[1:], start=1):
                    periods = [
                        key_of(name, _shift(entry, time_group, i))
                        for i in range(window + 1)
                    ]
                    within = (
                        periods[0]
                        if len(periods) == 1
                        else scratch.combine("OR", periods)
                    )
                    chain = scratch.combine("AND", [chain, within])
                    if not scratch.count(chain):
                        break
                    add_to_union(k, chain)
            # Only the running unions and the bitmaps still ahead outlive an
            # entry, which bounds the memory.
            scratch.keep_only({*owned.values(), *unions})
        return [scratch.count(union) if union else 0 for union in unions]
    finally:
        scratch.drop(scratch.keys)


def _drop_bitop_keys(prefix: str) -> None:
    """Delete the BitOps this thread built under `prefix`, and forget them."""
    registry = _bitop_keys()
    for system, keys in list(registry.items()):
        mine = {key for key in keys if key.startswith(prefix)}
        if mine:
            get_redis(system).delete(*mine)
            keys -= mine
        if not keys:
            del registry[system]  # don't keep a client alive for an empty set


def _client(system: System) -> Redis:
    client = get_redis(system)
    if isinstance(client, Pipeline):
        raise TypeError("Funnels read counts as they go, so system can't be a pipeline")
    return client


_SCRATCH_TTL = 3600


class _Scratch:
    """
    BITOP destinations owned by one call. A `BitOperation` names its key after
    its operands, so two requests for the same funnel would share keys, and
    one cleaning up would delete the other's while it still reads them.
    """

    def __init__(self, system: System) -> None:
        self.cli = _client(system)
        self.prefix = f"trackist_bitop_funnel_{uuid4().hex}"
        self.made = 0
        self.keys: set[str] = set()

    def combine(self, operation: str, sources: list[str]) -> str:
        key = f"{self.prefix}_{self.made}"
        self.made += 1
        self.keys.add(key)
        # The expiry only matters if the process dies mid-call; a call takes
        # seconds and deletes its keys when done.
        with self.cli.pipeline(transaction=False) as pipe:
            pipe.bitop(operation, key, *sources)
            pipe.expire(key, _SCRATCH_TTL)
            pipe.execute()
        return key

    def count(self, key: str) -> int:
        return int(self.cli.bitcount(key))

    def keep_only(self, keep: AbstractSet[str | None]) -> None:
        """
        Delete every key but `keep` and push back the expiry of those kept, in
        one round trip, so a long call can't lose a running union.
        """
        drop = self.keys - keep
        with self.cli.pipeline(transaction=False) as pipe:
            if drop:
                pipe.delete(*drop)
            for key in self.keys - drop:
                pipe.expire(key, _SCRATCH_TTL)
            pipe.execute()
        # Only once they're gone, so the final cleanup still has them if not.
        self.keys -= drop

    def drop(self, keys: Iterable[str]) -> None:
        """Delete these keys if this call made them; anything else is left alone."""
        mine = [key for key in keys if key in self.keys]
        if mine:
            self.cli.delete(*mine)
            self.keys.difference_update(mine)


def _period_start(dt: datetime, time_group: str) -> datetime:
    """The first moment of the day, ISO week, month or year containing `dt`."""
    day = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    if time_group == "weeks":
        return day - timedelta(days=day.weekday())
    if time_group == "months":
        return day.replace(day=1)
    if time_group == "years":
        return day.replace(month=1, day=1)
    return day


def _event_names(*selections: EventNames) -> list[str]:
    """Flatten event names given as strings or lists, dropping blanks and repeats."""
    names: list[str] = []
    for selection in selections:
        if not selection:
            continue
        for name in [selection] if isinstance(selection, str) else selection:
            if name and name not in names:
                names.append(name)
    return names


def _all_of(
    names: list[str], fn_get_events: _EventsFn, when: date, system: System
) -> _Events:
    """Users who did every event in `names` during the period containing `when`."""
    events = [fn_get_events(name, when, system) for name in names]
    return events[0] if len(events) == 1 else BitOpAnd(system, *events)


# --- Custom handlers

CUSTOM_HANDLERS: dict[str, Callable[..., Any]] = {}


def set_custom_handler(event_name: str, callback: Callable[..., Any]) -> None:
    """
    Set a custom handler for `event_name`.
    This makes it possible to construct event names that are complex
    (for example looking at active & (web | ios)).

    The signature of `callback` is callback(key, cls, cls_args)
    Where cls is DayEvents, WeekEvents, MonthEvents or YearEvents and
    cls_args is the list of arguments to pass to `cls` constructor.

    For example, the code for a custom handler for all active accounts
    using web or ios, could look like::

        def active_web_ios(key, cls, cls_args):
            return cls("active", *cls_args) & (
                cls("web", *cls_args) | cls("ios", *cls_args)
            )


        set_custom_handler("active_web_ios", active_web_ios)

    And then use something like::

        bitmapist_cohort.render_html_form(
            selections1=[
                ...,
                ('Active on web or iOS', 'active_web_ios')
            ],
            ...
        )
    """
    CUSTOM_HANDLERS[event_name] = callback


# --- Private


def _dispatch(
    key: str, cls: type[GenericPeriodEvents], cls_args: tuple[Any, ...]
) -> _Events:
    if key in CUSTOM_HANDLERS:
        return CUSTOM_HANDLERS[key](key, cls, cls_args)
    return cls(key, *cls_args)


def _day_events_fn(key: str, date: date, system: System) -> _Events:
    cls = DayEvents
    cls_args = (date.year, date.month, date.day, system)
    return _dispatch(key, cls, cls_args)


def _weeks_events_fn(key: str, date: date, system: System) -> _Events:
    cls = WeekEvents
    iso_year, iso_week, _ = date.isocalendar()
    cls_args = (iso_year, iso_week, system)
    return _dispatch(key, cls, cls_args)


def _month_events_fn(key: str, date: date, system: System) -> _Events:
    cls = MonthEvents
    cls_args = (date.year, date.month, system)
    return _dispatch(key, cls, cls_args)


def _year_events_fn(key: str, date: date, system: System) -> _Events:
    cls = YearEvents
    cls_args = (date.year, system)
    return _dispatch(key, cls, cls_args)


_EVENTS_FNS: dict[str, _EventsFn] = {
    "days": _day_events_fn,
    "weeks": _weeks_events_fn,
    "months": _month_events_fn,
    "years": _year_events_fn,
}


_LOOKUP: TemplateLookup | None = None


def get_lookup() -> TemplateLookup:
    global _LOOKUP

    if not _LOOKUP:
        file_path = path.dirname(path.abspath(__file__))
        _LOOKUP = TemplateLookup(
            directories=[path.join(file_path, "tmpl")], encoding_errors="replace"
        )

    return _LOOKUP


__all__ = [
    "get_dates_data",
    "get_funnel_data",
    "render_html_data",
    "render_html_form",
    "render_html_funnel",
]
