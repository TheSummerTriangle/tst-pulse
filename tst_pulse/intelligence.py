"""Conservative quota states and forecasts. Percentages never rank providers."""
from datetime import datetime
from statistics import median


def forecast(points, used, now, reset):
    if used is None or used >= 100 or len(points) < 5 or not reset:
        return None
    cycle = [(t, v) for t, v, r in points if r and abs(r - reset) <= 90]
    if len(cycle) < 5 or now - cycle[-1][0] > 360 or abs(cycle[-1][1] - used) > 0.01:
        return None
    span = cycle[-1][0] - cycle[0][0]
    gaps = [b[0] - a[0] for a, b in zip(cycle, cycle[1:])]
    if span < 1200 or min(gaps) <= 0 or max(gaps) > max(900, 3 * median(gaps)):
        return None
    if any(b[1] < a[1] for a, b in zip(cycle, cycle[1:])) or cycle[-1][1] - cycle[0][1] < 3:
        return None
    slope = (cycle[-1][1] - cycle[0][1]) / span
    seconds = (100 - used) / slope
    if seconds > min(3 * span, reset - now):
        return None
    return round(seconds)


def assess(view, now, budget=None):
    windows = view["windows"]
    if view["connection"] not in ("connected", "demo", "manual"):
        return ("Disconnected", "Check the provider connection.") if view["error"] else ("Unknown", "Awaiting a usage reading.")
    exhausted = [row for row in windows if row["freshness"] in ("live", "demo") and row["used"] >= 100]
    if exhausted:
        resets = [row["reset_at"] for row in exhausted]
        soon = all(value and 0 < datetime.fromisoformat(value).timestamp() - now <= 1800 for value in resets)
        return ("Reset soon" if soon else "Exhausted", ", ".join(row["name"] for row in exhausted) + " quota used.")
    if windows:
        if any(row["freshness"] not in ("live", "demo") for row in windows):
            return "Unknown", "A quota window is stale or unavailable."
        if any(row["used"] >= 75 for row in windows):
            return "Approaching limit", "At least one applicable window is at 75% or higher."
        return "Available", "Every reported quota window has allowance."
    if view["id"].partition(":")[0] in ("router-credits", "copilot"):
        return "Unknown", "Billing reports do not confirm inference availability."
    metrics = [row for row in view["metrics"] if row["freshness"] in ("live", "demo")]
    if not metrics:
        return "Unknown", "Awaiting fresh measurements."
    if view.get("available") is False and view["kind"] == "prepaid":
        return "Exhausted", "The provider reports that the balance is unavailable."
    budgets = [row["value"] for row in metrics if row["kind"] in ("balance", "budget")]
    if budgets and min(budgets) <= 0:
        return "Exhausted", "No reported balance or budget remains."
    spend = [row["value"] for row in metrics if row["kind"] == "spend" and row["unit"] == "usd"]
    if type(budget) in (int, float) and budget > 0 and spend:
        if max(spend) >= budget:
            return "Exhausted", "Your configured spending budget has been reached."
        if max(spend) >= 0.75 * budget:
            return "Approaching limit", "Spending is at least 75% of your budget."
        return "Available", "Reported spending is below your budget."
    if view["kind"] == "local" and view.get("available") is True:
        return "Available", "Your local monitor reports inference available."
    if budgets and min(budgets) > 0:
        return "Available", "A positive balance or budget is reported."
    return "Unknown", "Availability is unconfirmed."


def recommend(views, preferred=None):
    available = [view for view in views if view["health"] in ("Available", "Approaching limit")]
    for view in available:
        if view["id"] == preferred:
            return f'Recommended: {view["name"]} (preferred). {view["reason"]}'
    for health in ("Available", "Approaching limit"):
        for view in available:
            if view["health"] == health:
                return f'Recommended: {view["name"]}. {view["reason"]}'
    return "No provider has confirmed allowance."
