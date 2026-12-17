"""
True Solar Time (真太阳时) calculation.

BaZi accuracy depends on using the *apparent* solar time at the birth location,
not the civil clock time. This module converts a civil (clock) local time into
true solar time using:

    Local Solar Time = Local Clock Time + TC / 60
    TC (minutes)     = 4 * (longitude - LSTM) + EquationOfTime
    LSTM             = 15 * UTC_offset   (standard meridian of the time zone)

The Equation of Time accounts for the Earth's elliptical orbit and axial tilt.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta


def day_of_year(dt: datetime) -> int:
    """1-based day of year."""
    return dt.timetuple().tm_yday


def equation_of_time(dt: datetime) -> float:
    """Equation of time in minutes for the given datetime."""
    n = day_of_year(dt)
    # B in degrees
    b = math.radians(360.0 * (n - 81) / 364.0)
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    return eot  # minutes


def time_correction_minutes(dt: datetime, longitude: float, utc_offset_hours: float) -> float:
    """Total time correction in minutes (longitude + equation of time)."""
    lstm = 15.0 * utc_offset_hours  # standard meridian for the time zone
    tc = 4.0 * (longitude - lstm) + equation_of_time(dt)
    return tc


def to_true_solar_time(
    local_dt: datetime,
    longitude: float,
    utc_offset_hours: float,
) -> datetime:
    """Convert a civil local datetime to true (apparent) solar time.

    The returned datetime keeps the same wall-clock *scale* as the input but is
    shifted by the solar correction. Its date/hour are what BaZi should use.
    """
    tc = time_correction_minutes(local_dt, longitude, utc_offset_hours)
    return local_dt + timedelta(minutes=tc)


def utc_offset_from_timezone_name(tz_name: str, local_dt: datetime | None = None) -> float:
    """UTC offset in hours at the given local wall time (or now if omitted)."""
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz_name)
    zoned = datetime.now(zone) if local_dt is None else local_dt.replace(tzinfo=zone)
    return zoned.utcoffset().total_seconds() / 3600.0
