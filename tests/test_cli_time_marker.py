"""The terminal says that time passed, and only where the weather ended up."""

import io
from typing import Any

from mace.cli.play import Renderer
from mace.engine.events import TimePassed, TravelLeg, WeatherChanged


def weather(text: str, condition: str | None = None) -> WeatherChanged:
    return WeatherChanged(region="r", condition=condition or text, text=text)


def passed(ticks: int) -> TimePassed:
    return TimePassed(
        tick=40, day=2, day_part="dawn", elapsed=ticks, minutes=ticks * 30
    )


def shown(events: list[Any]) -> str:
    out = io.StringIO()
    Renderer(out=out, interactive=False).show(events)
    return out.getvalue()


def test_a_skip_collapses_its_weather_to_the_last_line() -> None:
    text = shown(
        [
            weather("The sky closes over."),
            weather("The rain sets in."),
            weather("The sky has cleared."),
            passed(40),
        ]
    )
    assert "20 hours pass · Day 2, dawn" in text
    assert "The sky has cleared." in text
    assert "closes over" not in text and "rain sets in" not in text
    assert text.index("20 hours") < text.index("cleared")


def test_one_tick_is_not_a_skip() -> None:
    text = shown([weather("Rain."), passed(1)])
    assert "pass" not in text


def test_a_journey_keeps_its_weather_and_cues_each_leg() -> None:
    legs = [
        TravelLeg(route="x", leg=1, of=2, text="You walk.", time="09:30"),
        weather("Rain."),
        TravelLeg(route="x", leg=2, of=2, text="You walk.", time="10:00"),
        passed(4),
    ]
    text = shown(legs)
    assert "You walk. · 09:30" in text and "You walk. · 10:00" in text
    assert "Rain." in text
    assert "2 hours on the road" in text


def test_a_sky_that_goes_round_in_a_circle_says_nothing_of_the_way_round() -> None:
    """Overcast, clear, overcast, clear on one road is two sentences, not four."""
    text = shown(
        [
            weather("The sky closes over.", "overcast"),
            weather("The cloud breaks up.", "clear"),
            weather("The sky closes over.", "overcast"),
            weather("The cloud breaks up.", "clear"),
        ]
    )
    assert text.count("The sky closes over.") == 1
    assert text.count("The cloud breaks up.") == 1
    assert text.index("closes over") < text.index("breaks up")


def test_a_sky_that_ends_somewhere_new_still_says_where() -> None:
    text = shown(
        [
            weather("A thin rain starts.", "drizzle"),
            weather("The sky closes over.", "overcast"),
            weather("A thin rain starts.", "drizzle"),
            weather("The rain sets in.", "rain"),
        ]
    )
    assert text.count("A thin rain starts.") == 1
    assert "The sky closes over." not in text
    assert text.index("thin rain") < text.index("sets in")


def test_a_skip_whose_sky_goes_round_still_says_where_it_ended() -> None:
    """Rest sixty ticks, overcast, clear, overcast: the last sky is never lost."""
    text = shown(
        [
            weather("The sky closes over.", "overcast"),
            weather("The cloud breaks up.", "clear"),
            weather("The sky closes over again.", "overcast"),
            passed(60),
        ]
    )
    assert "30 hours pass" in text
    assert "The sky closes over again." in text
    assert "breaks up" not in text
