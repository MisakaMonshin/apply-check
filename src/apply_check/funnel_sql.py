"""SQLite in-memory funnel analysis with window-function deduplication and 7-day maturity."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

SOURCE_CHANNELS = ("search", "referral", "campus_portal")
ROLE_TRACKS = ("ai_pm", "test_dev", "data_analysis")
SEVEN_DAYS_SECONDS = 604800

FUNNEL_SQL_QUERY = """WITH dedup_events AS (
    SELECT
        event_id,
        user_id,
        job_id,
        batch_id,
        source_channel,
        role_track,
        event_type,
        event_ts,
        ROW_NUMBER() OVER (
            PARTITION BY user_id, job_id, batch_id, event_type
            ORDER BY event_ts ASC, event_id ASC
        ) AS rn
    FROM funnel_events
),
clean_events AS (
    SELECT
        user_id,
        job_id,
        batch_id,
        source_channel,
        role_track,
        event_type,
        event_ts,
        CAST(strftime('%s', event_ts) AS INTEGER) AS event_epoch
    FROM dedup_events
    WHERE rn = 1
),
funnel_steps AS (
    SELECT
        user_id,
        job_id,
        batch_id,
        MAX(source_channel) AS source_channel,
        MAX(role_track) AS role_track,
        MAX(CASE WHEN event_type = 'view' THEN event_epoch END) AS view_epoch,
        MAX(CASE WHEN event_type = 'view' THEN event_ts END) AS view_ts,
        MAX(CASE WHEN event_type = 'check' THEN event_epoch END) AS check_epoch,
        MAX(CASE WHEN event_type = 'check' THEN event_ts END) AS check_ts,
        MAX(CASE WHEN event_type = 'save' THEN event_epoch END) AS save_epoch,
        MAX(CASE WHEN event_type = 'save' THEN event_ts END) AS save_ts,
        MAX(CASE WHEN event_type = 'submit' THEN event_epoch END) AS submit_epoch,
        MAX(CASE WHEN event_type = 'submit' THEN event_ts END) AS submit_ts,
        MAX(CASE WHEN event_type = 'advance' THEN event_epoch END) AS advance_epoch,
        MAX(CASE WHEN event_type = 'advance' THEN event_ts END) AS advance_ts
    FROM clean_events
    GROUP BY user_id, job_id, batch_id
),
step_flags AS (
    SELECT
        *,
        CASE
            WHEN view_epoch IS NOT NULL AND check_epoch IS NOT NULL AND check_epoch < view_epoch THEN 1
            WHEN view_epoch IS NOT NULL AND submit_epoch IS NOT NULL AND submit_epoch < view_epoch THEN 1
            WHEN view_epoch IS NOT NULL AND advance_epoch IS NOT NULL AND advance_epoch < view_epoch THEN 1
            WHEN check_epoch IS NOT NULL AND submit_epoch IS NOT NULL AND submit_epoch < check_epoch THEN 1
            WHEN check_epoch IS NOT NULL AND advance_epoch IS NOT NULL AND advance_epoch < check_epoch THEN 1
            WHEN submit_epoch IS NOT NULL AND advance_epoch IS NOT NULL AND advance_epoch < submit_epoch THEN 1
            WHEN save_epoch IS NOT NULL AND check_epoch IS NOT NULL AND save_epoch < check_epoch THEN 1
            WHEN save_epoch IS NOT NULL AND submit_epoch IS NOT NULL AND save_epoch > submit_epoch THEN 1
            ELSE 0
        END AS order_anomaly
    FROM funnel_steps
)
SELECT
    user_id,
    job_id,
    batch_id,
    source_channel,
    role_track,
    view_ts,
    check_ts,
    save_ts,
    submit_ts,
    advance_ts,
    view_epoch,
    check_epoch,
    save_epoch,
    submit_epoch,
    advance_epoch,
    order_anomaly
FROM step_flags
ORDER BY user_id, job_id, batch_id;"""


def _rate(num: int, den: int) -> dict[str, Any]:
    return {"num": num, "den": den, "rate": None if den == 0 else num / den}


def _calc_group_stats(group_rows: list[dict[str, Any]], as_of_epoch: int) -> dict[str, Any]:
    view_count = check_count = save_count = submit_count = advance_count = 0
    mature_submit_count = mature_advance_count = 0
    order_anomaly_count = 0

    for r in group_rows:
        if r["order_anomaly"] == 1:
            order_anomaly_count += 1
            continue
        ve = r["view_epoch"]
        ce = r["check_epoch"]
        se = r["save_epoch"]
        sube = r["submit_epoch"]
        ae = r["advance_epoch"]

        valid_view = ve is not None
        valid_check = valid_view and ce is not None
        valid_save = valid_check and se is not None and se >= ce
        valid_submit = valid_check and sube is not None
        valid_advance = valid_submit and ae is not None

        if valid_view:
            view_count += 1
        if valid_check:
            check_count += 1
        if valid_save:
            save_count += 1
        if valid_submit:
            submit_count += 1
        if valid_advance:
            advance_count += 1
        if valid_submit and (as_of_epoch - sube >= SEVEN_DAYS_SECONDS):
            mature_submit_count += 1
            if valid_advance and 0 <= (ae - sube) <= SEVEN_DAYS_SECONDS:
                mature_advance_count += 1

    return {
        "view_count": view_count,
        "check_count": check_count,
        "save_count": save_count,
        "submit_count": submit_count,
        "advance_count": advance_count,
        "view_to_check_rate": _rate(check_count, view_count),
        "check_to_save_rate": _rate(save_count, check_count),
        "check_to_submit_rate": _rate(submit_count, check_count),
        "view_to_check_drop_count": view_count - check_count,
        "check_to_submit_drop_count": check_count - submit_count,
        "mature_submit_count": mature_submit_count,
        "immature_excluded_count": submit_count - mature_submit_count,
        "7d_advance_rate": _rate(mature_advance_count, mature_submit_count),
        "order_anomaly_count": order_anomaly_count,
    }


def _anomaly_reasons(row: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    ve = row["view_epoch"]
    ce = row["check_epoch"]
    se = row["save_epoch"]
    sube = row["submit_epoch"]
    ae = row["advance_epoch"]
    checks = [
        (ve, ce, "check_before_view"),
        (ve, sube, "submit_before_view"),
        (ve, ae, "advance_before_view"),
        (ce, sube, "submit_before_check"),
        (ce, ae, "advance_before_check"),
        (sube, ae, "advance_before_submit"),
        (ce, se, "save_before_check"),
        (se, sube, "save_after_submit"),
    ]
    for earlier, later, label in checks:
        if earlier is not None and later is not None and later < earlier:
            reasons.append(label)
    return reasons


def build_funnel_report(funnel_events: dict[str, Any]) -> dict[str, Any]:
    """Run in-memory SQLite funnel analysis and return structured metrics and anomalies."""
    as_of_ts = funnel_events["as_of_ts"]
    as_of_epoch = int(
        datetime.strptime(as_of_ts, "%Y-%m-%dT%H:%M:%SZ")
        .replace(tzinfo=timezone.utc)
        .timestamp()
    )
    events = funnel_events["events"]

    conn = sqlite3.connect(":memory:")
    try:
        cur = conn.cursor()
        cur.execute(
            """CREATE TABLE funnel_events (
                event_id TEXT NOT NULL PRIMARY KEY,
                user_id TEXT NOT NULL,
                job_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                source_channel TEXT NOT NULL,
                role_track TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_ts TEXT NOT NULL
            )"""
        )
        cur.execute(
            """CREATE INDEX idx_funnel_dedup
               ON funnel_events (user_id, job_id, batch_id, event_type, event_ts, event_id)"""
        )
        if events:
            cur.executemany(
                """INSERT INTO funnel_events (
                    event_id, user_id, job_id, batch_id,
                    source_channel, role_track, event_type, event_ts
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        e["event_id"], e["user_id"], e["job_id"], e["batch_id"],
                        e["source_channel"], e["role_track"], e["event_type"], e["event_ts"],
                    )
                    for e in events
                ],
            )
        conn.commit()
        cur.execute(FUNNEL_SQL_QUERY)
        cols = [d[0] for d in cur.description]
        step_rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()

    anomalies = [
        {
            "user_id": r["user_id"],
            "job_id": r["job_id"],
            "batch_id": r["batch_id"],
            "reasons": _anomaly_reasons(r),
        }
        for r in step_rows
        if r["order_anomaly"] == 1
    ]

    overall = _calc_group_stats(step_rows, as_of_epoch)
    by_source_channel = {
        ch: _calc_group_stats([r for r in step_rows if r["source_channel"] == ch], as_of_epoch)
        for ch in SOURCE_CHANNELS
    }
    by_role_track = {
        tr: _calc_group_stats([r for r in step_rows if r["role_track"] == tr], as_of_epoch)
        for tr in ROLE_TRACKS
    }

    return {
        "as_of_ts": as_of_ts,
        "overall": overall,
        "by_source_channel": by_source_channel,
        "by_role_track": by_role_track,
        "anomalies": anomalies,
    }
