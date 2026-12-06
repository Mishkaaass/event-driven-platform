#!/bin/sh
# Executed only by the official entrypoint when the dedicated data volume is empty.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v api_pw="$LAB_API_DB_PASSWORD" -v audit_pw="$LAB_AUDIT_DB_PASSWORD" \
  -v analytics_pw="$LAB_ANALYTICS_DB_PASSWORD" <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CONNECT ON DATABASE eventlab FROM PUBLIC;
CREATE ROLE lab_api LOGIN PASSWORD :'api_pw';
CREATE ROLE lab_audit LOGIN PASSWORD :'audit_pw';
CREATE ROLE lab_analytics LOGIN PASSWORD :'analytics_pw';
GRANT CONNECT ON DATABASE eventlab TO lab_api,lab_audit,lab_analytics;
GRANT USAGE ON SCHEMA public TO lab_api,lab_audit,lab_analytics;
CREATE TABLE audit_events (
  event_id uuid PRIMARY KEY, payload jsonb NOT NULL,
  partition_no integer NOT NULL CHECK (partition_no >= 0), kafka_offset bigint NOT NULL CHECK (kafka_offset >= 0),
  received_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE analytics_events (LIKE audit_events INCLUDING ALL);
CREATE INDEX audit_received_idx ON audit_events (received_at DESC);
CREATE TABLE dead_letters (
  consumer text NOT NULL CHECK (consumer IN ('audit','analytics')),
  partition_no integer NOT NULL, kafka_offset bigint NOT NULL,
  reason text NOT NULL CHECK (reason IN ('invalid_schema_or_key','event_id_conflict')),
  received_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (consumer,partition_no,kafka_offset)
);
CREATE TABLE worker_controls (consumer text PRIMARY KEY, paused boolean NOT NULL DEFAULT false,
  crash_event_id uuid, crash_armed_until timestamptz);
CREATE TABLE lab_schema (version integer PRIMARY KEY CHECK (version = 2));
INSERT INTO lab_schema VALUES (2);
GRANT SELECT ON lab_schema TO lab_api,lab_audit,lab_analytics;
CREATE TABLE worker_state (consumer text PRIMARY KEY, duplicates bigint NOT NULL DEFAULT 0,
  paused boolean NOT NULL DEFAULT false, heartbeat timestamptz,
  commit_gap_crashes bigint NOT NULL DEFAULT 0);
INSERT INTO worker_controls (consumer) VALUES ('audit'),('analytics');
INSERT INTO worker_state (consumer) VALUES ('audit'),('analytics');
GRANT SELECT ON audit_events,analytics_events,dead_letters,worker_controls,worker_state TO lab_api;
GRANT UPDATE (paused,crash_event_id,crash_armed_until) ON worker_controls TO lab_api;
GRANT UPDATE (crash_event_id,crash_armed_until) ON worker_controls TO lab_analytics;
GRANT SELECT,INSERT ON audit_events TO lab_audit;
GRANT SELECT,INSERT ON analytics_events TO lab_analytics;
GRANT SELECT,INSERT ON dead_letters TO lab_audit,lab_analytics;
GRANT SELECT ON worker_controls,worker_state TO lab_audit,lab_analytics;
GRANT UPDATE (duplicates,paused,heartbeat) ON worker_state TO lab_audit,lab_analytics;
GRANT UPDATE (commit_gap_crashes) ON worker_state TO lab_analytics;
ALTER TABLE worker_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE worker_controls ENABLE ROW LEVEL SECURITY;
ALTER TABLE dead_letters ENABLE ROW LEVEL SECURITY;
CREATE POLICY api_state_read ON worker_state FOR SELECT TO lab_api USING (true);
CREATE POLICY api_controls ON worker_controls FOR ALL TO lab_api USING (true) WITH CHECK (true);
CREATE POLICY api_dead_read ON dead_letters FOR SELECT TO lab_api USING (true);
CREATE POLICY own_state ON worker_state TO lab_audit,lab_analytics
  USING ('lab_' || consumer = current_user) WITH CHECK ('lab_' || consumer = current_user);
CREATE POLICY own_controls ON worker_controls FOR SELECT TO lab_audit,lab_analytics
  USING ('lab_' || consumer = current_user);
CREATE POLICY own_crash_arm ON worker_controls FOR UPDATE TO lab_analytics
  USING (consumer = 'analytics') WITH CHECK (consumer = 'analytics');
CREATE POLICY own_dead ON dead_letters TO lab_audit,lab_analytics
  USING ('lab_' || consumer = current_user) WITH CHECK ('lab_' || consumer = current_user);
SQL
