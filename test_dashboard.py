import asyncio
from datetime import date, timedelta

from nicegui import ui
from nicegui.testing import user_simulation

from frontend.dashboard import DEFERRED_MESSAGE
from frontend.layout import render_application
from frontend.navigation import DESTINATIONS


def test_dashboard_and_sidebar_destinations():
    async def exercise_page():
        async with user_simulation(render_application) as user:
            await user.open("/")
            await user.should_see("Intelligence Behind Every Journey.")
            await user.should_see("No recent journeys yet")
            await user.should_see("Guest")

            for item in DESTINATIONS:
                nav_button = user.find(kind=ui.button, content=item.label)
                nav_button.click()
                assert any(button.props.get("aria-current") == "page" for button in nav_button.elements)
                await user.should_see("About ALTRAIL INDIA" if item.label == "Help & About" else item.label)

            await user.should_see("About ALTRAIL INDIA")
            user.find(kind=ui.button, content="Dashboard").click()
            await user.should_see("Smart Alternative Finder")

    asyncio.run(exercise_page())


def test_appearance_switch_and_menu_button():
    async def exercise_page():
        async with user_simulation(render_application) as user:
            await user.open("/")
            mode, = user.find(ui.dark_mode).elements
            drawer, = user.find(ui.left_drawer).elements
            drawer.hide()
            user.find("Menu").click()
            assert drawer.value is True
            user.find("Menu").click()
            assert drawer.value is False

            user.find("Dark mode").click()
            assert mode.value is True
            user.find(kind=ui.button, content="Help & About").click()
            assert mode.value is True
            user.find("Dark mode").click()
            assert mode.value is False

    asyncio.run(exercise_page())


def test_planner_swap_validation_and_deferred_search():
    async def exercise_page():
        async with user_simulation(render_application) as user:
            client = await user.open("/")
            user.find("Find My Journey").click()
            await user.should_see("Choose a source station and a destination station.")

            user.find("Source station").click()
            user.find("New Delhi (NDLS)").click()
            destination, = user.find(kind=ui.select, content="Destination station").elements
            # Both selectors offer New Delhi, so address the destination directly.
            with client:
                destination.set_value("NDLS")
            user.find("Find My Journey").click()
            await user.should_see("Choose two different stations.")

            user.find("Destination station").click()
            user.find("Pune Junction (PUNE)").click()
            user.find("Swap").click()

            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            assert (source.value, destination.value) == ("PUNE", "NDLS")
            user.find("Find My Journey").click()
            await user.should_see("Choose a journey date.")

            journey_date = (date.today() + timedelta(days=30)).isoformat()
            user.find("Journey date").type(journey_date)
            advanced, = user.find(kind=ui.expansion, content="Advanced Options").elements
            advanced.set_value(True)
            user.find("Travel preference").click()
            user.find("Lowest fare").click()
            user.find("Find My Journey").click()
            await user.should_see(DEFERRED_MESSAGE)
            await user.should_see("Journey search summary")

            user.find(kind=ui.button, content="Plan Journey").click()
            await user.should_see("Advanced Options")
            assert not next(iter(user.find(kind=ui.expansion, content="Advanced Options").elements)).value
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            travel_date, = user.find(ui.input).elements
            preference, = user.find(kind=ui.select, content="Travel preference").elements
            assert (source.value, destination.value) == ("PUNE", "NDLS")
            assert travel_date.value == journey_date
            assert preference.value == "Lowest fare"

    asyncio.run(exercise_page())
