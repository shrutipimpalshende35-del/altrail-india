"""Validated route ranking, distinct groups and independent category limits."""

import asyncio
from datetime import date, datetime, timedelta

from nicegui import ui
from nicegui.testing import user_simulation

from backend.journey_service import format_ranked, group_passenger_results
from backend.models import IST, Journey, JourneyLeg, SearchRequest
from frontend.calculated import details, results


DAY = date(2030, 2, 11)
START = datetime(2030, 2, 11, 8, tzinfo=IST)


def leg(code, source, destination, departure, arrival):
    return JourneyLeg(code, f"Fixture {code}", DAY, source, destination,
                      START + timedelta(minutes=departure), START + timedelta(minutes=arrival), None, None)


def test_group_selection_uses_preference_and_preserves_every_raw_option():
    fast_transfer = Journey((leg("A1", "PUNE", "LNL", 0, 30), leg("B1", "LNL", "CSMT", 60, 120)))
    slow_transfer = Journey((leg("A1", "PUNE", "KYN", 0, 70), leg("B1", "KYN", "CSMT", 130, 180)))
    direct = [Journey((leg(f"D{i:03}", "PUNE", "CSMT", 0, 120 + i),)) for i in range(60)]
    request = SearchRequest(source="PUNE", destination="CSMT", journey_date=DAY, preference="Fastest route")
    raw = format_ranked([slow_transfer, fast_transfer, slow_transfer, *direct], request, False)
    assert raw["candidate_count"] == len(raw["journeys"]) == 62
    assert not raw["has_more_results"]
    grouped = group_passenger_results(raw)
    assert grouped["distinct_direct_count"] == 60
    assert grouped["distinct_connecting_count"] == 1
    assert grouped["candidate_count"] == 62 and grouped["has_more_results"]
    connection = next(row for row in grouped["journeys"] if row["changes"])
    assert connection["key"] == fast_transfer.key
    assert [row["key"] for row in connection["transfer_variations"]] == [slow_transfer.key]
    assert len(raw["journeys"]) == 62 and "transfer_variations" not in raw["journeys"][0]


def test_category_limits_and_show_more_never_repeat_journeys():
    request = SearchRequest(source="PUNE", destination="CSMT", journey_date=DAY)
    direct = [Journey((leg(f"D{i:03}", "PUNE", "CSMT", 0, 120 + i),)) for i in range(12)]
    connections = [Journey((leg(f"A{i:03}", "PUNE", "LNL", 0, 30),
                            leg(f"B{i:03}", "LNL", "CSMT", 60, 120 + i))) for i in range(13)]
    result = group_passenger_results(format_ranked([*direct, *connections], request, False))
    result["request"] = request.model_dump(mode="json")

    def root():
        results(result, modify=lambda: None, open_preview=lambda: None,
                card=lambda row, labels: ui.label(row["key"]).mark("recommendation-card"),
                choose_date=lambda *_: None, retry_timetable=lambda *_: None)

    async def exercise():
        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_see("10 of 25 distinct recommendations displayed")
            assert len(user.find(marker="recommendation-card").elements) == 10
            buttons = user.find(kind=ui.button, content="Show More Journeys").elements
            assert len(buttons) == 1
            user.find(kind=ui.button, content="Show More Journeys").click()
            await user.should_see("20 of 25 distinct recommendations displayed")
            cards = user.find(marker="recommendation-card").elements
            assert len(cards) == 20 and len({card.text for card in cards}) == 20
            user.find(kind=ui.button, content="Show More Journeys").click()
            await user.should_see("25 of 25 distinct recommendations displayed")
            cards = user.find(marker="recommendation-card").elements
            assert len(cards) == 25 and len({card.text for card in cards}) == 25
            await user.should_not_see("Show More Journeys")

    asyncio.run(exercise())


def test_fewer_than_five_and_transfer_variations_in_details():
    request = SearchRequest(source="PUNE", destination="CSMT", journey_date=DAY, preference="Fastest route")
    best = Journey((leg("A1", "PUNE", "LNL", 0, 30), leg("B1", "LNL", "CSMT", 60, 120)))
    other = Journey((leg("A1", "PUNE", "KYN", 0, 70), leg("B1", "KYN", "CSMT", 130, 180)))
    result = group_passenger_results(format_ranked([best, other], request, False))
    result["request"] = request.model_dump(mode="json")
    row = result["journeys"][0]
    assert result["distinct_connecting_count"] == 1 and not result["has_more_results"]

    def root():
        results(result, modify=lambda: None, open_preview=lambda: None,
                card=lambda item, labels: ui.label(item["key"]).mark("recommendation-card"),
                choose_date=lambda *_: None, retry_timetable=lambda *_: None)
        details(row, station_names={}, back=lambda: None, controls=())

    async def exercise():
        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_not_see("0 of 0 distinct recommendations displayed")
            await user.should_see("1 of 1 distinct recommendations displayed")
            assert len(user.find(marker="recommendation-card").elements) == 1
            await user.should_not_see("Show More Journeys")
            await user.should_see("Other valid options for these trains")
            await user.should_see("Option 1 · via KYN")

    asyncio.run(exercise())
