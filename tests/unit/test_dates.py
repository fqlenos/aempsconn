"""CIMA dates become aware Europe/Madrid datetimes, through ``CimaModel`` fields too."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import Field, ValidationError

from aempsconn._dates import MADRID, CimaDatetime, parse_cima_datetime
from aempsconn.models.base import CimaModel


def _epoch_ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def test_documented_example_is_the_madrid_calendar_day() -> None:
    parsed = parse_cima_datetime(1163545200000)

    assert parsed.tzinfo is MADRID
    assert parsed.date() == date(2006, 11, 15)
    assert (parsed.hour, parsed.minute) == (0, 0)
    assert parsed.utcoffset() == timedelta(hours=1)
    assert parsed == datetime(2006, 11, 14, 23, 0, tzinfo=UTC)


def test_negative_epoch_milliseconds_are_supported() -> None:
    parsed = parse_cima_datetime(-86_400_000)

    assert parsed == datetime(1969, 12, 31, tzinfo=UTC)
    assert parsed.tzinfo is MADRID
    assert parsed.date() == date(1969, 12, 31)


def test_float_milliseconds_keep_sub_second_precision() -> None:
    parsed = parse_cima_datetime(1163545200001.5)

    assert parsed == datetime(2006, 11, 14, 23, 0, 0, 1500, tzinfo=UTC)


@pytest.mark.parametrize(
    ("utc_moment", "offset_hours", "local_hour", "fold"),
    [
        (datetime(2026, 1, 15, 10, 0, tzinfo=UTC), 1, 11, 0),
        (datetime(2026, 7, 15, 10, 0, tzinfo=UTC), 2, 12, 0),
        # Spring transition on 2026-03-29: 02:00 CET jumps to 03:00 CEST at 01:00 UTC.
        (datetime(2026, 3, 29, 0, 59, tzinfo=UTC), 1, 1, 0),
        (datetime(2026, 3, 29, 1, 0, tzinfo=UTC), 2, 3, 0),
        # Autumn transition on 2026-10-25: 03:00 CEST goes back to 02:00 CET at 01:00 UTC,
        # so local 02:00-02:59 happens twice and ``fold`` tells the two apart.
        (datetime(2026, 10, 25, 0, 59, tzinfo=UTC), 2, 2, 0),
        (datetime(2026, 10, 25, 1, 0, tzinfo=UTC), 1, 2, 1),
    ],
)
def test_daylight_saving_time(utc_moment: datetime, offset_hours: int, local_hour: int, fold: int) -> None:
    parsed = parse_cima_datetime(_epoch_ms(utc_moment))

    # Times in a repeated hour never compare equal across zones (PEP 495), so
    # the instant is compared in UTC.
    assert parsed.astimezone(UTC) == utc_moment
    assert parsed.tzinfo is MADRID
    assert parsed.utcoffset() == timedelta(hours=offset_hours)
    assert (parsed.hour, parsed.fold) == (local_hour, fold)


@pytest.mark.parametrize(
    "value",
    [
        "2006-11-15T00:00:00+01:00",
        "2006-11-14T23:00:00Z",
        "2006-11-14T22:00:00-01:00",
        "2006-11-15T00:00:00",
        " 2006-11-15T00:00:00 ",
        "2006-11-15",
    ],
)
def test_iso_strings(value: str) -> None:
    parsed = parse_cima_datetime(value)

    assert parsed == datetime(2006, 11, 14, 23, 0, tzinfo=UTC)
    assert parsed.tzinfo is MADRID


def test_aware_datetimes_are_converted() -> None:
    aware = datetime(2026, 7, 15, 10, 0, tzinfo=timezone(timedelta(hours=-5)))

    parsed = parse_cima_datetime(aware)

    assert parsed == aware
    assert parsed.tzinfo is MADRID
    assert parsed.hour == 17


def test_naive_datetimes_are_taken_as_madrid_time() -> None:
    parsed = parse_cima_datetime(datetime(2026, 7, 15, 10, 0))

    assert parsed.tzinfo is MADRID
    assert parsed.hour == 10
    assert parsed == datetime(2026, 7, 15, 8, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        "",
        "not a date",
        "15/11/2006",
        date(2006, 11, 15),
        [1163545200000],
        {"aut": 1163545200000},
        float("nan"),
        float("inf"),
        10**20,
        -(10**20),
    ],
    ids=repr,
)
def test_invalid_values_raise_value_error(value: object) -> None:
    with pytest.raises(ValueError, match=r"date|epoch"):
        parse_cima_datetime(value)


class _Dated(CimaModel):
    fecha: CimaDatetime
    fini: CimaDatetime | None = None
    item_id: int | None = Field(default=None, alias="id")


def test_model_fields_parse_cima_dates() -> None:
    model = _Dated.model_validate({"fecha": 1163545200000, "fini": None})

    assert model.fecha == datetime(2006, 11, 14, 23, 0, tzinfo=UTC)
    assert model.fecha.tzinfo is MADRID
    assert model.fini is None


def test_model_rejects_invalid_dates() -> None:
    with pytest.raises(ValidationError, match="fecha"):
        _Dated.model_validate({"fecha": "yesterday"})


def test_cima_model_keeps_unknown_fields() -> None:
    model = _Dated.model_validate({"fecha": 0, "labcomercializador": "Bayer Hispania S.L."})

    assert model.model_extra == {"labcomercializador": "Bayer Hispania S.L."}


def test_cima_model_accepts_alias_and_field_name() -> None:
    by_alias = _Dated.model_validate({"fecha": 0, "id": 7})
    by_name = _Dated.model_validate({"fecha": 0, "item_id": 7})

    assert by_alias.item_id == by_name.item_id == 7
    assert by_alias.model_dump(by_alias=True)["id"] == 7


def test_cima_model_is_mutable() -> None:
    model = _Dated.model_validate({"fecha": 0})

    model.item_id = 3

    assert model.item_id == 3
