# Authorized railway API readiness

`backend/railway_provider.py` defines the backend provider contract for seat availability, fare enquiry, PNR enquiry, running status, delays, cancellations, diversions and platform information. The current `GET /railway/live` endpoint returns availability of the integration and official enquiry links. Help & About displays those links.

| Information | Current source |
| --- | --- |
| Imported scheduled times | Pinned community timetable snapshot with unverified collection date |
| Estimated fares | Labelled estimates in the synthetic demo |
| Actual fares, seats, PNR, train status and disruptions | Official enquiry services |

The application has no configured provider or credentials and currently accepts no PNR input. An authorized integration requires provider documentation, entitlement and valid credentials. Confirm the approved data fields and use with the provider. [IRCTC Train Information Enquiry Services policy](https://contents.irctc.co.in/en/TIES_Policy.pdf)

An authorized adapter can implement the protocol with server-side credentials supplied through environment variables or a secret manager. Keep PNRs out of application logs, analytics, query strings and persisted storage unless the authorization and a documented use require retention. Return provider errors or unavailable responses transparently and include the source and observation time on live records.

The verified-quote boundary accepts `QuoteRequest` (train number, service date, boarding date, source, destination, class and quota) and expects a `RailwayQuote` with matching request parameters, availability status, optional nonnegative seats/fare in paise and a timezone-aware retrieval timestamp. An authorized implementation can be injected using `create_app(..., provider=...)`. The server checks each required train leg separately, rejects mismatched and stale responses, limits enquiries to 30 and the request-wide live check to eight seconds, and handles exceptions/rate limits as unknown information. Only fresh verified available statuses for every leg qualify as confirmed availability. On a checked journey, fares are summed only if every leg has a verified enquiry fare; confirmed over-budget options are excluded. Live queries are not stored in the static search cache. No actual provider is configured, so imported journeys display “Live seat availability unavailable — verify with Indian Railways.”

Official enquiry links are available from the [National Train Enquiry System](https://enquiry.indianrail.gov.in/ntes/) and [Indian Railways Passenger Reservation Enquiry](https://www.indianrail.gov.in/).
