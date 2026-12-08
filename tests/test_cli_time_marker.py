"""The terminal says that time passed, and only where the weather ended up."""

import io
from typing import Any

from mace.cli.play import Renderer
from mace.engine.events import TimePassed, TravelLeg, WeatherChanged


def weather(text: str) -> WeatherChanged:
    return WeatherChanged(region="r", condition="c", text=text)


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
