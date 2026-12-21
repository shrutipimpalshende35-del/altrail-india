# ALTRAIL INDIA Simplified Smart Edition team handover

- [Student explanation and demo](SIMPLE_PROJECT_EXPLANATION.md) describes the simplified planner, five navigation items, automatic alternatives, ranking explanations, 25 viva questions and a five-minute demo. The current recommendation cap is 10 distinct journeys in the initial combined view.

- [Frontend refinements and verification](FRONTEND_IMPROVEMENTS_V2_1.md) covers the team's updated requirements, local password policy, budget controls and navigation.
- [Passenger recommendation policy](RECOMMENDATION_POLICY.md) specifies the 5–10 target, ranked grouping, Show More behavior and release verification requirements. The previous team-sharing ZIP is a historical release and must be rebuilt and reverified before distributing these changes.
- [Nationwide timetable coverage](NATIONWIDE_COVERAGE.md) documents the expanded import, retained previous database and source limitations. A fresh release should generate the nationwide database from the original licensed JSON during setup.
- The nationwide progressive-search update introduces coordinate-based alternatives, city fallback, service-instance grouping, the three-category result view and an authorized-provider quote boundary. Preserve earlier ZIPs and use the new nationwide team release only after verifying its clean installation. Research evaluation JSON is separate from the original benchmark CSV and graphs.

- [Team setup](TEAM_SETUP_GUIDE.md) covers the Python environment and startup in both timetable modes.
- [Data quality](DATA_QUALITY_REPORT.md) records the source revision, validated counts and exclusions.
- [Database integration](DATABASE_INTEGRATION_GUIDE.md) explains the separate timetable database and the account record flow.
- [Imported research results](REAL_DATASET_RESEARCH_RESULTS.md) contain dated route checks, measured timings and search limits.
- [Authorized API readiness](RAILWAY_API_GUIDE.md) documents the provider interface and official enquiry links.

For the demo, use Pune Junction to Mumbai CSMT in imported mode with a supported journey date. Open Journey Details to show the ordered station list, available source distance and route map. Use the train explorer for weekly schedules. Share the code, tests, guides and the pinned snapshot reference. Keep the virtual environment, local account databases, backups and credentials private.

## Final deployment handover
Shruti should begin with [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md), [.env.example](.env.example), pinned requirements and the setup/start scripts. Gaurav has the project guide, architecture, API, database and design documentation. Ram has the original synthetic benchmark CSVs/graphs and independently dated imported timetable evaluations. Every member can use [SIMPLE_PROJECT_EXPLANATION.md](SIMPLE_PROJECT_EXPLANATION.md) to rehearse the viva. See [FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md) for the exact verification. The original account databases and secrets are excluded.
