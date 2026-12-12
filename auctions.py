"""Reviewed land auction catalog and cash bid worksheet."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

CATALOG = Path(__file__).resolve().parent / "data" / "auctions.json"
IST = timezone(timedelta(hours=5, minutes=30), "IST")
PAISE = Decimal("0.01")
CLASSES = {"residential", "commercial", "agricultural", "industrial", "mixed-use", "unclassified"}
ACTIVE = {"scheduled", "amended"}
STATUSES = ACTIVE | {"postponed", "withdrawn", "outcome_unknown", "no_bid", "high_bid", "accepted",
                     "no_award", "defaulted", "cancelled", "paid", "registered"}


def decimal(value, name, minimum=0, maximum=10**14):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"{name} must be a number") from error
    if not number.is_finite() or not minimum <= number <= maximum:
        raise ValueError(f"{name} is outside its allowed range")
    if number.as_tuple().exponent < -2:
        raise ValueError(f"{name} must have at most two decimal places")
    return number


def currency(number):
    return float(number.quantize(PAISE, rounding=ROUND_HALF_UP))


def end_of(value):
    """A date-only official deadline remains valid through that date in IST."""
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.max, IST)
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Auction times need a UTC offset")
    return stamp


def check_link(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Auction sources must be HTTPS links")


def price_total(lot, key):
    value = lot["terms"].get(key)
    if value is None or lot["terms"].get("basis") is None:
        return None
    rate = decimal(value, key, minimum=PAISE)
    basis = lot["terms"]["basis"]
    if basis == "lot":
        return rate
    if basis != lot["area_unit"] or lot["area"] is None:
        return None
    return rate * decimal(lot["area"], "area", minimum=PAISE)


def load_catalog(path=None):
    """Apply ordered notice revisions. A new attempt has its own ID."""
    raw = json.loads((path or CATALOG).read_text(encoding="utf-8"))
    records = {}
    for campaign in raw["campaigns"]:
        for item in campaign["lots"]:
            lot = {**campaign["defaults"], **item}
            lot["terms"] = {**campaign["defaults"].get("terms", {}), **item.get("terms", {})}
            lot["campaign"] = campaign["id"]
            lot["issuer"] = campaign["issuer"]
            lot["status"] = lot.get("status", "scheduled")
            lot["history"] = [{
                "id": campaign["id"] + "-notice", "date": campaign["published"],
                "status": lot["status"], "label": "Reviewed notice or record", "source": lot["source"],
            }]
            if lot["id"] in records or lot["land_class"] not in CLASSES:
                raise ValueError("Duplicate attempt ID or unknown land class")
            records[lot["id"]] = lot
    seen = {}
    for event in sorted(raw.get("events", []), key=lambda entry: entry["date"]):
        if event["id"] in seen:
            if event == seen[event["id"]]:
                continue
            raise ValueError("Conflicting versions share an event ID")
        seen[event["id"]] = event
        lot = records[event["attempt"]]
        if event["status"] not in STATUSES:
            raise ValueError("Unrecognized auction status")
        if date.fromisoformat(event["date"]) < date.fromisoformat(lot["history"][-1]["date"]):
            raise ValueError("A revision cannot predate the published notice")
        if set(event.get("changes", {})) - {"start", "end", "deadline", "notes", "reported_bid"}:
            raise ValueError("Unsupported auction amendment field")
        check_link(event["source"])
        lot.update(event.get("changes", {}))
        lot["terms"].update(event.get("terms", {}))
        lot["status"] = event["status"]
        lot["history"].append({
            key: event[key] for key in ("id", "date", "status", "label", "source")
        })
        lot["latest_source"] = event["source"]
    for lot in records.values():
        check_link(lot["source"])
        if lot.get("participation"):
            check_link(lot["participation"])
        if lot["status"] not in STATUSES:
            raise ValueError("Unrecognized auction status")
        start, end = end_of(lot["start"]), end_of(lot["end"])
        if end < start or (lot.get("deadline") and end_of(lot["deadline"]) > end):
            raise ValueError(f"Out-of-order schedule for {lot['id']}")
        previous = lot.get("reoffered_from")
        if previous and (
            previous == lot["id"] or previous not in records or
            records[previous]["parcel_id"] != lot["parcel_id"] or
            end_of(records[previous]["start"]) >= start
        ):
            raise ValueError(f"Invalid reoffer link for {lot['id']}")
        lot["reserve_total"] = price_total(lot, "reserve")
        lot["step_total"] = price_total(lot, "step")
        serial = json.dumps(lot, sort_keys=True, default=str, ensure_ascii=False)
        lot["version"] = sha256(serial.encode()).hexdigest()[:16]
        for key in ("reserve_total", "step_total"):
            if lot[key] is not None:
                lot[key] = currency(lot[key])
    return records, raw["sources"]


def view_of(lot, now=None):
    now = now or datetime.now(IST)
    status = lot["status"]
    stage = "past"
    if status in ACTIVE:
        if now <= end_of(lot["end"]):
            stage = "upcoming"
            if lot.get("deadline") and now > end_of(lot["deadline"]):
                stage = "registration_closed"
        else:
            status = "outcome_unknown"
    if status == "postponed":
        stage = "postponed"
    stale = stage in {"upcoming", "registration_closed"} and (now.date() - date.fromisoformat(lot["checked"])).days > 1
    return {**lot, "status": status, "stage": stage, "source_stale": stale}


def matching_lots(records, filters, now=None):
    lots = [view_of(record, now) for record in records.values()]
    stage = filters.get("stage", "upcoming")
    if stage not in {"upcoming", "all", "past", "registration_closed", "postponed"}:
        raise ValueError("Unknown calendar filter")
    land = filters.get("land_class")
    if land and land not in CLASSES:
        raise ValueError("Unknown land class")
    budget = decimal(filters["max_reserve"], "Reserve budget") if filters.get("max_reserve") else None
    days = {}
    for key in ("from", "to", "registration_by"):
        if filters.get(key):
            days[key] = date.fromisoformat(filters[key])
    if "from" in days and "to" in days and days["from"] > days["to"]:
        raise ValueError("Auction start date must come before the end date")
    query = filters.get("q", "").strip().casefold()

    def matches(lot):
        day = date.fromisoformat(lot["start"][:10])
        deadline = date.fromisoformat(lot["deadline"][:10]) if lot.get("deadline") else None
        return (
            (stage == "all" or stage == lot["stage"]) and
            (not land or land == lot["land_class"]) and
            (not filters.get("issuer") or filters["issuer"] == lot["issuer"]) and
            (not filters.get("tenure") or filters["tenure"] == lot["tenure"]) and
            (not query or query in f"{lot['locality']} {lot['title']}".casefold()) and
            (budget is None or (lot["reserve_total"] is not None and Decimal(str(lot["reserve_total"])) <= budget)) and
            ("from" not in days or day >= days["from"]) and ("to" not in days or day <= days["to"]) and
            ("registration_by" not in days or (deadline is not None and deadline <= days["registration_by"]))
        )

    return sorted(filter(matches, lots), key=lambda lot: (lot["start"], lot["locality"], lot["title"]))


WORKSHEET_FIELDS = {
    "budget": "All-in budget", "registration_cash": "Cash available by registration",
    "first_cash": "Cumulative cash available by first installment",
    "acquisition_cost": "Other acquisition costs", "carrying_cost": "Total carrying costs",
    "exit_price": "Expected resale proceeds", "selling_cost": "Selling costs",
    "holding_months": "Holding period", "required_return": "Required annual return",
}


def bid_ceiling(lot, request):
    """Find the highest viable bid step for a cash purchase with standard payment terms."""
    terms = lot["terms"]
    reserve = price_total(lot, "reserve")
    step = price_total(lot, "step")
    required_terms = {"registration_fee", "deposit", "deposit_treatment", "first_percent", "first_day", "final_day"}
    missing = [label for key, label in WORKSHEET_FIELDS.items() if request.get(key) in ("", None)]
    if reserve is None or step is None or any(terms.get(key) is None for key in required_terms):
        missing.append("Complete published reserve, increment, deposit and installment terms")
    elif terms["deposit_treatment"] != "final_credit":
        missing.append("A verified deposit credit against the final payment")
    if missing:
        return {"status": "insufficient_evidence", "missing": missing, "reserve_total": lot["reserve_total"],
                "step_total": lot["step_total"], "terms_version": lot["version"]}

    inputs = {key: decimal(request[key], label) for key, label in WORKSHEET_FIELDS.items()}
    budget = inputs["budget"]
    early_cash, first_cash = inputs["registration_cash"], inputs["first_cash"]
    if not 0 <= early_cash <= first_cash <= budget:
        raise ValueError("Cash limits must increase from registration to first installment to all-in budget")
    months, annual = inputs["holding_months"], inputs["required_return"]
    if months != int(months) or not 1 <= months <= 600 or annual > 500:
        raise ValueError("Provide 1–600 whole holding months and an annual rate from 0 to 500 percent")
    rate = 1 + annual / 100
    sale_day = months * Decimal(365) / 12
    deposit = decimal(terms["deposit"], "Deposit")
    fee = decimal(terms["registration_fee"], "Registration fee")
    first_percent = decimal(terms["first_percent"], "First installment percentage", maximum=100)
    first_day = decimal(terms["first_day"], "First installment day", maximum=3650)
    final_day = decimal(terms["final_day"], "Final payment day", maximum=3650)
    if not 0 < first_day <= final_day < sale_day:
        raise ValueError("Holding period must extend beyond the final payment")
    if deposit > reserve * (1 - first_percent / 100):
        raise ValueError("Deposit credit exceeds the reserve bid's final installment")
    upfront = fee + deposit
    final_costs = inputs["acquisition_cost"] + inputs["carrying_cost"]
    exit_net = inputs["exit_price"] - inputs["selling_cost"]
    if exit_net < 0:
        raise ValueError("Selling costs exceed the expected resale proceeds")
    discount_first = rate ** (first_day / 365)
    discount_final = rate ** (final_day / 365)
    exit_value = exit_net / (rate ** (sale_day / 365))

    def payments(amount):
        first = (amount * first_percent / 100).quantize(PAISE, rounding=ROUND_CEILING)
        return first, amount - first - deposit + final_costs

    def limit(amount):
        first, final = payments(amount)
        if upfront > early_cash:
            return "registration_cash"
        if upfront + first > first_cash:
            return "first_cash"
        if upfront + first + final > budget:
            return "budget"
        if upfront + first / discount_first + final / discount_final > exit_value:
            return "required_return"
        return None

    def result(status, amount, constraint):
        return {"status": status, "constraint": constraint, "bid_total": currency(amount) if amount is not None else None,
                "reserve_total": lot["reserve_total"], "step_total": lot["step_total"], "terms_version": lot["version"]}

    blocked = limit(reserve)
    if blocked:
        return {**result("below_reserve", None, blocked), "upfront": currency(upfront)}
    low, high = 0, int((budget - reserve) // step)
    while low < high:
        middle = (low + high + 1) // 2
        if limit(reserve + middle * step):
            high = middle - 1
        else:
            low = middle
    amount = reserve + low * step
    first, final = payments(amount)
    return {**result("within_assumptions", amount, limit(amount + step)),
            "bid_rate": currency(amount if terms["basis"] == "lot" else amount / Decimal(str(lot["area"]))),
            "basis": terms["basis"], "upfront": currency(upfront), "deposit": currency(deposit),
            "first_payment": currency(first), "final_payment": currency(final - final_costs),
            "first_day": int(first_day), "final_day": int(final_day),
            "other_costs": currency(final_costs), "all_in": currency(upfront + first + final),
            "net_exit": currency(exit_net), "next_bid_total": currency(amount + step)}
