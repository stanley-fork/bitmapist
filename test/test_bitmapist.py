import threading
from datetime import UTC, datetime, timedelta

import pytest

from bitmapist import (
    BitOpAnd,
    BitOpOr,
    DayEvents,
    HourEvents,
    MonthEvents,
    WeekEvents,
    YearEvents,
    _bitop_key_prefix,
    get_event_names,
    get_redis,
    mark_event,
    unmark_event,
)


def test_mark_with_diff_days() -> None:
    mark_event("active", 123, track_hourly=True)

    now = datetime.now(tz=UTC)

    # Month
    assert 123 in MonthEvents("active", now.year, now.month)
    assert 124 not in MonthEvents("active", now.year, now.month)

    # Week
    iso_year, iso_week, _ = now.isocalendar()
    assert 123 in WeekEvents("active", iso_year, iso_week)
    assert 124 not in WeekEvents("active", iso_year, iso_week)

    # Day
    assert 123 in DayEvents("active", now.year, now.month, now.day)
    assert 124 not in DayEvents("active", now.year, now.month, now.day)

    # Hour
    assert 123 in HourEvents("active", now.year, now.month, now.day, now.hour)
    assert 124 not in HourEvents("active", now.year, now.month, now.day, now.hour)
    assert 124 not in HourEvents("active", now.year, now.month, now.day, now.hour - 1)


def test_mark_unmark() -> None:
    now = datetime.now(tz=UTC)

    mark_event("active", 125)
    assert 125 in MonthEvents("active", now.year, now.month)

    unmark_event("active", 125)
    assert 125 not in MonthEvents("active", now.year, now.month)


def test_system_accepts_client_and_pipeline() -> None:
    now = datetime.now(tz=UTC)
    client = get_redis("default")

    mark_event("active", 1, system=client, now=now)
    assert 1 in DayEvents.from_date("active", now, system=client)

    # With a pipeline, the caller decides when the commands are sent.
    pipe = client.pipeline()
    mark_event("active", 2, system=pipe, now=now, use_pipeline=False)
    assert 2 not in DayEvents.from_date("active", now)
    pipe.execute()

    assert list(DayEvents.from_date("active", now)) == [1, 2]


def test_mark_counts() -> None:
    now = datetime.now(tz=UTC)

    assert MonthEvents("active", now.year, now.month).get_count() == 0

    mark_event("active", 123)
    mark_event("active", 23232)

    assert len(MonthEvents("active", now.year, now.month)) == 2


def test_mark_iter() -> None:
    now = datetime.now(tz=UTC)
    ev = MonthEvents("active", now.year, now.month)

    assert list(ev) == []

    mark_event("active", 5)
    mark_event("active", 55)
    mark_event("active", 555)
    mark_event("active", 5555)

    assert list(ev) == [5, 55, 555, 5555]


def test_different_dates() -> None:
    now = datetime.now(tz=UTC)
    yesterday = now - timedelta(days=1)

    mark_event("active", 123, now=now)
    mark_event("active", 23232, now=yesterday)

    assert DayEvents("active", now.year, now.month, now.day).get_count() == 1

    assert (
        DayEvents("active", yesterday.year, yesterday.month, yesterday.day).get_count()
        == 1
    )


def test_different_buckets() -> None:
    now = datetime.now(tz=UTC)

    mark_event("active", 123)
    mark_event("tasks:completed", 23232)

    assert MonthEvents("active", now.year, now.month).get_count() == 1
    assert MonthEvents("tasks:completed", now.year, now.month).get_count() == 1


def test_bit_operations() -> None:
    now = datetime.now(tz=UTC)
    last_month = now - timedelta(days=30)

    # 123 has been active for two months
    mark_event("active", 123, now=now)
    mark_event("active", 123, now=last_month)

    # 224 has only been active last_month
    mark_event("active", 224, now=last_month)

    # Assert basic premises
    assert MonthEvents("active", last_month.year, last_month.month).get_count() == 2
    assert MonthEvents("active", now.year, now.month).get_count() == 1

    # Try out with bit AND operation
    active_2_months = BitOpAnd(
        MonthEvents("active", last_month.year, last_month.month),
        MonthEvents("active", now.year, now.month),
    )
    assert active_2_months.get_count() == 1
    assert 123 in active_2_months
    assert 224 not in active_2_months
    active_2_months.delete()

    # Try out with bit OR operation
    assert (
        BitOpOr(
            MonthEvents("active", last_month.year, last_month.month),
            MonthEvents("active", now.year, now.month),
        ).get_count()
        == 2
    )

    # Try out with a different system
    active_2_months = BitOpAnd(
        "default_copy",
        MonthEvents("active", last_month.year, last_month.month),
        MonthEvents("active", now.year, now.month),
    )
    assert active_2_months.get_count() == 1
    assert active_2_months.system == "default_copy"
    active_2_months.delete()

    # Try nested operations
    active_2_months = BitOpAnd(
        BitOpAnd(
            MonthEvents("active", last_month.year, last_month.month),
            MonthEvents("active", now.year, now.month),
        ),
        MonthEvents("active", now.year, now.month),
    )

    assert 123 in active_2_months
    assert 224 not in active_2_months
    active_2_months.delete()


def test_bit_operations_complex() -> None:
    now = datetime.now(tz=UTC)
    tom = now + timedelta(days=1)

    mark_event("task1", 111, now=now)
    mark_event("task1", 111, now=tom)
    mark_event("task2", 111, now=now)
    mark_event("task2", 111, now=tom)
    mark_event("task1", 222, now=now)
    mark_event("task1", 222, now=tom)
    mark_event("task2", 222, now=now)
    mark_event("task2", 222, now=tom)

    now_events = BitOpAnd(
        DayEvents("task1", now.year, now.month, now.day),
        DayEvents("task2", now.year, now.month, now.day),
    )

    tom_events = BitOpAnd(
        DayEvents("task1", tom.year, tom.month, tom.day),
        DayEvents("task2", tom.year, tom.month, tom.day),
    )

    both_events = BitOpAnd(now_events, tom_events)

    assert len(now_events) == len(tom_events)
    assert len(now_events) == len(both_events)


def test_bitop_key_sharing() -> None:
    today = datetime.now(tz=UTC)

    mark_event("task1", 111, now=today)
    mark_event("task2", 111, now=today)
    mark_event("task1", 222, now=today)
    mark_event("task2", 222, now=today)

    ev1_task1 = DayEvents("task1", today.year, today.month, today.day)
    ev1_task2 = DayEvents("task2", today.year, today.month, today.day)
    ev1_both = BitOpAnd(ev1_task1, ev1_task2)

    ev2_task1 = DayEvents("task1", today.year, today.month, today.day)
    ev2_task2 = DayEvents("task2", today.year, today.month, today.day)
    ev2_both = BitOpAnd(ev2_task1, ev2_task2)

    assert ev1_both.redis_key == ev2_both.redis_key
    assert len(ev1_both) == len(ev2_both) == 2
    ev1_both.delete()
    assert len(ev1_both) == len(ev2_both) == 0


def test_bitop_key_prefix_names_the_bitops_built_in_its_block() -> None:
    today = datetime.now(tz=UTC)
    mark_event("task1", 111, now=today)
    mark_event("task2", 111, now=today)
    task1 = DayEvents("task1", today.year, today.month, today.day)
    task2 = DayEvents("task2", today.year, today.month, today.day)

    shared = BitOpAnd(task1, task2)
    with _bitop_key_prefix("trackist_bitop_mine_"):
        mine = BitOpAnd(task1, task2)
        nested = BitOpOr(mine, task1)
    with _bitop_key_prefix("trackist_bitop_expiring_", ttl=60):
        expiring = BitOpAnd(task1, task2)
    after = BitOpAnd(task1, task2)

    cli = get_redis()
    assert cli.ttl(mine.redis_key) == cli.ttl(after.redis_key) == -1  # no expiry
    assert 0 < cli.ttl(expiring.redis_key) <= 60

    assert mine.redis_key.startswith("trackist_bitop_mine_AND_")
    assert nested.redis_key.startswith("trackist_bitop_mine_OR_trackist_bitop_mine_")
    assert after.redis_key == shared.redis_key  # shared names again after the block
    shared.delete()
    assert len(mine) == 1  # another request deleting the shared key can't touch it
    with pytest.raises(ValueError, match="trackist_bitop_"), _bitop_key_prefix("mine_"):
        pass


def test_bitop_key_prefix_restores_the_outer_one_and_stays_on_its_thread() -> None:
    today = datetime.now(tz=UTC)
    day = DayEvents("task1", today.year, today.month, today.day)
    other = DayEvents("task2", today.year, today.month, today.day)
    elsewhere: list[str] = []
    with _bitop_key_prefix("trackist_bitop_outer_"):
        with pytest.raises(RuntimeError), _bitop_key_prefix("trackist_bitop_inner_"):
            assert BitOpAnd(day, other).redis_key.startswith("trackist_bitop_inner_")
            raise RuntimeError
        assert BitOpAnd(day, other).redis_key.startswith("trackist_bitop_outer_")
        thread = threading.Thread(
            target=lambda: elsewhere.append(BitOpAnd(day, other).redis_key)
        )
        thread.start()
        thread.join()
    assert elsewhere[0].startswith("trackist_bitop_AND_")
    assert BitOpAnd(day, other).redis_key.startswith("trackist_bitop_AND_")


def test_events_marked() -> None:
    now = datetime.now(tz=UTC)

    assert MonthEvents("active", now.year, now.month).get_count() == 0
    assert MonthEvents("active", now.year, now.month).has_events_marked() is False

    mark_event("active", 123, now=now)

    assert MonthEvents("active", now.year, now.month).get_count() == 1
    assert MonthEvents("active", now.year, now.month).has_events_marked() is True


def test_get_event_names() -> None:
    event_names = {"foo", "bar", "baz", "spam", "egg"}
    for e in event_names:
        mark_event(e, 1)
    BitOpAnd(DayEvents("foo"), DayEvents("bar"))
    assert set(get_event_names(batch=2)) == event_names


def test_get_event_names_prefix() -> None:
    event_names = {"foo", "bar", "baz", "spam", "egg"}
    for e in event_names:
        mark_event(e, 1)
    BitOpAnd(DayEvents("foo"), DayEvents("bar"))
    assert set(get_event_names(prefix="b", batch=2)) == {"bar", "baz"}


def test_bit_operations_magic() -> None:
    mark_event("foo", 1)
    mark_event("foo", 2)
    mark_event("bar", 2)
    mark_event("bar", 3)
    foo = DayEvents("foo")
    bar = DayEvents("bar")
    assert list(foo & bar) == [2]
    assert list(foo | bar) == [1, 2, 3]
    assert list(foo ^ bar) == [1, 3]
    assert list(~foo & bar) == [3]


def test_year_events(backend_type: str) -> None:
    if backend_type == "bitmapist-server":
        pytest.skip("bitmapist-server does not support multiple databases (db != 0)")
    mark_event("foo", 1, system="db1")
    assert 1 in YearEvents("foo", system="db1")
