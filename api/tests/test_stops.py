"""Stop detection and clustering — the proposals the system makes.

Pure functions, so the interesting cases are cheap to state. The one worth
reading is `test_a_commute_is_not_a_place`: clustering raw readings instead of
dwell-defined stops would make every traffic light a candidate, and that failure
is what the whole three-pass structure exists to avoid.
"""

from datetime import UTC, datetime, timedelta

from wild_life.config import settings
from wild_life.geofence import Fix
from wild_life.stops import cluster_stops, detect_stops

CAFE = (47.6205, -122.3493)
T0 = datetime(2026, 7, 1, 8, 0, tzinfo=UTC)


def _fix(
    minutes: float, lat: float, lon: float, acc: float = 10, kmh: float | None = None
) -> Fix:
    return Fix(
        id=int(minutes * 60),
        recorded_at=T0 + timedelta(minutes=minutes),
        latitude=lat,
        longitude=lon,
        accuracy_m=acc,
        velocity_kmh=kmh,
    )


def _north(lat: float, lon: float, metres: float) -> tuple[float, float]:
    return lat + metres / 111_320.0, lon


def _sitting(start: float, minutes: float, at: tuple[float, float]) -> list[Fix]:
    """A run of readings from one spot, every 5 minutes."""
    return [_fix(start + i * 5, *at) for i in range(int(minutes / 5) + 1)]


def test_sitting_still_long_enough_is_a_stop() -> None:
    stops = detect_stops(_sitting(0, 40, CAFE))
    assert len(stops) == 1
    assert stops[0].seconds >= settings.stop_min_dwell_seconds


def test_passing_through_is_not_a_stop() -> None:
    """Ten minutes at a spot is being somewhere; two is going past it."""
    stops = detect_stops(_sitting(0, 5, CAFE))
    assert stops == []


def test_a_commute_is_not_a_place() -> None:
    """The failure the three-pass structure exists to prevent.

    A drive deposits far more readings on the road than a café does inside it, so
    clustering readings would rank the road highest. Clustering *stops* ignores it.
    """
    drive = [_fix(i, *_north(*CAFE, i * 400)) for i in range(30)]
    assert detect_stops(drive) == []


def test_a_long_gap_splits_a_stop() -> None:
    """Two mornings at the same desk are two stops, not one very long one."""
    day_one = _sitting(0, 40, CAFE)
    day_two = _sitting(60 * 24, 40, CAFE)
    stops = detect_stops(day_one + day_two)
    assert len(stops) == 2


def test_imprecise_readings_are_ignored() -> None:
    """Stop detection is a question about metres; a 300 m fix cannot answer it."""
    vague = [_fix(i * 5, *CAFE, acc=300) for i in range(9)]
    assert detect_stops(vague) == []


def test_repeat_visits_become_one_proposal() -> None:
    """Eight mornings at the same café is one place, not eight."""
    fixes: list[Fix] = []
    for day in range(8):
        fixes += _sitting(day * 60 * 24, 40, CAFE)

    clusters = cluster_stops(detect_stops(fixes))

    assert len(clusters) == 1
    assert clusters[0].stop_count == 8
    assert clusters[0].total_seconds >= 8 * 40 * 60


def test_distinct_places_stay_distinct() -> None:
    far = _north(*CAFE, 5_000)
    fixes = _sitting(0, 40, CAFE) + _sitting(60 * 24, 40, far)

    clusters = cluster_stops(detect_stops(fixes))

    assert len(clusters) == 2


def test_clustering_is_deterministic() -> None:
    """Same readings, same proposals — what lets the nightly recompute be idempotent."""
    fixes: list[Fix] = []
    for day in range(4):
        fixes += _sitting(day * 60 * 24, 30, CAFE)
    stops = detect_stops(fixes)

    first = cluster_stops(stops)
    second = cluster_stops(stops)

    assert [(c.latitude, c.longitude, c.stop_count) for c in first] == [
        (c.latitude, c.longitude, c.stop_count) for c in second
    ]


def test_the_stop_gap_matches_the_visit_staleness_horizon() -> None:
    """Both answer "how long a silence may we assume presence across?".

    They disagreed once — an hour here against six there — which assumed a
    tracker reporting every few minutes. A real one reports every few hours, so
    every run was cut before it reached the dwell minimum and no place was ever
    proposed.
    """
    assert settings.stop_max_gap_seconds == settings.visit_stale_seconds


def test_a_sparse_tracker_still_finds_the_night_you_stayed_home() -> None:
    """Readings hours apart at one spot are one stop, not a series of silences."""
    at_home = [_fix(i * 150, *CAFE) for i in range(4)]  # every 2.5 h, overnight

    stops = detect_stops(at_home)

    assert len(stops) == 1
    assert stops[0].seconds >= 7 * 3600


def test_one_reading_then_silence_is_a_stop() -> None:
    """How a movement-triggered tracker records an evening somewhere.

    One reading on arrival; the next only once you have left and gone a few
    hundred metres. On 2026-11-12 the real log held six evenings at one place in
    this shape, and stop detection found none of them.
    """
    arrive = _fix(0, *CAFE)
    left = _fix(150, *_north(*CAFE, 470))

    stops = detect_stops([arrive, left])

    assert len(stops) == 1
    assert stops[0].started_at == arrive.recorded_at
    assert stops[0].ended_at == left.recorded_at


def test_silence_is_believed_only_so_far() -> None:
    """A tracker that died is not a day spent at the café."""
    arrive = _fix(0, *CAFE)
    next_day = _fix(60 * 30, *_north(*CAFE, 5_000))

    stops = detect_stops([arrive, next_day])

    assert len(stops) == 1
    assert stops[0].seconds == settings.stop_max_gap_seconds


def test_a_silence_still_running_claims_nothing() -> None:
    """The last reading in the log has no departure yet; it is not a stop yet."""
    assert detect_stops([_fix(0, *CAFE)]) == []


def test_imprecise_fixes_from_one_room_are_one_stop() -> None:
    """Two ±100 m readings of one place land well over the stop radius apart."""
    here = _fix(0, *CAFE, acc=100)
    there = _fix(240, *_north(*CAFE, settings.stop_radius_m + 60), acc=100)

    stops = detect_stops([here, there])

    assert len(stops) == 1
    assert stops[0].started_at == here.recorded_at


def test_a_reading_at_speed_earns_no_silence() -> None:
    """The tracker sleeps mid-drive too; an on-ramp is not a six-hour stay.

    2026-11-12: a reading at 39 km/h, then eight silent hours, proposed a
    place on the road.
    """
    on_ramp = _fix(0, *CAFE, kmh=39)
    hours_later = _fix(8 * 60, *_north(*CAFE, 20_000))

    assert detect_stops([on_ramp, hours_later]) == []


def test_driving_off_ends_the_stop_it_left() -> None:
    """The first reading at speed is the departure, and bounds the stay."""
    arrive = _fix(0, *CAFE, kmh=2)
    away = _fix(90, *_north(*CAFE, 600), kmh=45)

    stops = detect_stops([arrive, away])

    assert len(stops) == 1
    assert stops[0].ended_at == away.recorded_at


def test_arriving_slowly_is_still_an_arrival() -> None:
    """Walking pace, or the creep into a parking space, is not driving."""
    arrive = _fix(0, *CAFE, kmh=6)
    left = _fix(120, *_north(*CAFE, 500))

    assert len(detect_stops([arrive, left])) == 1


def test_a_stop_keeps_the_readings_it_came_from() -> None:
    """Pass 2 tests a known place against each reading at its own accuracy."""
    run = _sitting(0, 40, CAFE)
    (stop,) = detect_stops(run)
    assert stop.fixes == tuple(run)
