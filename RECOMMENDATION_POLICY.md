# Passenger recommendation policy

ALTRAIL INDIA displays distinct direct and alternative connecting train recommendations in separate sections. The initial display limit is 10 across categories, with a target of 5–10 if sufficient relevant combinations exist. If fewer exist, display the available recommendations. Every card represents a validated journey discovered within the selected date, duration, train-change, transfer, class and budget constraints.

The existing algorithm pipeline validates and removes exact duplicate journey identities, ranks the complete discovered set using the selected preference, and groups matching ordered train-number combinations. The highest-ranked feasible variation becomes the recommendation. Other valid transfer or boarding variations are retained in Journey Details. Unknown fares continue to receive transparent handling. The initial cap is applied only after grouping and ranking. Additional recommendations appear in batches of up to 10 on demand, either in the combined view or selected category, without repeating groups or rerunning the search. The initial combined view prioritizes distinct labelled winners, then the ranked order. Lowest Fare requires a current verified quote; unknown fare is never zero.

The raw feasible set remains accessible through the internal journey service for BFS/Dijkstra research. The passenger API carries all discovered groups and their nested variations. Existing algorithm limits and truncation warnings still apply. Historical research CSVs and graphs must remain unchanged unless a new, separately dated evaluation is run.

## Release verification requirements

- Verify raw count equals the sum of one representative and all variations in every distinct group, and check that ordered train-number combinations are unique.
- Verify the combined view initially displays at most 10 cards, with only valid available journeys when there are fewer than 5.
- Verify Show More only appears where additional distinct groups exist, and reveals them without repeats.
- Verify ranking chooses a representative according to passenger preference, and details expose all other valid variations.
- Verify a real imported direct and connecting search, class/budget handling, and existing comparison/save functionality. Preserve both underlying database modes and independent raw enumeration results.
- Run the full automated suite and document any remaining browser checks or algorithm limits. Rebuild and independently verify the distribution archive after this update before distributing it.

## Historical verification of V2.2

Full automated test suite: **95 passed in 61.74 seconds**. Regression tests verify exact raw deduplication, grouping by ordered trains, ranking based on passenger preference, initial 10-per-category limits, independent Show More controls, small result sets, alternate transfer details, and comparison and saving of a transfer variation.

Read-only imported timetable checks for 19 December 2026, Any class, no budget and at most one change:

| Journey | Raw feasible options | Distinct direct | Distinct connecting | Search truncated |
| --- | ---: | ---: | ---: | --- |
| PUNE → CSMT | 1,000 | 17 | 237 | Yes |
| PUNE → AJNI | 169 | 0 | 68 | No |
| PUNE → NGP | 561 | 1 | 237 | No |

Each group contained a unique ordered train combination. The sum of representatives and stored variations equalled the raw candidate count. Independent bounded enumeration still found 0 direct and 169 connecting journeys for PUNE → AJNI, with a fastest elapsed time of 1,200 minutes. The passenger display limit does not change these raw counts. Timetable results remain historical snapshot values; no live schedules, fares or availability were introduced.

The original local services restarted successfully. The frontend returned HTTP 200 and the backend health confirmed imported mode. Live API checks reproduced the PUNE → CSMT and PUNE → AJNI counts above and confirmed no duplicate train-number groups. NiceGUI interaction tests verified the display behavior; a new manual browser visual review has not been performed. The existing ALTRAIL Signature design components, palette, layout and data files are preserved.
