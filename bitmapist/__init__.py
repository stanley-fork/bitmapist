"""
bitmapist
~~~~~~~~~
Implements a powerful analytics library on top of Redis's support for bitmaps and bitmap operations.

This library makes it possible to implement real-time, highly scalable analytics that can answer following questions:

* Has user 123 been online today? This week? This month? This year?
* Has user 123 performed action "X"?
* How many users have been active have this month? This hour?
* How many unique users have performed action "X" this week?
* How many % of users that were active last week are still active?
* How many % of users that were active last month are still active this month?

This library is very easy to use and enables you to create your own reports easily.

Using Redis bitmaps you can store events for millions of users in a very little amount of memory (megabytes).
You should be careful about using huge ids (e.g. 2^32 or bigger) as this could require larger amounts of memory.

If you want to read more about bitmaps please read following:
* http://blog.getspool.com/2011/11/29/fast-easy-realtime-metrics-using-redis-bitmaps/
* http://redis.io/commands/setbit
* http://en.wikipedia.org/wiki/Bit_array
* http://www.slideshare.net/crashlytics/crashlytics-on-redis-analytics

Requires Redis 2.6+ and newest version of redis-py.

Examples
========

Setting things up::

    from datetime import datetime, timedelta
    from bitmapist import mark_event, MonthEvents

    now = datetime.now(tz=UTC)
    last_month = now - timedelta(days=30)

Mark user 123 as active::

    mark_event('active', 123)

Answer if user 123 has been active this month::

    assert 123 in MonthEvents('active', now.year, now.month)

How many users have been active this week?::

    iso_year, iso_week, _ = now.isocalendar()
    print len(WeekEvents('active', iso_year, iso_week))

Perform bit operations. Which users that have been active last month are still active this month?::

    active_2_months = BitOpAnd(
        MonthEvents('active', last_month.year, last_month.month),
        MonthEvents('active', now.year, now.month)
    )

Nest bit operations!::

    active_2_months = BitOpAnd(
        BitOpAnd(
            MonthEvents('active', last_month.year, last_month.month),
            MonthEvents('active', now.year, now.month)
        ),
        MonthEvents('active', now.year, now.month)
    )

As something new tracking hourly is disabled (to save memory!) To enable it as default do::

    import bitmapist
    bitmapist.TRACK_HOURLY = True

Additionally you can supply an extra argument to mark_event to bypass the default value::

    mark_event('active', 123, track_hourly=False)

:copyright: 2012 by Doist Ltd.
:developer: Amir Salihefendic ( http://amix.dk )
:license: BSD-3-Clause
"""

from __future__ import annotations

import abc
import calendar
import threading
from collections import defaultdict
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Protocol, Self, TypeVar, cast, overload

import redis
from redis.client import Redis

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import TypeAlias

    from redis.client import Pipeline

# What the `system` arguments accept: the name of a system registered with
# `setup_redis`, or a redis-py client to use as is. A pipeline is a client
# too (`Pipeline` subclasses `Redis`).
System: TypeAlias = str | Redis

_T = TypeVar("_T")


class HasRedisKey(Protocol):
    """What a bit operation can combine: any object naming a Redis key."""

    @property
    def redis_key(self) -> str: ...


local_thread = threading.local()

# --- Systems related

SYSTEMS = {"default": redis.StrictRedis(host="localhost", port=6379)}

# Should hourly be tracked as default?
# Note that this can have huge implications in amounts
# of memory that Redis uses (especially with huge integers)
TRACK_HOURLY = False

# Should unique events be tracked as default?
TRACK_UNIQUE = False


def setup_redis(name: str, host: str, port: int, **kw: Any) -> None:
    """
    Setup a redis system.

    :param :name The name of the system
    :param :host The host of the redis installation
    :param :port The port of the redis installation
    :param :**kw Any additional keyword arguments will be passed to `redis.StrictRedis`.

    Example::

        setup_redis("stats_redis", "localhost", 6380)

        mark_event("active", 1, system="stats_redis")
    """
    redis_client = kw.pop("redis_client", redis.StrictRedis)
    SYSTEMS[name] = redis_client(host=host, port=port, **kw)


def get_redis(system: System = "default") -> Redis | Pipeline:
    """
    Get a redis-py client instance with entry `system`.

    :param :system The name of the system, redis.StrictRedis or redis.Pipeline
        instance, extra systems can be setup via `setup_redis`
    """
    if isinstance(system, redis.StrictRedis):
        return system
    return SYSTEMS[system]


# --- Events marking and deleting


def mark_event(
    event_name: str,
    uuid: int,
    system: System = "default",
    now: datetime | None = None,
    track_hourly: bool | None = None,
    track_unique: bool | None = None,
    use_pipeline: bool = True,
) -> None:
    """
    Marks an event for hours, days, weeks and months.

    :param :event_name The name of the event, could be "active" or "new_signups"
    :param :uuid An unique id, typically user id. The id should not be huge,
        read Redis documentation why (bitmaps)
    :param :system The Redis system to use (string, Redis instance, or Pipeline
        instance).
    :param :now Which date should be used as a reference point, default is
        `datetime.now(tz=UTC)`
    :param :track_hourly Should hourly stats be tracked, defaults to
        bitmapist.TRACK_HOURLY
    :param :track_unique Should unique stats be tracked, defaults to
        bitmapist.TRACK_UNIQUE
    :param :use_pipeline Boolean flag indicating if the command should use
        pipelines or not. You may want to avoid using pipeline within the
        command if you provide the pipeline object in `system` argument and
        want to manage the pipe execution yourself.

    Examples::

        # Mark id 1 as active
        mark_event("active", 1)

        # Mark task completed for id 252
        mark_event("tasks:completed", 252)
    """
    _mark(
        event_name, uuid, system, now, track_hourly, track_unique, use_pipeline, value=1
    )


def unmark_event(
    event_name: str,
    uuid: int,
    system: System = "default",
    now: datetime | None = None,
    track_hourly: bool | None = None,
    track_unique: bool | None = None,
    use_pipeline: bool = True,
) -> None:
    _mark(
        event_name, uuid, system, now, track_hourly, track_unique, use_pipeline, value=0
    )


def _mark(
    event_name: str,
    uuid: int,
    system: System = "default",
    now: datetime | None = None,
    track_hourly: bool | None = None,
    track_unique: bool | None = None,
    use_pipeline: bool = True,
    value: int = 1,
) -> None:
    if track_hourly is None:
        track_hourly = TRACK_HOURLY
    if track_unique is None:
        track_unique = TRACK_UNIQUE
    if now is None:
        now = datetime.now(tz=UTC)

    obj_classes: list[
        type[MonthEvents]
        | type[WeekEvents]
        | type[DayEvents]
        | type[HourEvents]
        | type[UniqueEvents]
    ] = [
        MonthEvents,
        WeekEvents,
        DayEvents,
    ]
    if track_hourly:
        obj_classes.append(HourEvents)
    if track_unique:
        obj_classes.append(UniqueEvents)

    client = get_redis(system)
    if use_pipeline:
        client = client.pipeline()

    for obj_class in obj_classes:
        client.setbit(obj_class.from_date(event_name, now).redis_key, uuid, value)

    if use_pipeline:
        client.execute()  # type: ignore[attr-defined] # type dependent on conditional


def mark_unique(event_name: str, uuid: int, system: System = "default") -> None:
    """
    Mark unique event

    Unique event (aka "user flag") is an event which doesn't depend on date.
    Can be used for storing user properties, A/B testing, extra filtering, etc.

    :param :event_name The name of the event, could be "active" or "new_signups"
    :param :uuid An unique id, typically user id. The id should not be huge,
        read Redis documentation why (bitmaps)
    :param :system The Redis system to use (string, Redis instance, or Pipeline

    Examples::

        # Mark id 42 as premium
        mark_unique("premium", 42)
    """
    _mark_unique(event_name, uuid, system, value=1)


def unmark_unique(event_name: str, uuid: int, system: System = "default") -> None:
    """
    Unmark unique event

    Unique event (aka "user flag") is an event which doesn't depend on date.
    Can be used for storing user properties, A/B testing, extra filtering, etc.

    :param :event_name The name of the event, could be "active" or "new_signups"
    :param :uuid An unique id, typically user id. The id should not be huge,
        read Redis documentation why (bitmaps)
    :param :system The Redis system to use (string, Redis instance, or Pipeline

    Examples::

        # Mark id 42 as not premium anymore
        unmark_unique("premium", 42)
    """
    _mark_unique(event_name, uuid, system, value=0)


def _mark_unique(
    event_name: str, uuid: int, system: System = "default", value: int = 1
) -> None:
    get_redis(system).setbit(UniqueEvents(event_name).redis_key, uuid, value)


def get_event_names(
    system: System = "default", prefix: str = "", batch: int = 10000
) -> list[str]:
    """
    Return the list of all event names, with no particular order. Optional
    `prefix` value is used to filter only subset of keys
    """
    cli = get_redis(system)
    expr = f"trackist_{prefix}*"
    ret = set()
    for result in cli.scan_iter(match=expr, count=batch):
        result = result.decode()
        chunks = result.split("_")
        event_name = "_".join(chunks[1:-1])
        if not event_name.startswith("bitop_"):
            ret.add(event_name)
    return list(ret)


def delete_all_events(system: System = "default") -> None:
    """Delete all events from the database."""
    cli = get_redis(system)
    keys = cli.keys("trackist_*")
    if keys:
        cli.delete(*keys)


def delete_temporary_bitop_keys(system: System = "default") -> None:
    """Delete all temporary keys that are used when using bit operations."""
    cli = get_redis(system)
    keys = cli.keys("trackist_bitop_*")
    if keys:
        cli.delete(*keys)


def delete_runtime_bitop_keys() -> None:
    """Delete all BitOp keys that were created."""
    bitop_keys = _bitop_keys()
    for system in bitop_keys:
        if len(bitop_keys[system]) > 0:
            cli = get_redis(system)
            cli.delete(*bitop_keys[system])
    bitop_keys.clear()


# --- Events


class MixinIter:
    """
    Extends with an obj.get_uuids() returning the iterator of uuids in a key
    (unpacks the key)
    """

    system: System
    redis_key: str

    def get_uuids(self) -> Iterator[int]:
        cli = get_redis(self.system)
        val = cli.get(self.redis_key)
        if val is None:
            return

        val = bytes(val)

        for char_num, char in enumerate(val):
            # shortcut
            if char == 0:
                continue
            # find set bits, generate smth like [1, 0, ...]
            bits = [(char >> i) & 1 for i in range(7, -1, -1)]
            # list of positions with ones
            set_bits = [pos for pos, val in enumerate(bits) if val]
            # yield everything we need
            for bit in set_bits:
                yield char_num * 8 + bit

    def __iter__(self) -> Iterator[int]:
        yield from self.get_uuids()


class MixinBitOperations:
    system: System
    redis_key: str

    def __invert__(self) -> BitOpNot:
        return BitOpNot(self)

    def __or__(self, other: HasRedisKey) -> BitOpOr:
        return BitOpOr(self, other)

    def __and__(self, other: HasRedisKey) -> BitOpAnd:
        return BitOpAnd(self, other)

    def __xor__(self, other: HasRedisKey) -> BitOpXor:
        return BitOpXor(self, other)


class MixinEventsMisc:
    """
    Extends with an obj.has_events_marked()
    that returns `True` if there are any events marked,
    otherwise `False` is returned.

    Extends also with a obj.delete()
    (useful for deleting temporary calculations).
    """

    system: System
    redis_key: str

    def has_events_marked(self) -> bool:
        cli = get_redis(self.system)
        # Note: bitcount() returns 0 if the key doesn't exist
        # https://redis.io/docs/latest/commands/bitcount/
        return cli.bitcount(self.redis_key) > 0

    def delete(self) -> None:
        cli = get_redis(self.system)
        cli.delete(self.redis_key)

    def __eq__(self, other: object) -> bool:
        other_key = getattr(other, "redis_key", None)
        if other_key is None:
            return NotImplemented
        return self.redis_key == other_key

    def __hash__(self) -> int:
        return hash(self.redis_key)


class MixinCounts:
    """
    Extends with an obj.get_count() that uses BITCOUNT to
    count all the events. Supports also __len__
    """

    system: System
    redis_key: str

    def get_count(self) -> int:
        cli = get_redis(self.system)
        count = cli.bitcount(self.redis_key)
        return count

    def __len__(self) -> int:
        return self.get_count()


class MixinContains:
    """
    Makes it possible to see if an uuid has been marked.

    Example::

       user_active_today = 123 in DayEvents("active", 2012, 10, 23)
    """

    system: System
    redis_key: str

    def __contains__(self, uuid: int) -> bool:
        cli = get_redis(self.system)
        return bool(cli.getbit(self.redis_key, uuid))


class UniqueEvents(
    MixinIter, MixinCounts, MixinContains, MixinEventsMisc, MixinBitOperations
):
    @classmethod
    def from_date(
        cls,
        event_name: str,
        dt: date | datetime | None = None,
        system: System = "default",
    ) -> Self:
        return cls(event_name, system=system)

    def __init__(self, event_name: str, system: System = "default") -> None:
        self.event_name = event_name
        self.system = system
        self.redis_key = _prefix_key(event_name, "u")

    def next(self) -> Self:
        return self

    def prev(self) -> Self:
        return self


class GenericPeriodEvents(
    MixinIter, MixinCounts, MixinContains, MixinEventsMisc, MixinBitOperations, abc.ABC
):
    """
    This is an abstract base class - subclasses must call super().__init__()
    and implement their specific initialization logic. They all must set the
    redis_key attribute in __init__.
    """

    def __init__(self, event_name: str, *, system: System = "default") -> None:
        self.event_name = event_name
        self.system = system
        # redis_key will be set by subclasses

    @abc.abstractmethod
    def delta(self, value: int) -> Self:
        """Return a new instance with the period offset by value."""
        ...

    @abc.abstractmethod
    def period_start(self) -> datetime:
        """Return the start datetime of this period."""
        ...

    @abc.abstractmethod
    def period_end(self) -> datetime:
        """Return the end datetime of this period."""
        ...

    def next(self) -> Self:
        """Next object in a datetime line"""
        return self.delta(value=1)

    def prev(self) -> Self:
        """Prev object in a datetime line"""
        return self.delta(value=-1)


class YearEvents(GenericPeriodEvents):
    """
    Events for a year.

    Example::

        YearEvents("active", 2012)
    """

    @classmethod
    def from_date(
        cls,
        event_name: str,
        dt: date | datetime | None = None,
        system: System = "default",
    ) -> Self:
        dt = dt or datetime.now(tz=UTC)
        return cls(event_name, dt.year, system=system)

    def __init__(
        self, event_name: str, year: int | None = None, system: System = "default"
    ) -> None:
        now = datetime.now(tz=UTC)
        self.event_name = event_name
        self.year = not_none(year, now.year)
        self.system = system

        months = [MonthEvents(event_name, self.year, m, system) for m in range(1, 13)]
        or_op = BitOpOr(system, *months)
        self.redis_key = or_op.redis_key

    def delta(self, value: int) -> Self:
        return self.__class__(self.event_name, self.year + value, self.system)

    def period_start(self) -> datetime:
        return datetime(self.year, 1, 1, tzinfo=UTC)

    def period_end(self) -> datetime:
        return datetime(self.year, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)


class MonthEvents(GenericPeriodEvents):
    """
    Events for a month.

    Example::

        MonthEvents("active", 2012, 10)
    """

    @classmethod
    def from_date(
        cls,
        event_name: str,
        dt: date | datetime | None = None,
        system: System = "default",
    ) -> Self:
        dt = dt or datetime.now(tz=UTC)
        return cls(event_name, dt.year, dt.month, system=system)

    def __init__(
        self,
        event_name: str,
        year: int | None = None,
        month: int | None = None,
        system: System = "default",
    ) -> None:
        super().__init__(event_name, system=system)
        now = datetime.now(tz=UTC)
        self.year = not_none(year, now.year)
        self.month = not_none(month, now.month)
        self.redis_key = _prefix_key(event_name, f"{self.year}-{self.month}")

    def delta(self, value: int) -> Self:
        year, month = add_month(self.year, self.month, value)
        return self.__class__(self.event_name, year, month, self.system)

    def period_start(self) -> datetime:
        return datetime(self.year, self.month, 1, tzinfo=UTC)

    def period_end(self) -> datetime:
        _, day = calendar.monthrange(self.year, self.month)
        return datetime(self.year, self.month, day, 23, 59, 59, 999999, tzinfo=UTC)


class WeekEvents(GenericPeriodEvents):
    """
    Events for a week.

    Example::

        WeekEvents("active", 2012, 48)
    """

    @classmethod
    def from_date(
        cls,
        event_name: str,
        dt: date | datetime | None = None,
        system: System = "default",
    ) -> Self:
        dt = dt or datetime.now(tz=UTC)
        dt_year, dt_week, _ = dt.isocalendar()
        return cls(event_name, dt_year, dt_week, system=system)

    def __init__(
        self,
        event_name: str,
        year: int | None = None,
        week: int | None = None,
        system: System = "default",
    ) -> None:
        super().__init__(event_name, system=system)
        now = datetime.now(tz=UTC)
        now_year, now_week, _ = now.isocalendar()
        self.year = not_none(year, now_year)
        self.week = not_none(week, now_week)
        self.redis_key = _prefix_key(event_name, f"W{self.year}-{self.week}")

    def delta(self, value: int) -> Self:
        dt = iso_to_gregorian(self.year, self.week + value, 1)
        year, week, _ = dt.isocalendar()
        return self.__class__(self.event_name, year, week, self.system)

    def period_start(self) -> datetime:
        s = iso_to_gregorian(self.year, self.week, 1)  # mon
        return datetime(s.year, s.month, s.day, tzinfo=UTC)

    def period_end(self) -> datetime:
        e = iso_to_gregorian(self.year, self.week, 7)  # mon
        return datetime(e.year, e.month, e.day, 23, 59, 59, 999999, tzinfo=UTC)


class DayEvents(GenericPeriodEvents):
    """
    Events for a day.

    Example::

        DayEvents("active", 2012, 10, 23)
    """

    @classmethod
    def from_date(
        cls,
        event_name: str,
        dt: date | datetime | None = None,
        system: System = "default",
    ) -> Self:
        dt = dt or datetime.now(tz=UTC)
        return cls(event_name, dt.year, dt.month, dt.day, system=system)

    def __init__(
        self,
        event_name: str,
        year: int | None = None,
        month: int | None = None,
        day: int | None = None,
        system: System = "default",
    ) -> None:
        super().__init__(event_name, system=system)
        now = datetime.now(tz=UTC)
        self.year = not_none(year, now.year)
        self.month = not_none(month, now.month)
        self.day = not_none(day, now.day)
        self.redis_key = _prefix_key(event_name, f"{self.year}-{self.month}-{self.day}")

    def delta(self, value: int) -> Self:
        dt = date(self.year, self.month, self.day) + timedelta(days=value)
        return self.__class__(self.event_name, dt.year, dt.month, dt.day, self.system)

    def period_start(self) -> datetime:
        return datetime(self.year, self.month, self.day, tzinfo=UTC)

    def period_end(self) -> datetime:
        return datetime(self.year, self.month, self.day, 23, 59, 59, 999999, tzinfo=UTC)


class HourEvents(GenericPeriodEvents):
    """
    Events for a hour.

    Example::

        HourEvents("active", 2012, 10, 23, 13)
    """

    @classmethod
    def from_date(
        cls, event_name: str, dt: datetime | None = None, system: System = "default"
    ) -> Self:
        dt = dt or datetime.now(tz=UTC)
        return cls(event_name, dt.year, dt.month, dt.day, dt.hour, system=system)

    def __init__(
        self,
        event_name: str,
        year: int | None = None,
        month: int | None = None,
        day: int | None = None,
        hour: int | None = None,
        system: System = "default",
    ) -> None:
        super().__init__(event_name, system=system)
        now = datetime.now(tz=UTC)
        self.year = not_none(year, now.year)
        self.month = not_none(month, now.month)
        self.day = not_none(day, now.day)
        self.hour = not_none(hour, now.hour)
        self.redis_key = _prefix_key(
            event_name, f"{self.year}-{self.month}-{self.day}-{self.hour}"
        )

    def delta(self, value: int) -> Self:
        dt = datetime(
            self.year, self.month, self.day, self.hour, tzinfo=UTC
        ) + timedelta(hours=value)
        return self.__class__(
            self.event_name, dt.year, dt.month, dt.day, dt.hour, self.system
        )

    def period_start(self) -> datetime:
        return datetime(self.year, self.month, self.day, self.hour, tzinfo=UTC)

    def period_end(self) -> datetime:
        return datetime(
            self.year,
            self.month,
            self.day,
            self.hour,
            59,
            59,
            999999,
            tzinfo=UTC,
        )


# --- Bit operations


class BitOperation(
    MixinIter, MixinContains, MixinCounts, MixinEventsMisc, MixinBitOperations
):
    """
    Base class for bit operations (AND, OR, XOR).

    Please note that each bit operation creates a new key prefixed with `trackist_bitop_`.
    These temporary keys can be deleted with `delete_temporary_bitop_keys` or
    `delete_runtime_bitop_keys`.

    You can even nest bit operations.

    Example::

        active_2_months = BitOpAnd(
            MonthEvents("active", last_month.year, last_month.month),
            MonthEvents("active", now.year, now.month),
        )

        active_2_months = BitOpAnd(
            BitOpAnd(
                MonthEvents("active", last_month.year, last_month.month),
                MonthEvents("active", now.year, now.month),
            ),
            MonthEvents("active", now.year, now.month),
        )

    """

    def __init__(
        self,
        op_name: str,
        system_or_event: System | HasRedisKey,
        *events: HasRedisKey,
    ) -> None:
        # Smartly resolve system_or_event, makes it possible to build a cleaner API
        system: System
        if hasattr(system_or_event, "redis_key"):
            # hasattr() does not narrow the union for mypy, hence the casts.
            events = (cast("HasRedisKey", system_or_event), *events)
            system = "default"
        else:
            system = cast("System", system_or_event)
        self.system = system

        event_redis_keys = [ev.redis_key for ev in events]

        scope = getattr(local_thread, "bitop_scope", None)
        prefix, ttl = scope or ("trackist_bitop_", None)
        self.redis_key = "{}{}_{}".format(prefix, op_name, "-".join(event_redis_keys))
        _bitop_keys()[system].add(self.redis_key)

        cli = get_redis(system)
        cli.bitop(op_name, self.redis_key, *event_redis_keys)
        if ttl:
            cli.expire(self.redis_key, ttl)


class BitOpAnd(BitOperation):
    def __init__(
        self, system_or_event: System | HasRedisKey, *events: HasRedisKey
    ) -> None:
        BitOperation.__init__(self, "AND", system_or_event, *events)


class BitOpOr(BitOperation):
    def __init__(
        self, system_or_event: System | HasRedisKey, *events: HasRedisKey
    ) -> None:
        BitOperation.__init__(self, "OR", system_or_event, *events)


class BitOpXor(BitOperation):
    def __init__(
        self, system_or_event: System | HasRedisKey, *events: HasRedisKey
    ) -> None:
        BitOperation.__init__(self, "XOR", system_or_event, *events)


class BitOpNot(BitOperation):
    def __init__(
        self, system_or_event: System | HasRedisKey, *events: HasRedisKey
    ) -> None:
        BitOperation.__init__(self, "NOT", system_or_event, *events)


# --- Private


def _prefix_key(event_name: str, date: str) -> str:
    return f"trackist_{event_name}_{date}"


# --- Helper functions


def add_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """
    Helper function which adds `delta` months to current `(year, month)` tuple
    and returns a new valid tuple `(year, month)`
    """
    year, month = divmod(year * 12 + month + delta, 12)
    if month == 0:
        month = 12
        year = year - 1
    return year, month


@overload
def not_none(key: _T | None, default: _T, /) -> _T: ...


@overload
def not_none(*keys: _T | None) -> _T | None: ...


def not_none(*keys: _T | None) -> _T | None:
    """Helper function returning first value which is not None"""
    for key in keys:
        if key is not None:
            return key
    return None


def iso_year_start(iso_year: int) -> date:
    """The gregorian calendar date of the first day of the given ISO year"""
    fourth_jan = date(iso_year, 1, 4)
    delta = timedelta(fourth_jan.isoweekday() - 1)
    return fourth_jan - delta


def iso_to_gregorian(iso_year: int, iso_week: int, iso_day: int) -> date:
    """Gregorian calendar date for the given ISO year, week and day"""
    year_start = iso_year_start(iso_year)
    return year_start + timedelta(days=iso_day - 1, weeks=iso_week - 1)


@contextmanager
def _bitop_key_prefix(prefix: str, ttl: int | None = None) -> Iterator[None]:
    """
    Name the BitOps built on this thread inside the block `<prefix><op>_...`
    instead of `trackist_bitop_<op>_...`, so a caller can own them: keys named
    only after their operands are shared with every request that builds the
    same operation. `prefix` must start with `trackist_bitop_`, so
    `delete_temporary_bitop_keys` still finds them. With `ttl`, they also
    expire after that many seconds, in case the caller dies before deleting
    them: nothing else would reuse or delete a name of its own.
    """
    if not prefix.startswith("trackist_bitop_"):
        raise ValueError(f"BitOp key prefix {prefix!r} must start with trackist_bitop_")
    previous = getattr(local_thread, "bitop_scope", None)
    local_thread.bitop_scope = (prefix, ttl)
    try:
        yield
    finally:
        local_thread.bitop_scope = previous


def _bitop_keys() -> defaultdict[System, set[str]]:
    """Hold created BitOp keys (per thread)"""
    v: defaultdict[System, set[str]] | None = getattr(local_thread, "bitop_keys", None)
    if v is None:
        v = defaultdict(set)
        setattr(local_thread, "bitop_keys", v)
    return v
