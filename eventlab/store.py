"""PostgreSQL projections. Each worker owns its projection; offsets follow commits."""

import os
from contextlib import contextmanager

from .domain import GROUPS, DeploymentEvent


class EventConflict(Exception):
    """The event ID already exists with a different immutable payload."""


class Store:
    def __init__(self, role):
        if role not in (*GROUPS, "api"):
            raise ValueError("unknown database role")
        self.role = role

    @contextmanager
    def connect(self):
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(host="db", dbname="eventlab", user=f"lab_{self.role}",
                             password=os.environ["LAB_DB_PASSWORD"], connect_timeout=4,
                             options="-c statement_timeout=5000 -c lock_timeout=3000",
                             row_factory=dict_row) as conn:
            yield conn

    def ready(self):
        with self.connect() as conn:
            row = conn.execute("SELECT version FROM lab_schema").fetchone()
            if row is None or row["version"] != 2:
                raise RuntimeError("unsupported lab schema; preserve old data and use a fresh checkout")

    def apply(self, event: DeploymentEvent, partition: int, offset: int) -> tuple[bool, bool]:
        from psycopg import sql
        from psycopg.types.json import Jsonb

        if self.role not in GROUPS:
            raise ValueError("projection write requires a worker role")
        table = sql.Identifier(f"{self.role}_events")
        with self.connect() as conn:
            inserted = conn.execute(
                sql.SQL("INSERT INTO {} (event_id,payload,partition_no,kafka_offset) "
                        "VALUES (%s,%s,%s,%s) ON CONFLICT (event_id) DO NOTHING RETURNING event_id").format(table),
                (event.event_id, Jsonb(event.payload()), partition, offset)
            ).fetchone()
            if inserted is None:
                old = conn.execute(sql.SQL("SELECT payload FROM {} WHERE event_id=%s").format(table),
                                   (event.event_id,)).fetchone()
                if old is None or old["payload"] != event.payload():
                    raise EventConflict("event_id_conflict")
                conn.execute("UPDATE worker_state SET duplicates=duplicates+1 WHERE consumer=%s", (self.role,))
            crash = False
            if inserted is not None and self.role == "analytics":
                row = conn.execute("UPDATE worker_controls SET crash_event_id=NULL,crash_armed_until=NULL "
                                   "WHERE consumer='analytics' AND crash_event_id=%s "
                                   "AND crash_armed_until>now() RETURNING consumer",
                                   (event.event_id,)).fetchone()
                if row is not None:
                    conn.execute("UPDATE worker_state SET commit_gap_crashes=commit_gap_crashes+1 "
                                 "WHERE consumer='analytics'")
                    crash = True
            # Context exit commits row, consumed arm, and crash marker together.
            return inserted is not None, crash

    def arm_commit_gap(self, event_id):
        if self.role != "api":
            raise ValueError("API role required")
        with self.connect() as conn:
            row = conn.execute("""UPDATE worker_controls c SET crash_event_id=%s,crash_armed_until=now()+interval '120 seconds'
                FROM worker_state s WHERE c.consumer='analytics' AND s.consumer=c.consumer
                AND (c.crash_event_id IS NULL OR c.crash_armed_until<=now())
                AND NOT c.paused AND NOT s.paused
                AND s.heartbeat > now()-interval '15 seconds' RETURNING c.consumer""", (event_id,)).fetchone()
            return row is not None

    def disarm_commit_gap(self, event_id):
        if self.role != "api":
            raise ValueError("API role required")
        with self.connect() as conn:
            conn.execute("UPDATE worker_controls SET crash_event_id=NULL,crash_armed_until=NULL "
                         "WHERE consumer='analytics' AND crash_event_id=%s", (event_id,))

    def recorded_dlq(self, metadata: dict) -> bool:
        with self.connect() as conn:
            return conn.execute("SELECT 1 FROM dead_letters WHERE consumer=%s AND partition_no=%s AND kafka_offset=%s",
                                (self.role, metadata["partition"], metadata["offset"])).fetchone() is not None

    def record_dlq(self, metadata: dict):
        with self.connect() as conn:
            conn.execute("INSERT INTO dead_letters (consumer,partition_no,kafka_offset,reason) "
                         "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                         (self.role, metadata["partition"], metadata["offset"], metadata["reason"]))

    def heartbeat(self, paused: bool) -> bool:
        with self.connect() as conn:
            conn.execute("UPDATE worker_state SET heartbeat=now(), paused=%s WHERE consumer=%s", (paused, self.role))
            row = conn.execute("SELECT paused FROM worker_controls WHERE consumer=%s", (self.role,)).fetchone()
            return bool(row["paused"])

    def set_pause(self, group: str, paused: bool):
        if group not in GROUPS:
            raise ValueError("unknown consumer")
        with self.connect() as conn:
            conn.execute("UPDATE worker_controls SET paused=%s WHERE consumer=%s", (paused, group))

    def event(self, event_id):
        with self.connect() as conn:
            row = conn.execute("SELECT payload FROM audit_events WHERE event_id=%s", (event_id,)).fetchone()
            return DeploymentEvent.model_validate(row["payload"]) if row else None

    def snapshot(self):
        with self.connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            counts = conn.execute("SELECT (SELECT count(*) FROM audit_events) AS audit, "
                                  "(SELECT count(*) FROM analytics_events) AS analytics, "
                                  "(SELECT count(*) FROM dead_letters) AS dlq").fetchone()
            # Metrics represent all unique event IDs, not a reconstructed deployment lifecycle.
            summary = conn.execute("""SELECT count(*) FILTER (WHERE payload->>'event_type'='deployment.succeeded') AS succeeded,
                    count(*) FILTER (WHERE payload->>'event_type'='deployment.failed') AS failed,
                    count(*) FILTER (WHERE payload->>'event_type'='deployment.started') AS started,
                    count(*) FILTER (WHERE payload->>'event_type'='deployment.rolled_back') AS rolled_back,
                    count(DISTINCT payload->>'deployment_id') AS deployments,
                    round(avg((payload->>'duration_ms')::numeric),1)::float AS avg_duration_ms
                    FROM analytics_events""").fetchone()
            services = conn.execute("""SELECT payload->>'service' AS service, count(*) AS events,
                    count(*) FILTER (WHERE payload->>'event_type'='deployment.succeeded') AS succeeded,
                    count(*) FILTER (WHERE payload->>'event_type'='deployment.failed') AS failed
                    FROM analytics_events GROUP BY 1 ORDER BY 1""").fetchall()
            audit = conn.execute("SELECT payload,partition_no AS partition,kafka_offset AS offset,received_at "
                                 "FROM audit_events ORDER BY received_at DESC,event_id DESC LIMIT 60").fetchall()
            dead = conn.execute("SELECT consumer,partition_no AS partition,kafka_offset AS offset,reason,received_at "
                                "FROM dead_letters ORDER BY received_at DESC LIMIT 30").fetchall()
            workers = conn.execute("""SELECT s.consumer,s.duplicates,s.paused,c.paused AS pause_requested,
                    s.commit_gap_crashes, coalesce(c.crash_armed_until>now(),false) AS commit_gap_armed,
                    coalesce(s.heartbeat > now()-interval '15 seconds',false) AS online,s.heartbeat
                    FROM worker_state s JOIN worker_controls c USING (consumer) ORDER BY s.consumer""").fetchall()
            return {"counts": counts, "analytics": summary, "services": services,
                    "audit": audit, "dead_letters": dead, "workers": workers}
