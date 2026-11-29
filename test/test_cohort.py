from datetime import date, datetime, timedelta, timezone

import pytest

from bitmapist import mark_event
from bitmapist.cohort import _weeks_events_fn, get_dates_data, render_html_form


@pytest.fixture
def events():
    today = datetime.now(tz=timezone.utc)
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
def test_cohort(select1, select1b, select2, select2b, expected, events):
    r = get_dates_data(
        select1=select1,
        select1b=select1b,
        select2=select2,
        select2b=select2b,
        time_group="days",
        as_percent=1,
        num_results=1,
        num_of_rows=1,
    )
    assert r[0][1:] == expected


def test_weeks_events_fn_iso_year_boundary():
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
    # Should use ISO year (2025), not calendar year (2024)
    assert event.year == 2025
    assert event.week == 1

    # Jan 1, 2025 is also in ISO week 1 of 2025
    jan_1_2025 = date(2025, 1, 1)
    event2 = _weeks_events_fn("test_event", jan_1_2025, "default")
    assert event2.year == 2025
    assert event2.week == 1

    # Both dates should produce the same week event
    assert event.redis_key == event2.redis_key


def test_render_html_form_inlines_vendored_assets():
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


def test_render_html_form_can_suppress_assets():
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


def _select(html, name):
    """The markup of one <select> in a rendered form."""
    start = html.index(f'<select name="{name}"')
    return html[start : html.index("</select>", start)]


def test_render_html_form_groups_options():
    """Separators become <optgroup>s; a '--- Title' names the group.

    Options before the first separator stay outside any group, a bare '---'
    starts an untitled group, and empty groups are dropped.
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


def test_render_html_form_escapes_labels_values_and_titles():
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


def test_render_html_form_rejects_unknown_entries():
    with pytest.raises(ValueError, match="'---' separators"):
        render_html_form(action_url="/", selections1=[("Active", "active"), "oops"])


def _first_row(**selects):
    rows = get_dates_data(
        time_group="days", as_percent=1, num_results=1, num_of_rows=1, **selects
    )
    return rows[0][1:]


def test_cohort_ands_any_number_of_events(events):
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


def test_cohort_needs_an_event_on_each_side():
    with pytest.raises(ValueError, match="at least one event"):
        get_dates_data(select1=[], select2="active")
    with pytest.raises(ValueError, match="at least one event"):
        get_dates_data(select1="active", select2=[""])


def test_cohort_third_event_narrows_each_side():
    """Every event on a side counts, not just the first two."""
    today = datetime.now(tz=timezone.utc)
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


def test_render_html_form_rejects_unknown_entries_in_extra_selections():
    with pytest.raises(ValueError, match="'---' separators"):
        render_html_form(
            action_url="/",
            selections1=[("Active", "active")],
            selections1b=[("Active", "active"), "oops"],
        )


def test_render_html_form_uses_one_multi_select_per_side():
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
