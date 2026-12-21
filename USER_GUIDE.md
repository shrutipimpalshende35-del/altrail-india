# ALTRAIL INDIA user guide

Open [ALTRAIL INDIA](http://127.0.0.1:8080/) after starting the local services.

## Plan and compare

In Imported Railway Timetable Mode, **Try verified journey** selects and searches an upcoming timetable-checked journey, preferring a connection-only example. Station suggestions show names, codes and mapped cities, with a marker for stations that lack an imported passenger schedule. Select a mapped station and enable **All stations in source city** or **All stations in destination city** to allow other proven terminals in that group. Transfers require the same station. The snapshot shows scheduled information and contains no live availability.

**Include nearby station alternatives** is enabled by default in the imported planner. Exact-station trains and feasible same-station connections are searched first. When useful, the planner checks nearby stations from the smallest radius, with a configurable 10, 25, 50 or 100 km maximum. A nearby recommendation shows your requested station, actual boarding/arrival station and straight-line distance where recorded. Arrange ground travel separately. City and nearby controls are under Advanced Options. Where a city mapping or coordinates are missing, the exact station remains searchable. Use Help & About for the source and dataset statistics. Seat availability and fares need independently verified live enquiry data; the current website has no authorized live provider.

1. Pick a source and destination by station name or code. Use **Swap** to reverse them.
2. Pick a journey date or use **Today** or **Tomorrow**. Open **Advanced Options** for class, budget, transfer and duration limits. The budget slider covers ₹100–₹10,000 in ₹100 steps, with ₹1,500 as its initial position. Quick amounts and a custom amount are available. Switch on **No Budget Limit** to clear the fare restriction. A budget applies to the complete journey per passenger.
3. Keep **Automatically find alternative routes** enabled to search direct options first and then eligible connections or station alternatives when useful. Turn it off to search direct exact-station journeys only. Select **Find My Journey**. Synthetic schedules recur on specified weekdays. For the bundled example, choose New Delhi to Mumbai CSMT on Monday, 11 February 2030.
4. Switch between all, direct and connecting journeys, and sort the recommendations. The combined view starts with up to 10 distinct train combinations, typically 5–10 if sufficient valid options exist. The Why This Journey explanation and expandable Journey Timeline are available on each card. If fewer exist, only those available appear. **Show More Journeys** reveals further distinct combinations. Use **View Journey** for the dated train timeline, fare breakdown and other verified transfer variations for those same trains. Add up to three journeys with **Compare Route**, then open **Compare Routes**. Use the in-app Back button to restore earlier pages and selections.
5. Use **Open demo preview** in Help & About to explore the separate fictional interface fixtures. Normal searches always use the backend and show an error if it is unavailable.

Imported timetables are historical snapshots with unverified fares. A journey with unknown fares can appear with an affordability-unconfirmed label when a budget is selected. Synthetic fares are estimates. The application is an independent academic project and has no seat, booking or live railway data.

If a search finds no feasible journey, read the explanation and check **Alternative timetable dates** in imported mode or **Alternative synthetic travel dates** in synthetic mode, when available. Selecting a date reopens the planner with the same stations and filters. Submit the revised search to see the journeys. With imported data, try a covered terminal or enable a mapped city group. For example, use NGP for Nagpur Junction. NGPB has no imported stop records.

## Accounts

Select **Guest** to register or sign in. Local academic registration accepts passwords of 6–128 characters, with confirmation and show/hide controls. Production and administrator registration require at least 12 characters. With an account you can save results, reopen history, change your display name, and persist planner and appearance preferences. The registered email is shown as read-only. **Search again** restores the earlier planner inputs so you can adjust the date before resubmitting. Changes to persisted settings are applied using **Save preferences**.

The sign-in survives a page reload while the frontend is running and the session is valid. Sign in again after logout, expiration, or a frontend restart. Guest searches do not write personal history to SQLite. Notification delivery is unavailable.

## Railway catalogue and administration

**Explore Trains** filters the synthetic timetable by identifier, name and station. Expand a train to see its stops, overnight offsets, operating weekdays, classes and estimated fares.

Administrators can manage stations, trains and fares, replace a train’s ordered schedule and weekdays, and import the five documented UTF-8 CSV files together. Editing a schedule uses the loaded stop records as a JSON form. Review changes before confirming. Failed imports keep the timetable intact. Administrator-only analytics summarize stored application searches and their top synthetic result.
