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
from datetime import UTC, date, datetime, timedelta
from os import path
from typing import Any, Literal
from uuid import uuid4

from dateutil.relativedelta import relativedelta
from mako.lookup import TemplateLookup

from bitmapist import (
    BitOpAnd,
    BitOperation,
    DayEvents,
    GenericPeriodEvents,
    MonthEvents,
    System,
    WeekEvents,
    YearEvents,
    delete_runtime_bitop_keys,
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

    """
    selections2 = selections2 or selections1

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


_LOOKUP: TemplateLookup | None = None


def get_lookup() -> TemplateLookup:
    global _LOOKUP

    if not _LOOKUP:
        file_path = path.dirname(path.abspath(__file__))
        _LOOKUP = TemplateLookup(
            directories=[path.join(file_path, "tmpl")], encoding_errors="replace"
        )

    return _LOOKUP


__all__ = ["get_dates_data", "render_html_data", "render_html_form"]
