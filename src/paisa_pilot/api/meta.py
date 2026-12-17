"""About the data: what the dashboard header and the pickers need in one call."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi import APIRouter, Request

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.categoriser import Category
from paisa_pilot.insights.reports import coverage_now, data_up_to, latest_dates
from paisa_pilot.jsonable import as_json
from paisa_pilot.storage.preferences import load_settings
from paisa_pilot.storage.queries import list_accounts

router = APIRouter()


@dataclass(frozen=True)
class _Limit:
    small_purchase_limit_paise: int


@router.get("/meta")
def get_meta(request: Request, conn: ConnDep) -> dict[str, Any]:
    today = date.today()
    settings = load_settings(conn)
    # The same day the calendar stops at (section 7.4), so the header and Home agree.
    up_to = data_up_to(settings, latest_dates(conn, coverage_now(conn, today)))
    days_old = None if up_to is None else (today - up_to).days
    limit = as_json(_Limit(settings.small_purchase_limit_paise))
    return {
        "mode": request.app.state.mode,
        "has_data": up_to is not None,
        "data_up_to": None if up_to is None else up_to.isoformat(),
        "days_old": days_old,
        "stale": days_old is not None and days_old > settings.stale_data_days,
        "accounts": [a.account for a in list_accounts(conn)],
        "categories": [c.value for c in Category],
        "small_purchase_limit_rupees": limit["small_purchase_limit_rupees"],
    }
