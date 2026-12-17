"""Insights for the dashboard. Money goes out as rupee text, rates as percent text.

The only write here is dismissing an odd-charge alert."""

import re
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response, status

from paisa_pilot.api.deps import ConnDep, WriterDep
from paisa_pilot.insights.paragraph import write_paragraph
from paisa_pilot.insights.reports import (
    calendar_of,
    coverage_now,
    emergency_now,
    forecast_now,
    odd_charges_now,
    recurring_now,
    spending_now,
    summary_of,
    trend_of,
)
from paisa_pilot.jsonable import as_json
from paisa_pilot.storage.loans import dismiss

router = APIRouter(prefix="/insights")

MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def parse_month(text: str) -> date:
    match = MONTH.match(text)
    if match is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "use a month like 2026-11")
    return date(int(match[1]), int(match[2]), 1)


@router.get("/spending")
def get_spending(conn: ConnDep) -> dict[str, Any]:
    month = spending_now(conn, date.today())
    if month is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no transactions yet")
    return as_json(month)


@router.get("/coverage")
def get_coverage(conn: ConnDep) -> list[dict[str, Any]]:
    return as_json(coverage_now(conn, date.today()))


@router.get("/summary/{month}")
def get_summary(
    month: str, conn: ConnDep, writer: WriterDep, paragraph: bool = False
) -> dict[str, Any]:
    first_day = parse_month(month)
    summary = summary_of(conn, first_day, date.today())
    if summary is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no transactions in {month}")
    if not paragraph:
        written = {"text": None, "status": "not_requested"}
    elif writer is None:
        written = {"text": None, "status": "not_configured"}
    else:
        try:
            result = write_paragraph(summary, writer)
            written = {"text": result.text, "status": result.status}
        except Exception:  # the model being down must not hide the computed numbers
            written = {"text": None, "status": "failed"}
    return {**as_json(summary), "paragraph": written}


@router.get("/subscriptions")
def get_subscriptions(conn: ConnDep) -> dict[str, Any]:
    report = recurring_now(conn, date.today())
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no transactions yet")
    return as_json(report)


@router.get("/odd-charges")
def get_odd_charges(conn: ConnDep) -> list[dict[str, Any]]:
    return as_json(odd_charges_now(conn, date.today()))


@router.post("/odd-charges/{key}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_odd_charge(key: str, conn: ConnDep) -> Response:
    if key not in {alert.key for alert in odd_charges_now(conn, date.today())}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such alert")
    dismiss(conn, key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/emergency-cover")
def get_emergency_cover(conn: ConnDep) -> dict[str, Any]:
    cover = emergency_now(conn, date.today())
    if cover is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no transactions yet")
    return as_json(cover)


@router.get("/forecast")
def get_forecast(conn: ConnDep) -> dict[str, Any]:
    result = forecast_now(conn, date.today())
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no transactions yet")
    return as_json(result)


@router.get("/calendar/{month}")
def get_calendar(month: str, conn: ConnDep) -> dict[str, Any]:
    first_day = parse_month(month)
    result = calendar_of(conn, first_day, date.today())
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no statements cover {month}")
    return as_json(result)


@router.get("/trend")
def get_trend(conn: ConnDep, months: int = Query(6, ge=1, le=12)) -> dict[str, Any]:
    return {"months": as_json(trend_of(conn, date.today(), months))}
