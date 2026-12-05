import json
import random
import re
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Any
from uuid import UUID, uuid4

import pytest

import bitmapist.cohort
from bitmapist import (
    BitOpOr,
    DayEvents,
    WeekEvents,
    get_redis,
    mark_event,
)
from bitmapist.cohort import (
    EventNames,
    TimeGroup,
    _chart_data,
    _compare,
    _complete_periods,
    _script_json,
    _weeks_events_fn,
    get_dates_data,
    get_funnel_data,
    render_csv_data,
    render_html_data,
    render_html_form,
    render_html_funnel,
)


@pytest.fixture
def events() -> None:
    today = datetime.now(tz=UTC)
    tomorrow = today + timedelta(days=1)

    mark_event("signup", 111, now=today)
    mark_event("active", 111, now=today)
    mark_event("active", 111, now=tomorrow)

    mark_event("signup", 222, now=today)
    mark_event("active", 222, now=today)

    mark_event("task1", 111, now=today)
    mark_event("task1", 111, now=tomorrow)
    mark_event("task2", 111, now=today)
    mark_event("task2", 111, now=tomorrow)
    mark_event("task1", 222, now=today)
    mark_event("task1", 222, now=tomorrow)
    mark_event("task2", 222, now=today)
    mark_event("task2", 222, now=tomorrow)


@pytest.mark.parametrize(
    ("select1", "select1b", "select2", "select2b", "expected"),
    [
        # Basic tests without select1b/select2b
        ("active", None, "active", None, [2, 100, 50]),
        ("active", None, "unknown", None, [2, "", ""]),
        ("unknown", None, "active", None, [0, "", ""]),
        # Tests with select1b (AND conditions for select1)
        ("signup", "active", "active", None, [2, 100, 50]),
        # Tests with both select1b and select2b
        ("task1", "task2", "task2", "task1", [2, 100, 100]),
        # When select1 has no events but select1b has events, result should be 0
        ("unknown", "active", "active", None, [0, "", ""]),
        # When select1 has events but select2 AND select2b results in 0
        ("active", None, "unknown", "active", [2, "", ""]),
        # When select1 has events but select1b has no events (no overlap)
        ("active", "unknown", "active", None, [0, "", ""]),
        # When select2 has events but select2b has no events (no overlap)
        ("active", None, "active", "unknown", [2, "", ""]),
    ],
)
def test_cohort(
    select1: str,
    select1b: str | None,
    select2: str,
    select2b: str | None,
    expected: list[Any],
    events: None,
) -> None:
    r = get_dates_data(
        select1=select1,
        select1b=select1b,
        select2=select2,
        select2b=select2b,
        time_group="days",
        as_percent=True,
        num_results=1,
        num_of_rows=1,
    )
    assert r[0][1:] == expected


def test_weeks_events_fn_iso_year_boundary() -> None:
    """Test that _weeks_events_fn uses ISO year, not calendar year.

    At year boundaries, a date's calendar year can differ from its ISO year.
    For example, Dec 30, 2024 is in ISO week 1 of 2025.
    """
    # Dec 30, 2024 is a Monday in ISO week 1 of 2025
    dec_30_2024 = date(2024, 12, 30)
    iso_year, iso_week, _ = dec_30_2024.isocalendar()
    assert iso_year == 2025  # Verify our test date assumption
    assert iso_week == 1

    event = _weeks_events_fn("test_event", dec_30_2024, "default")
    assert isinstance(event, WeekEvents)
    # Should use ISO year (2025), not calendar year (2024)
    assert event.year == 2025
    assert event.week == 1

    # Jan 1, 2025 is also in ISO week 1 of 2025
    jan_1_2025 = date(2025, 1, 1)
    event2 = _weeks_events_fn("test_event", jan_1_2025, "default")
    assert isinstance(event2, WeekEvents)
    assert event2.year == 2025
    assert event2.week == 1

    # Both dates should produce the same week event
    assert event.redis_key == event2.redis_key


def test_render_html_form_inlines_vendored_assets() -> None:
    """The vendored Tom Select library ships in the package and is inlined.

    Guards against a silent packaging/integration regression: if the vendored
    assets are dropped from the wheel, the on-disk path resolution breaks, or
    the template variables stop lining up, this fails instead of the public
    API raising at call time.
    """
    html = render_html_form(action_url="/", selections1=[("Active", "active")])
    assert "Tom Select v2.3.1" in html  # vendored library JS inlined
    assert "cohort-event-select" in html  # event selects tagged for enhancement
    assert "new TomSelect" in html  # initializer present


def test_render_html_form_can_suppress_assets() -> None:
    """include_assets=False omits the bundled library so it isn't shipped twice.

    Lets a caller rendering more than one cohort form on a page (or a host that
    already loads Tom Select) avoid duplicating the library, while the form and
    its initializer are still emitted.
    """
    html = render_html_form(
        action_url="/",
        selections1=[("Active", "active")],
        include_assets=False,
    )
    assert "Tom Select v2.3.1" not in html  # library not re-emitted
    assert "cohort-event-select" in html  # form still rendered
    assert "new TomSelect" in html  # initializer still present (uses page-level lib)


def _select(html: str, name: str) -> str:
    """The markup of one <select> in a rendered form."""
    start = html.index(f'<select name="{name}"')
    return html[start : html.index("</select>", start)]


def test_render_html_form_groups_options() -> None:
    """Separators become <optgroup>s; a '--- Title' starts a named section.

    Options before the first separator stay outside any group, a bare '---'
    starts an untitled group inside the current section, and empty groups are
    dropped.
    """
    html = render_html_form(
        action_url="/",
        selections1=[
            ("Active", "active"),
            "--- Billing",
            ("Upgraded", "billing:upgraded"),
            "---",
            "---",
            ("Deleted", "user:deleted"),
            "---",
        ],
    )
    select1 = _select(html, "select1")
    assert select1.count("<optgroup") == 2
    assert select1.index('value="active"') < select1.index('<optgroup label="Billing">')
    assert select1.index('<optgroup label="Billing">') < select1.index(
        'value="billing:upgraded"'
    )
    assert 'value="billing:upgraded" data-group="Billing"' in select1
    assert select1.index('<optgroup label="">') < select1.index('value="user:deleted"')
    # A divider doesn't leave the section: searching "Billing" still finds it.
    assert 'value="user:deleted" data-group="Billing"' in select1
    assert 'value="active" data-group=""' in select1


def test_render_html_form_divider_right_after_a_title_keeps_the_title() -> None:
    html = render_html_form(
        action_url="/",
        selections1=["--- Billing", "---", ("Upgraded", "billing:upgraded")],
    )
    select1 = _select(html, "select1")
    assert '<optgroup label="Billing">' in select1
    assert '<optgroup label="">' not in select1


def test_render_html_form_extras_stay_out_of_the_last_section() -> None:
    html = render_html_form(
        action_url="/",
        selections1=["--- Billing", ("Upgraded", "billing:upgraded")],
        selections1b=[("In US", "country:US")],
        select1b="country:US",
    )
    select1 = _select(html, "select1")
    assert 'value="country:US" data-group="" selected="selected"' in select1


def test_render_html_form_escapes_labels_values_and_titles() -> None:
    """Callers pass raw strings; the form escapes them and still selects by raw key."""
    html = render_html_form(
        action_url="/cohort?a=1&b=<2>",
        selections1=["--- R&D", ("Tom & <Jerry>", 'a&"b')],
        select1='a&"b',
    )
    assert 'action="/cohort?a=1&amp;b=&lt;2&gt;"' in html
    assert '<optgroup label="R&amp;D">' in html
    assert ">Tom &amp; &lt;Jerry&gt;</option>" in html
    assert "<Jerry>" not in html
    assert 'value="a&amp;&#34;b" data-group="R&amp;D" selected="selected"' in _select(
        html, "select1"
    )


def test_render_html_form_rejects_unknown_entries() -> None:
    with pytest.raises(ValueError, match="'---' separators"):
        render_html_form(action_url="/", selections1=[("Active", "active"), "oops"])


def _first_row(
    select1: EventNames,
    select2: EventNames,
    select1b: EventNames = None,
    select2b: EventNames = None,
) -> list[Any]:
    rows = get_dates_data(
        select1,
        select2,
        select1b,
        select2b,
        time_group="days",
        as_percent=True,
        num_results=1,
        num_of_rows=1,
    )
    return rows[0][1:]


def test_cohort_ands_any_number_of_events(events: None) -> None:
    """Each side ANDs every event it's given, and select1b/select2b still join in."""
    assert _first_row(
        select1=["signup", "task1", "task2"], select2=["active", "task1"]
    ) == [2, 100, 50]
    # 222 didn't come back tomorrow, so "active AND task2" tomorrow is only 111.
    assert _first_row(
        select1=["signup"], select1b="task1", select2="task2", select2b="active"
    ) == [2, 100, 50]
    # Blanks and repeats are ignored, so the old single-value calls still work.
    assert _first_row(
        select1=["active", "", "active"], select1b="", select2="active"
    ) == [2, 100, 50]


def test_cohort_needs_an_event_on_each_side() -> None:
    with pytest.raises(ValueError, match="at least one event"):
        get_dates_data(select1=[], select2="active")
    with pytest.raises(ValueError, match="at least one event"):
        get_dates_data(select1="active", select2=[""])


def test_render_html_form_labels_each_picker_uniquely() -> None:
    """Each picker has its own <label for>, even with two forms on a page."""
    first, second = (
        render_html_form(action_url="/", selections1=[("Active", "active")])
        for _ in range(2)
    )
    for html in (first, second):
        ids = []
        for name in ("select1", "select2"):
            select = _select(html, name)
            ids.append(select.split('id="', 1)[1].split('"', 1)[0])
            assert f'<label class="cohort_lead" for="{ids[-1]}">' in html
        assert ids[0] != ids[1]
    assert _select(first, "select1") != _select(second, "select1")


def test_cohort_third_event_narrows_each_side() -> None:
    """Every event on a side counts, not just the first two."""
    today = datetime.now(tz=UTC)
    tomorrow = today + timedelta(days=1)
    for uid in (1, 2, 3):
        mark_event("signup", uid, now=today)
        mark_event("a", uid, now=today)
    for uid in (1, 2):
        mark_event("b", uid, now=today)
        mark_event("x", uid, now=tomorrow)
        mark_event("y", uid, now=tomorrow)
    mark_event("z", 1, now=tomorrow)

    # The cohort is {1, 2} (3 never did b); only 1 did x, y and z tomorrow.
    assert _first_row(select1=["signup", "a", "b"], select2=["x", "y", "z"]) == [
        2,
        "",
        50.0,
    ]


def test_render_html_form_rejects_unknown_entries_in_extra_selections() -> None:
    with pytest.raises(ValueError, match="'---' separators"):
        render_html_form(
            action_url="/",
            selections1=[("Active", "active")],
            selections1b=[("Active", "active"), "oops"],
        )


def test_render_html_form_uses_one_multi_select_per_side() -> None:
    """Both sides are multi-selects; old select1b/select2b values land in them."""
    html = render_html_form(
        action_url="/",
        selections1=[("Signed up", "signup"), ("Active", "active")],
        selections1b=[
            ("Active", "active"),
            ("In US", "country:US"),
            ("USA", "country:US"),
        ],
        select1=["signup"],
        select1b="country:US",
        select2="active",
    )
    assert 'name="select1b"' not in html
    assert 'name="select2b"' not in html

    select1 = _select(html, "select1")
    assert 'multiple="multiple"' in select1
    assert 'required="required"' in select1  # an empty side can't be submitted
    assert select1.count('value="active"') == 1  # offered once, not per list
    assert select1.count('value="country:US"') == 1  # even when repeated in extras
    assert '<option value="signup" data-group="" selected="selected">' in select1
    assert 'value="country:US" data-group="" selected="selected"' in select1
    assert 'value="active" data-group="" >' in select1

    # selections2 defaults to selections1, without the first side's extras.
    select2 = _select(html, "select2")
    assert "country:US" not in select2
    assert 'value="active" data-group="" selected="selected"' in select2

    # The second side merges its own extras and old select2b links the same way.
    html = render_html_form(
        action_url="/",
        selections1=[("Active", "active"), "---", ("Paid", "paid")],
        selections2b=[("In US", "country:US")],
        select1="active",
        select2="active",
        select2b="country:US",
    )
    select2 = _select(html, "select2")
    assert select2.count('<optgroup label="">') == 2  # "---" and the extras each
    assert 'value="country:US" data-group="" selected="selected"' in select2


NOW = datetime(2026, 11, 25, 9, 30, tzinfo=UTC)  # a Wednesday


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("start", "time_group", "expected"),
    [
        # Yesterday's cohort: its own day is over, today (day 1) is still running.
        (_utc(2026, 11, 24), "days", 1),
        (_utc(2026, 11, 25), "days", 0),
        (_utc(2026, 11, 1), "days", 5),  # all 5 periods ended before today
        # Any weekday in the ISO week of Nov 9: weeks of Nov 9 and Nov 16 are over.
        (_utc(2026, 11, 12), "weeks", 2),
        (_utc(2026, 11, 23), "weeks", 0),
        (_utc(2026, 9, 1), "months", 2),  # September and October
        (_utc(2026, 1, 1), "years", 0),
    ],
)
def test_complete_periods(start: datetime, time_group: str, expected: int) -> None:
    assert _complete_periods(start, time_group, 5, NOW) == expected


def test_chart_data_averages_only_completed_values() -> None:
    """The chart average skips gaps and periods that are still running.

    Today's partial numbers would draw a drop that isn't real; the table's
    average row leaves them out the same way.
    """
    dates_data = [
        [_utc(2026, 11, 22), 10, 100.0, 40.0, 20.0],
        [_utc(2026, 11, 23), 20, 100.0, "", 30.0],  # day 2 (Nov 25) is today
        [_utc(2026, 11, 24), 5, 100.0, 60.0, ""],  # day 1 (Nov 25) is today
        [_utc(2026, 11, 25), 0, "", "", ""],
    ]
    data = _chart_data(dates_data, True, "days", num_of_rows=2, now=NOW)

    assert data["unit"] == "Day"
    assert data["percent"] is True
    assert [row["complete"] for row in data["rows"]] == [3, 2, 1, 0]
    assert data["rows"][1]["values"] == [100.0, None, 30.0]
    assert data["rows"][1]["label"] == "23 Nov 2026"
    assert data["average"] == [100.0, 40.0, 20.0]


def test_render_html_data_embeds_chart_data_safely() -> None:
    dates_data = [[_utc(2026, 11, 2), 3, 100.0, 50.0]]
    html = render_html_data(dates_data, time_group="weeks", num_of_rows=1)

    start = html.index('class="cohort_chart_data">') + len('class="cohort_chart_data">')
    payload = html[start : html.index("</script>", start)]
    assert "<" not in payload
    data = json.loads(payload)
    assert data["rows"][0]["label"] == "Week of 02 Nov 2026"
    assert data["rows"][0]["values"] == [100.0, 50.0]
    # The CSV link adds export_csv=1 to the current query, whatever its shape.
    assert "u.searchParams.set('export_csv', '1')" in html
    assert "location.href + '&export_csv=1'" not in html


@pytest.mark.parametrize(
    ("start", "time_group", "now", "expected"),
    [
        # Dec 30, 2024 is in ISO week 1 of 2025, which is still running on Jan 1.
        (_utc(2024, 12, 30), "weeks", _utc(2025, 1, 1), 0),
        (_utc(2024, 12, 23), "weeks", _utc(2025, 1, 1), 1),
        # A month ends at UTC midnight: October is done the moment November starts.
        (_utc(2026, 10, 1), "months", _utc(2026, 10, 31, 23, 59), 0),
        (_utc(2026, 10, 1), "months", _utc(2026, 11, 1), 1),
    ],
)
def test_complete_periods_at_rollovers(
    start: datetime, time_group: str, now: datetime, expected: int
) -> None:
    assert _complete_periods(start, time_group, 3, now) == expected


def _row(
    short: str, size: int, value: float | None, complete: int = 2
) -> dict[str, Any]:
    return {
        "short": short,
        "size": size,
        "values": [100.0, value],
        "complete": complete,
    }


def test_compare_uses_the_newest_finished_cohorts() -> None:
    """Newest `window` cohorts that finished the period vs the `window` before."""
    rows = [
        _row("w1", 1000, 30.0),
        _row("w2", 1000, 30.0),
        _row("w3", 1000, 40.0),
        _row("w4", 1000, 42.0),
        _row("w5", 1000, 99.0, complete=1),  # hasn't finished period 1 yet
    ]
    result = _compare(rows, 1, window=2, as_percent=True)
    assert result["previous"] == {"from": "w1", "to": "w2", "mean": 30.0}
    assert result["recent"] == {"from": "w3", "to": "w4", "mean": 41.0}
    assert result["delta"] == pytest.approx(11.0)
    assert result["noise"] is False

    # The same change on cohorts of 10 people is within noise.
    small = [dict(row, size=10) for row in rows]
    assert _compare(small, 1, window=2, as_percent=True)["noise"] is True


def test_compare_explains_when_it_cannot_compare() -> None:
    rows = [_row("w1", 100, 30.0), _row("w2", 100, 31.0), _row("w3", 100, 32.0)]
    assert _compare(rows, 1, window=2, as_percent=True)["note"] == (
        "Needs 4 finished cohorts, has 3"
    )

    rows.append(_row("w4", 100, None))
    result = _compare(rows, 1, window=2, as_percent=True)
    assert result["delta"] is None
    assert result["note"] == "Some cohorts have no data for this period"


@pytest.fixture
def frozen_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Pin the clock the charts use, so "today" can't roll over mid-test."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
            return NOW

    monkeypatch.setattr(bitmapist.cohort, "datetime", Frozen)
    return NOW


def test_render_html_data_leaves_periods_in_progress_out_of_the_average(
    frozen_now: datetime,
) -> None:
    now = frozen_now
    dates_data = [
        [now - timedelta(days=3), 10, 100.0, 40.0, 40.0],
        [now - timedelta(days=1), 10, 100.0, 10.0, ""],  # day 1 is today
    ]
    html = render_html_data(dates_data, num_of_rows=2)
    averages = [
        cell.split("<", 1)[0].strip() for cell in html.split('<td class="avg_row">')[2:]
    ]
    assert averages == ["100.0%", "40.0%", "40.0%"]
    assert html.count('class="in_progress"') == 1


def test_render_html_data_labels_iso_weeks_by_monday() -> None:
    # Sunday Nov 8, 2026 belongs to ISO week 45, which starts on Monday Nov 2.
    html = render_html_data(
        [[_utc(2026, 11, 8), 1, 100.0]], time_group="weeks", num_of_rows=0
    )
    assert "Week 45, 02 Nov" in html


def test_compare_noise_accounts_for_tiny_cohorts() -> None:
    """One person in a one-person cohort can swing an equal-weight mean a lot.

    Six 1,000-person cohorts at 50% plus one cohort of one: that one person
    returning or not moves the 7-cohort mean by 14.3 pp, which is noise.
    """
    big = [_row(f"d{i}", 1000, 50.0) for i in range(6)]
    previous = [*big, _row("p", 1, 0.0)]
    recent = [*big, _row("r", 1, 100.0)]
    result = _compare(previous + recent, 1, window=7, as_percent=True)
    assert result["delta"] == pytest.approx(100 / 7)
    assert result["noise"] is True


@pytest.mark.parametrize("value", [0.0, 100.0])
def test_compare_identical_extreme_windows_are_not_a_change(value: float) -> None:
    rows = [_row(f"w{i}", 50, value) for i in range(4)]
    result = _compare(rows, 1, window=2, as_percent=True)
    assert result["delta"] == 0
    assert result["noise"] is True


def test_compare_with_one_cohort_per_side() -> None:
    """Yearly views compare one cohort against the one before."""
    rows = [_row("2025", 500, 30.0), _row("2026", 500, 40.0)]
    result = _compare(rows, 1, window=1, as_percent=True)
    assert (result["previous"]["mean"], result["recent"]["mean"]) == (30.0, 40.0)
    assert result["noise"] is False


def test_chart_data_spread_and_key_periods() -> None:
    rows: list[list[Any]] = [
        [_utc(2026, 11, d), 10, 100.0, v]
        for d, v in zip(range(1, 6), [10, 20, 30, 40, None], strict=False)
    ]
    rows[-1][3] = ""  # a gap is not a value
    data = _chart_data(iter(rows), True, "days", num_of_rows=1, now=NOW)
    assert data["spread"][1] == [17.5, 32.5]  # quartiles of 10, 20, 30, 40
    assert data["spread"][0] == [100.0, 100.0]
    assert data["key_periods"] == [1]  # day 7 isn't shown with one follow-up period

    few = _chart_data(rows[:3], True, "days", num_of_rows=0, now=NOW)
    assert few["spread"] == [None]  # fewer than 4 cohorts: no quartiles
    assert few["key_periods"] == [0]


def test_script_json_cannot_close_its_script_tag() -> None:
    payload = _script_json({"label": "</script><b>x</b>"})
    assert "<" not in payload
    assert json.loads(payload) == {"label": "</script><b>x</b>"}


def test_render_html_data_reads_one_shot_iterables() -> None:
    rows = [[_utc(2026, 11, 2), 3, 100.0, 50.0]]
    html = render_html_data(iter(rows), time_group="weeks", num_of_rows=1)
    assert "Week 45, 02 Nov" in html  # the table still has the row


def test_render_html_data_leaves_unmeasured_averages_blank(
    frozen_now: datetime,
) -> None:
    now = frozen_now
    html = render_html_data([[now - timedelta(days=1), 10, 100.0, 10.0]], num_of_rows=1)
    averages = [
        cell.split("<", 1)[0].strip() for cell in html.split('<td class="avg_row">')[2:]
    ]
    assert averages == ["100.0%", ""]  # day 1 is today: nothing measured yet


def test_csv_labels_iso_weeks_like_the_table() -> None:
    # Jan 1, 2025 is in ISO week 1 of 2025, which starts on Monday Dec 30, 2024.
    rows = [[_utc(2025, 1, 1), 1, 100.0]]
    csv = render_csv_data(rows, time_group="weeks", num_of_rows=0)
    assert csv.splitlines()[0] == "Date,Total,0"
    assert csv.splitlines()[1].startswith("Week 1 30 Dec,")
    assert "Week 1, 30 Dec" in render_html_data(rows, time_group="weeks", num_of_rows=0)


def _day(day: int) -> datetime:
    return datetime(2026, 11, day, 12, tzinfo=UTC)


def _funnel_counts(steps: list[str], **options: Any) -> list[int]:
    data = get_funnel_data(steps, **options)
    return [step["count"] for step in data["steps"]]


def test_funnel_counts_each_person_once_within_one_entry_window() -> None:
    # 1 entered twice: on the 2nd it did B but not C, on the 10th C but not B.
    for day, event in [(2, "a"), (3, "b"), (10, "a"), (11, "c")]:
        mark_event(event, 1, now=_day(day))
    # 2 did every step on the day it entered, in reverse order.
    for event in ["c", "b", "a"]:
        mark_event(event, 2, now=_day(5))
    # 3 did B before entering, which the window doesn't reach back to.
    mark_event("b", 3, now=_day(4))
    mark_event("a", 3, now=_day(6))

    counts = _funnel_counts(
        ["a", "b", "c"],
        time_group="days",
        num_results=14,
        window=1,
        start_date="2026-11-01",
        now=_day(30),
    )
    assert counts == [3, 2, 1]
    assert get_redis().keys("trackist_bitop_*") == []


def test_funnel_leaves_out_entry_periods_whose_window_is_open() -> None:
    mark_event("a", 1, now=_day(12))
    mark_event("a", 2, now=_day(13))  # its 1-day window ends on the 14th, today

    data = get_funnel_data(
        ["a", "b"],
        time_group="days",
        num_results=14,
        window=1,
        start_date="2026-11-01",
        now=_day(14),
    )
    assert data["counted"] == {"count": 12, "first": "2026-11-01", "last": "2026-11-12"}
    assert data["periods"] == 14
    assert [step["count"] for step in data["steps"]] == [1, 0]


def test_funnel_weeks_start_on_monday() -> None:
    data = get_funnel_data(
        ["a", "b"],
        time_group="weeks",
        num_results=2,
        window=0,
        start_date="2026-11-05",  # a Thursday
        now=_day(30),
    )
    assert data["counted"]["first"] == "2026-11-02"
    assert data["counted"]["last"] == "2026-11-09"


def test_funnel_without_start_date_counts_the_newest_closed_periods() -> None:
    # Today is the 30th: with a 2-day window, the 27th is the newest entry day
    # whose window (27th–29th) has ended.
    mark_event("a", 1, now=_day(27))
    mark_event("b", 1, now=_day(29))
    mark_event("a", 2, now=_day(28))  # its window is still open
    data = get_funnel_data(["a", "b"], num_results=3, window=2, now=_day(30))
    assert data["counted"] == {"count": 3, "first": "2026-11-25", "last": "2026-11-27"}
    assert [step["count"] for step in data["steps"]] == [1, 1]


def test_funnel_same_period_window_ignores_the_next_period() -> None:
    mark_event("a", 1, now=_day(2))
    mark_event("b", 1, now=_day(3))
    counts = _funnel_counts(
        ["a", "b"], num_results=1, window=0, start_date="2026-11-02", now=_day(30)
    )
    assert counts == [1, 0]


def test_funnel_years_and_months() -> None:
    mark_event("a", 1, now=datetime(2024, 3, 1, tzinfo=UTC))
    mark_event("b", 1, now=datetime(2025, 7, 1, tzinfo=UTC))
    now = datetime(2026, 11, 30, tzinfo=UTC)
    years = get_funnel_data(
        ["a", "b"], "years", num_results=2, window=1, start_date="2024-06-01", now=now
    )
    assert years["counted"]["first"] == "2024-01-01"
    assert [step["count"] for step in years["steps"]] == [1, 1]
    # By month, July 2025 is far outside March 2024's 3-month window.
    months = _funnel_counts(
        ["a", "b"],
        time_group="months",
        num_results=1,
        window=3,
        start_date="2024-03-15",
        now=now,
    )
    assert months == [1, 0]
    assert get_redis().keys("trackist_bitop_*") == []


def _year(year: int) -> datetime:
    return datetime(year, 6, 1, tzinfo=UTC)


def test_funnel_by_year_across_entry_years() -> None:
    # Nobody enters in 2025, so 2024's own step-1 bitmap, let go by the cache,
    # must live on as the running union until 2026 adds to it.
    mark_event("a", 1, now=_year(2024))
    mark_event("b", 1, now=_year(2024))
    mark_event("a", 2, now=_year(2026))
    counts = _funnel_counts(
        ["a", "b"],
        time_group="years",
        num_results=3,
        window=0,
        start_date="2024-01-01",
        now=_year(2027),
    )
    assert counts == [2, 1]
    # Both entry windows reach 2024's own B bitmap: the second must find it whole.
    mark_event("c", 3, now=_year(2023))
    mark_event("c", 4, now=_year(2024))
    mark_event("d", 4, now=_year(2024))
    counts = _funnel_counts(
        ["c", "d"],
        time_group="years",
        num_results=2,
        window=1,
        start_date="2023-01-01",
        now=_year(2026),
    )
    assert counts == [2, 1]
    assert get_redis().keys("trackist_bitop_*") == []


def test_funnel_compares_periods_in_utc() -> None:
    mark_event("a", 1, now=datetime(2025, 12, 31, 12, tzinfo=UTC))
    # 00:30 on Jan 1 in UTC+2 is still Dec 31 in UTC, so that day is open.
    plus_two = timezone(timedelta(hours=2))
    data = get_funnel_data(
        ["a", "b"],
        num_results=1,
        window=0,
        start_date="2025-12-31",
        now=datetime(2026, 1, 1, 0, 30, tzinfo=plus_two),
    )
    assert data["counted"]["count"] == 0


def test_funnel_leaves_the_callers_bitops_alone() -> None:
    mark_event("a", 1, now=_day(2))
    mark_event("b", 1, now=_day(2))
    callers = BitOpOr(DayEvents("a", 2026, 11, 2), DayEvents("b", 2026, 11, 2))
    get_funnel_data(
        ["a", "b"], num_results=1, window=0, start_date="2026-11-02", now=_day(30)
    )
    assert len(callers) == 1


def test_funnel_rejects_a_string_a_pipeline_and_a_future_start() -> None:
    with pytest.raises(TypeError):
        get_funnel_data("ab", now=_day(30))
    # Even when no window has closed yet, so the error doesn't wait for one.
    with pytest.raises(TypeError, match="pipeline"):
        get_funnel_data(
            ["a", "b"],
            system=get_redis().pipeline(),
            start_date="2026-11-30",
            now=_day(30),
        )
    # A later day in the current month is still in the future.
    with pytest.raises(ValueError, match="future"):
        get_funnel_data(
            ["a", "b"],
            "months",
            start_date="2026-11-28",
            now=datetime(2026, 11, 4, tzinfo=UTC),
        )


def test_funnel_reports_only_periods_that_have_started() -> None:
    data = get_funnel_data(
        ["a", "b"], num_results=12, window=0, start_date="2026-11-03", now=_day(4)
    )
    assert data["periods"] == 2  # the 3rd, closed, and the 4th, open
    assert data["counted"]["count"] == 1


def test_funnel_with_a_custom_handler_step(monkeypatch: pytest.MonkeyPatch) -> None:
    built = []
    ttls = []

    def web_or_ios(key: str, cls: Any, cls_args: tuple[Any, ...]) -> Any:
        built.append(cls_args)
        either = cls("web", *cls_args) | cls("ios", *cls_args)
        ttls.append(get_redis().ttl(either.redis_key))
        return either

    monkeypatch.setitem(bitmapist.cohort.CUSTOM_HANDLERS, "web_or_ios", web_or_ios)
    mark_event("a", 1, now=_day(2))
    mark_event("web", 1, now=_day(3))
    mark_event("a", 2, now=_day(2))
    mark_event("ios", 2, now=_day(2))
    mark_event("a", 3, now=_day(3))
    mark_event("ios", 3, now=_day(3))  # read again by the second entry window
    # The caller's own BitOp for the same key, under another name for the same Redis.
    callers = BitOpOr(
        get_redis(), DayEvents("web", 2026, 11, 3), DayEvents("ios", 2026, 11, 3)
    )

    counts = _funnel_counts(
        ["a", "web_or_ios"],
        num_results=2,
        window=1,
        start_date="2026-11-02",
        now=_day(30),
    )
    assert counts == [3, 3]
    # Both entry windows reach the 3rd; the handler builds it once.
    assert len(built) == len(set(built)) == 3
    # Its keys are its own, so each expires in case the cleanup never runs
    # (-2: an empty result writes no key).
    assert sorted(ttl > 0 for ttl in ttls) == [False, True, True]
    assert all(ttl == -2 or 0 < ttl <= 3600 for ttl in ttls)
    assert len(callers) == 2
    # Only the caller's BitOp is still registered, so a long-lived thread
    # doesn't collect the handler's keys.
    registered = bitmapist._bitop_keys()
    assert [key for keys in registered.values() for key in keys] == [callers.redis_key]
    assert get_redis().keys("trackist_bitop_*") == [callers.redis_key.encode()]


def test_funnel_custom_handler_keys_are_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def web_or_ios(key: str, cls: Any, cls_args: tuple[Any, ...]) -> Any:
        web, ios = cls("web", *cls_args), cls("ios", *cls_args)
        either = web | ios
        # Another request that built the same BitOp deletes it when it's done.
        get_redis().delete(f"trackist_bitop_OR_{web.redis_key}-{ios.redis_key}")
        return either

    monkeypatch.setitem(bitmapist.cohort.CUSTOM_HANDLERS, "web_or_ios", web_or_ios)
    mark_event("a", 1, now=_day(2))
    mark_event("web", 1, now=_day(2))
    counts = _funnel_counts(
        ["a", "web_or_ios"],
        num_results=1,
        window=0,
        start_date="2026-11-02",
        now=_day(30),
    )
    assert counts == [1, 1]
    assert get_redis().keys("trackist_bitop_*") == []


def test_funnel_custom_handler_that_raises_leaves_nothing_behind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(key: str, cls: Any, cls_args: tuple[Any, ...]) -> Any:
        cls("web", *cls_args) | cls("ios", *cls_args)
        raise RuntimeError("handler failed")

    monkeypatch.setitem(bitmapist.cohort.CUSTOM_HANDLERS, "broken", broken)
    mark_event("a", 1, now=_day(2))
    with pytest.raises(RuntimeError, match="handler failed"):
        get_funnel_data(
            ["a", "broken"],
            num_results=1,
            window=0,
            start_date="2026-11-02",
            now=_day(30),
        )
    assert get_redis().keys("trackist_bitop_*") == []
    assert not any(bitmapist._bitop_keys().values())


def test_funnel_custom_handler_cleans_up_its_own_database(
    backend_type: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if backend_type == "bitmapist-server":
        pytest.skip("bitmapist-server does not support multiple databases (db != 0)")

    def web_or_ios(key: str, cls: Any, cls_args: tuple[Any, ...]) -> Any:
        # `|` always runs on "default"; the system is the last of `cls_args`.
        system = cls_args[-1]
        return BitOpOr(system, cls(web, *cls_args), cls(ios, *cls_args))

    # Event and scratch names of this test's own, so cleanup can't touch
    # anything else in database 1, which the test fixtures don't check is empty.
    token = uuid4().hex
    monkeypatch.setattr(bitmapist.cohort, "uuid4", lambda: UUID(token))
    entry, web, ios = (f"{name}_{token}" for name in ("a", "web", "ios"))
    monkeypatch.setitem(bitmapist.cohort.CUSTOM_HANDLERS, "web_or_ios", web_or_ios)
    db1 = get_redis("db1")
    try:
        mark_event(entry, 1, now=_day(2), system="db1")
        mark_event(web, 1, now=_day(2), system="db1")
        counts = _funnel_counts(
            [entry, "web_or_ios"],
            system="db1",
            num_results=1,
            window=0,
            start_date="2026-11-02",
            now=_day(30),
        )
        assert counts == [1, 1]
        assert db1.keys(f"trackist_bitop_*{token}*") == []
    finally:
        mine = db1.keys(f"trackist_*{token}*")
        if mine:
            db1.delete(*mine)


def test_funnel_keeps_few_scratch_keys_and_expires_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live: list[list[int]] = []

    def any_web(key: str, cls: Any, cls_args: tuple[Any, ...]) -> Any:
        # Called mid-run, once per new period: what does the call hold now?
        cli = get_redis()
        keys = cli.keys("trackist_bitop_funnel_*")
        live.append([cli.ttl(key) for key in keys])
        if len(live) == 3:
            # Nearly expired: whatever the run keeps must get its expiry back.
            for name in keys:
                cli.expire(name, 60)
        return cls("web", *cls_args)

    monkeypatch.setitem(bitmapist.cohort.CUSTOM_HANDLERS, "any_web", any_web)
    for day in range(1, 25):
        for event in ["a", "b", "web"]:
            mark_event(event, day, now=_day(day))

    def peak(num_results: int) -> int:
        live.clear()
        counts = _funnel_counts(
            ["a", "b", "any_web"],
            num_results=num_results,
            window=1,
            start_date="2026-11-01",
            now=_day(30),
        )
        assert counts == [num_results] * 3
        return max(len(ttls) for ttls in live)

    # Entries free what they're done with, so a longer range holds no more.
    assert peak(4) == peak(16)
    assert all(0 < ttl <= 3600 for ttls in live for ttl in ttls)
    assert all(ttl > 60 for ttls in live[3:] for ttl in ttls)


@pytest.mark.parametrize(
    ("steps", "error"),
    [
        (["a"], "A funnel needs 2 to 8 steps, not 1."),
        ([f"e{i}" for i in range(9)], "A funnel needs 2 to 8 steps, not 9."),
        (["a", ""], "Choose an event for step 2."),
        (["a", "b", "a"], "Steps 1 and 3 both use a. Each step needs its own event."),
    ],
)
def test_funnel_rejects_too_few_too_many_or_repeated_steps(
    steps: list[str], error: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(error)):
        get_funnel_data(steps, now=_day(30))


@pytest.mark.parametrize(
    ("time_group", "window", "num_results"),
    [("days", 999_999, 1), ("months", 0, 99_999), ("years", 9_000, 1)],
)
def test_funnel_rejects_a_range_past_the_calendar(
    time_group: TimeGroup, window: int, num_results: int
) -> None:
    with pytest.raises(ValueError, match="past year 1 or 9999"):
        get_funnel_data(
            ["a", "b"], time_group, num_results=num_results, window=window, now=_day(30)
        )


def test_render_html_form_offers_the_funnel_only_when_the_host_does() -> None:
    selections = [("Signed up", "signup"), ("Active", "active")]
    plain = render_html_form("/", selections1=selections)
    assert 'class="cohort_modes"' not in plain
    assert "funnel_window" not in plain
    assert "Entry periods" not in plain

    html = render_html_form(
        "/",
        selections1=selections,
        select1="signup",
        mode="funnel",
        funnel=["active", "signup", "active"],
        funnel_selections=selections,
        funnel_window=0,
    )
    # Without the script, the page's mode still submits.
    assert '<input type="hidden" name="mode" value="funnel"' in html
    # Steps come back as submitted, the repeat too, so an error can point at it.
    steps = html.split('name="funnel"')[1:4]
    chosen = [
        re.search(r'value="([^"]+)" data-group="[^"]*" selected', step).group(1)  # type: ignore[union-attr]
        for step in steps
    ]
    assert chosen == ["active", "signup", "active"]
    # Only the shown mode's events are required; the other mode's stay picked
    # and enabled, so they submit and survive the run.
    cohort_side = _select(html, "select1")
    assert "required" not in cohort_side
    assert "disabled" not in cohort_side
    assert 'value="signup" data-group="" selected="selected"' in cohort_side
    assert 'required="required"' in steps[0]
    assert '<option value="0" selected="selected">Entry day only</option>' in html
    assert ">Entry day + 3 more</option>" in html


def test_render_html_form_shows_back_a_step_it_doesnt_offer() -> None:
    selections = [("Signed up", "signup")]
    html = render_html_form(
        "/",
        selections1=selections,
        mode="funnel",
        funnel=["signup", "gone<b>"],
        funnel_selections=selections,
        time_group="weeks",
        funnel_window=5,
    )
    step = html.split('name="funnel"')[2]
    assert (
        '<option value="gone&lt;b&gt;" selected="selected" data-unavailable="">'
        "gone&lt;b&gt; (not available)"
    ) in step
    # A window that isn't a preset comes back, in the unit of the periods.
    assert '<option value="5" selected="selected">Entry week + 5 more</option>' in html


def _funnel(steps: list[tuple[str, int]], **data: Any) -> dict[str, Any]:
    return {
        "time_group": "weeks",
        "window": 3,
        "periods": 12,
        "counted": {"count": 8, "first": "2026-09-14", "last": "2026-11-02"},
        "steps": [{"event": event, "count": count} for event, count in steps],
        **data,
    }


def test_render_html_funnel_shows_a_row_per_step() -> None:
    html = render_html_funnel(
        _funnel([("signup", 2000), ("task", 1500), ("pro", 3)]),
        [("Signed <up>", "signup"), ("Task added", "task")],
    )
    assert "Signed &lt;up&gt;<code>signup</code>" in html
    assert "<code>pro</code>" in html  # an event without a label shows its name
    assert "<strong>3</strong> of 2,000 entrants did all 3 steps" in html
    assert "(0.15%)" in html
    assert ">−500<" in html
    assert "% of previous" in html
    assert (
        "8 entry weeks · 14 Sep 2026 – 2 Nov 2026 · window: entry week + 3 more"
        " · 4 newer weeks left out (windows still open)"
    ) in html
    assert (
        "Each row counts unique people who did step 1 in an entry week and every"
        " step up to that row in that week or the next 3, in any order."
    ) in html

    two_steps = render_html_funnel(_funnel([("signup", 2000), ("task", 1500)]))
    assert "% of previous" not in two_steps  # the same as % of entrants


def test_render_html_funnel_words_one_entrant_and_one_left_out_period() -> None:
    html = render_html_funnel(
        _funnel(
            [("a", 1), ("b", 1)],
            window=0,
            periods=9,
            counted={"count": 8, "first": "2026-09-14", "last": "2026-11-02"},
        )
    )
    assert "<strong>1</strong> of 1 entrant did both steps" in html
    assert "1 newer week left out (window still open)" in html
    assert "every step up to that row in that same week, in any order." in html


def test_render_html_funnel_never_rounds_a_share_to_all_or_nothing() -> None:
    almost_all = render_html_funnel(_funnel([("a", 2000), ("b", 1999)]))
    assert "<strong>(&gt;99.9%)</strong>" in almost_all
    assert ">−1<" in almost_all
    almost_none = render_html_funnel(_funnel([("a", 1_000_000), ("b", 1)]))
    assert "<strong>(&lt;0.01%)</strong>" in almost_none
    nobody = render_html_funnel(_funnel([("a", 2000), ("b", 0)]))
    assert "<strong>(0%)</strong>" in nobody


def test_render_html_funnel_explains_an_empty_funnel() -> None:
    no_windows = _funnel(
        [("a", 0), ("b", 0)], counted={"count": 0, "first": None, "last": None}
    )
    assert (
        "No window in this range has closed yet. Pick an earlier start date or a"
        " shorter window."
    ) in render_html_funnel(no_windows)
    # There's no shorter window than the entry period alone.
    assert (
        "No entry week in this range has ended yet. Pick an earlier start date."
    ) in render_html_funnel({**no_windows, "window": 0})
    assert "Nobody did step 1 in these entry weeks." in render_html_funnel(
        _funnel([("a", 0), ("b", 0)])
    )
    one_week = {"count": 1, "first": "2026-11-02", "last": "2026-11-02"}
    assert "Nobody did step 1 in this entry week." in render_html_funnel(
        _funnel([("a", 0), ("b", 0)], counted=one_week)
    )


def test_render_html_funnel_takes_what_get_funnel_data_returns() -> None:
    mark_event("a", 1, now=_day(2))
    mark_event("b", 1, now=_day(3))
    mark_event("a", 2, now=_day(2))
    data = get_funnel_data(
        ["a", "b"], num_results=1, window=1, start_date="2026-11-02", now=_day(30)
    )
    html = render_html_funnel(data, [("Did A", "a")])
    assert "<strong>1</strong> of 2 entrants did both steps" in html
    assert "1 entry day · 2 Nov 2026 · window: entry day + 1 more" in html
    assert "in that day or the next, in any order." in html
    assert "Did A<code>a</code>" in html


@pytest.mark.parametrize("window", [0, 1, 3])
def test_funnel_matches_counting_each_person(window: int) -> None:
    rng = random.Random(window)
    events = ["a", "b", "c"]
    marks = {
        (person, event, day)
        for person in range(1, 13)
        for event in events
        for day in range(1, 15)
        if rng.random() < 0.15
    }
    for person, event, day in marks:
        mark_event(event, person, now=_day(day))

    entries = range(1, 9)  # the 1st to the 8th; every window ends before the 30th
    expected = [
        sum(
            any(
                (person, "a", entry) in marks
                and all(
                    any(
                        (person, event, day) in marks
                        for day in range(entry, entry + window + 1)
                    )
                    for event in events[1:k]
                )
                for entry in entries
            )
            for person in range(1, 13)
        )
        for k in range(1, len(events) + 1)
    ]
    counts = _funnel_counts(
        events, num_results=8, window=window, start_date="2026-11-01", now=_day(30)
    )
    assert counts == expected
    assert get_redis().keys("trackist_bitop_*") == []
