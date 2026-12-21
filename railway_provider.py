"""Backend contract for an authorized train information provider."""

import asyncio
from datetime import date, datetime, timezone
from typing import Protocol
from dataclasses import dataclass
from itertools import zip_longest
from .models import INITIAL_RECOMMENDATIONS

OFFICIAL_ENQUIRIES = {
    "National Train Enquiry System": "https://enquiry.indianrail.gov.in/ntes/",
    "Indian Railways Passenger Reservation Enquiry": "https://www.indianrail.gov.in/",
}


class RailwayProvider(Protocol):
    async def seat_availability(self, train: str, day: date, source: str, destination: str, travel_class: str) -> dict: ...
    async def fare_enquiry(self, train: str, day: date, source: str, destination: str, travel_class: str) -> dict: ...
    async def pnr_enquiry(self, pnr: str) -> dict: ...
    async def running_status(self, train: str, service_date: date) -> dict: ...
    async def delays(self, train: str, service_date: date) -> dict: ...
    async def cancellations_and_diversions(self, service_date: date) -> dict: ...
    async def platform_information(self, train: str, station: str, service_date: date) -> dict: ...


@dataclass(frozen=True)
class QuoteRequest:
    train: str
    service_date: date
    boarding_date: date
    source: str
    destination: str
    travel_class: str
    quota: str


@dataclass(frozen=True)
class RailwayQuote:
    request: QuoteRequest
    status: str  # available, rac, waitlist, unavailable, unknown
    observed_at: datetime
    seats: int | None = None
    fare_paise: int | None = None


class AuthorizedQuoteProvider(Protocol):
    async def quote(self, request: QuoteRequest) -> RailwayQuote: ...


def valid_quote(quote, request):
    if not isinstance(quote, RailwayQuote) or quote.request != request or quote.status not in (
            "available", "rac", "waitlist", "unavailable", "unknown"):
        return False
    if quote.observed_at.tzinfo is None:
        return False
    age = (datetime.now(timezone.utc) - quote.observed_at).total_seconds()
    return 0 <= age <= 300 and (quote.seats is None or type(quote.seats) is int and quote.seats >= 0) and (
        quote.fare_paise is None or type(quote.fare_paise) is int and quote.fare_paise >= 0) and (
        quote.status != "available" or quote.seats is None or quote.seats > 0)


async def attach_availability(result, request, provider):
    """Check a bounded number of recommendations, separately for every leg."""
    if not request.check_availability or provider is None:
        return result
    checked = {}
    remaining = 30  # Bound provider requests and leave unqueried results unknown.
    deadline = asyncio.get_running_loop().time() + 8
    rows = result["journeys"]
    direct = [row for row in rows if not row.get("nearby") and row.get("changes", 0) == 0]
    connecting = [row for row in rows if not row.get("nearby") and row.get("changes", 0) > 0]
    nearby = [row for row in rows if row.get("nearby")]
    ordered = [row for triplet in zip_longest(direct, connecting, nearby) for row in triplet if row is not None]
    for row in ordered:
        statuses = []
        fares = []
        for leg in row["legs"]:
            query = QuoteRequest(leg["train_code"], date.fromisoformat(leg["service_date"]),
                                 datetime.fromisoformat(leg["departure"]).date(), leg["source"], leg["destination"],
                                 request.availability_class, request.reservation_quota)
            if query not in checked and remaining > 0 and asyncio.get_running_loop().time() < deadline:
                remaining -= 1
                try:
                    quote = await asyncio.wait_for(provider.quote(query), timeout=min(3, deadline - asyncio.get_running_loop().time()))
                    checked[query] = quote if valid_quote(quote, query) else None
                except Exception:
                    # Rate limits, timeouts and provider failures remain unknown.
                    checked[query] = None
            quote = checked.get(query)
            if quote is None:
                statuses.append("unknown")
                fares.append(None)
                continue
            leg["live_quote"] = {"status": quote.status, "observed_at": quote.observed_at.isoformat(),
                                 "travel_class": query.travel_class, "quota": query.quota,
                                 "seats": quote.seats, "fare_paise": quote.fare_paise,
                                 "boarding_date": query.boarding_date.isoformat()}
            statuses.append(quote.status)
            fares.append(quote.fare_paise)
        row["availability_status"] = ("available" if statuses and all(status == "available" for status in statuses)
                                      else "not_confirmed" if any(status in {"rac", "waitlist", "unavailable"} for status in statuses)
                                      else "unknown")
        row["live_fare_paise"] = sum(fares) if fares and all(fare is not None for fare in fares) else None
        if request.budget_paise is not None and row["live_fare_paise"] is not None:
            row["budget_status"] = "within_budget" if row["live_fare_paise"] <= request.budget_paise else "over_budget"
    if request.budget_paise is not None:
        eligible = []
        for row in rows:
            if row.get("budget_status") != "over_budget":
                eligible.append(row)
            elif row.get("transfer_variations"):
                replacement, *remaining_variations = row["transfer_variations"]
                eligible.append({**replacement, "transfer_variations": remaining_variations, "availability_status": "unknown"})
        if len(eligible) != len(rows) or any(row.get("budget_status") == "over_budget" for row in rows):
            result.setdefault("coverage_notes", []).append("Journeys with a verified fare above the selected budget were omitted. Unpriced options remain unconfirmed.")
        result["journeys"] = eligible
        result["distinct_direct_count"] = sum(row["changes"] == 0 and not row.get("nearby") for row in eligible)
        result["distinct_connecting_count"] = sum(row["changes"] > 0 and not row.get("nearby") for row in eligible)
        result["distinct_nearby_count"] = sum(bool(row.get("nearby")) for row in eligible)
        result["has_more_results"] = len(eligible) > INITIAL_RECOMMENDATIONS
        if not eligible:
            result["empty_search"] = {"explanation": "No recommendations remained after the verified fare budget check.", "alternative_dates": []}
    # Preserve the timetable score/ordering among journeys with equal availability.
    priority = {"available": 0, "unknown": 1, "not_confirmed": 2}
    result["journeys"].sort(key=lambda row: (bool(row.get("nearby")), priority[row.get("availability_status", "unknown")],
                              (row.get("live_fare_paise") is None, row.get("live_fare_paise") or 0)
                              if request.preference == "Lowest fare" else (False, 0)))
    return result


def live_status(provider=None) -> dict:
    return {"available": provider is not None,
            "message": "Authorized live enquiries are available." if provider else "Live seat availability unavailable — verify with Indian Railways.",
            "official_enquiries": OFFICIAL_ENQUIRIES}
