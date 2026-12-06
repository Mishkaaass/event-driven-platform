"use strict";

const $ = id => document.getElementById(id);
const pages = {
  overview: ["Overview", "Stream overview", "Track event delivery, consumer progress and operational health."],
  producer: ["Producer", "Deployment producer", "Publish a synthetic deployment lifecycle and inspect the broker acknowledgment."],
  audit: ["Event explorer", "Event explorer", "Inspect durable records, their immutable envelopes and replay behavior."],
  analytics: ["Analytics", "Deployment analytics", "Inspect the independent analytics projection and broker offsets."],
  reliability: ["Reliability", "Reliability operations", "Control local consumers and investigate real failure evidence."],
  learn: ["Learning lab", "Learning lab", "Understand distributed systems through controlled experiments on your own broker."]
};
let token = "", session = 0, snapshot = null, timer = null, polling = false;
let pending = [], receipts = [], busy = false, loginBusy = false, fresh = false, refreshNotice = false;
const PAGE_SIZE = 12;
let auditPage = 0, auditSignature = "", inspectorTrigger = null, controlSignature = "";
const auditCache = new Map();
let stateRequest = 0, appliedRequest = 0;
let lessonIndex = 0, lessonResults = new Map(), answer = null;
const text = (id, value) => { $(id).textContent = value ?? "—"; };
const n = value => value === null || value === undefined ? "—" : Number(value).toLocaleString();
function element(tag, value, cls) {
  const e = document.createElement(tag);
  if (value !== undefined) e.textContent = String(value);
  if (cls) e.className = cls;
  return e;
}
function date(value) {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.valueOf()) ? "—" : d.toLocaleString();
}
function show(view) {
  if (!Object.hasOwn(pages, view)) return;
  document.querySelectorAll(".view").forEach(e => { e.hidden = e.id !== `view-${view}`; });
  document.querySelectorAll(".nav").forEach(e => {
    e.classList.toggle("active", e.dataset.view === view);
    if (e.dataset.view === view) e.setAttribute("aria-current", "page");
    else e.removeAttribute("aria-current");
  });
  text("breadcrumb-view", pages[view][0]);
  text("page-title", pages[view][1]);
  text("page-description", pages[view][2]);
}
function notice(msg, error = false) {
  refreshNotice = false;
  text("notice-message", msg);
  $("notice").classList.toggle("error", error);
  $("notice").hidden = false;
}
function status(msg, cls) {
  text("connection", msg);
  $("connection").className = `pill ${cls}`;
}
function requireSession(id) {
  if (!token || session !== id) throw new Error("Session changed. Reconnect and inspect the lab before retrying.");
}
async function api(path, body, method = "GET", id = session) {
  requireSession(id);
  const response = await fetch(path, {
    method,
    headers: { Authorization: `Bearer ${token}`, ...(body !== undefined ? {"Content-Type": "application/json"} : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store", signal: AbortSignal.timeout(30000)
  });
  requireSession(id);
  if (response.status === 401) {
    logout();
    const message = "Access token rejected. Reconnect; if a drill was running, inspect Reliability and resume any paused consumer.";
    notice(message, true);
    throw new Error(message);
  }
  if (!response.ok) {
    throw new Error(method === "GET" ? `Data unavailable (${response.status}).` :
      `Write not confirmed (${response.status}). Inspect the evidence before retrying the same event ID.`);
  }
  const data = await response.json();
  requireSession(id);
  return data;
}
function worker(s, name) { return s?.workers?.find(w => w.consumer === name); }
function group(s, name) { return s?.broker?.groups?.[name]; }
function online(s, name) {
  const w = worker(s, name);
  return !!w?.online && !w.paused && !w.pause_requested && !w.commit_gap_armed;
}
function canWrite() { return !!token && fresh && !!snapshot?.broker?.available && !busy; }
function syncControls() {
  $("disconnect").disabled = busy;
  $("refresh").disabled = busy || polling || loginBusy || !token;
  $("publish").disabled = !canWrite() || pending.length > 0;
  $("retry").disabled = !canWrite() || !pending.length;
  $("poison").disabled = !canWrite();
  $("commit-gap").disabled = !canWrite() || !online(snapshot, "analytics");
  document.querySelectorAll("[data-mutation]").forEach(e => {
    // Resume may be needed even when the broker is unavailable. Do not act on stale state.
    e.disabled = e.dataset.mutation === "control" ? busy || !token || !fresh : !canWrite();
  });
  document.querySelectorAll("#lesson-list button, #lesson-prediction input, #lesson-next").forEach(e => { e.disabled = busy; });
  $("lesson-run").disabled = !canWrite() || answer === null || pending.length > 0;
}
function logout() {
  session += 1;
  token = "";
  snapshot = null; fresh = false; refreshNotice = false;
  clearInspector(); auditPage = 0; auditSignature = ""; controlSignature = ""; auditCache.clear();
  pending = []; receipts = []; busy = false; polling = false; loginBusy = false;
  lessonResults.clear(); lessonIndex = 0; answer = null;
  clearTimeout(timer); timer = null;
  $("workspace").hidden = true;
  $("login").hidden = false;
  $("disconnect").hidden = true; $("refresh").hidden = true;
  $("login-form").querySelector("button").disabled = false;
  $("token").value = ""; $("audit-filter").value = ""; $("audit-type").value = "";
  text("audit-count", "Waiting for data"); text("audit-page", "Page 1 of 1");
  $("audit-prev").disabled = $("audit-next").disabled = true;
  $("notice").hidden = true; text("notice-message", "");
  ["groups", "controls", "recent", "audit-table", "outcomes", "by-service", "offsets", "dead-table"].forEach(id => $(id).replaceChildren());
  ["kpi-audit", "kpi-analytics", "kpi-success", "kpi-dlq", "distinct", "ratio", "avg-duration", "rolled-back", "audit-node", "analytics-node", "gap-count", "gap-duplicates", "broker-dlq", "gap-state"].forEach(id => text(id, "—"));
  text("broker-state", "Unknown"); $("broker-state").className = "pill";
  text("freshness", "Waiting for data"); text("receipt", "No event published in this session.");
  status("Not connected", "muted"); show("overview"); renderLesson(); syncControls();
}
function schedule() {
  clearTimeout(timer);
  if (token) timer = setTimeout(refresh, 3500);
}
async function loadState(id = session) {
  const request = ++stateRequest;
  let next;
  try { next = await api("/api/state", undefined, "GET", id); }
  catch (e) {
    if (session === id && request >= appliedRequest) {
      appliedRequest = request; fresh = false;
      status("Data unavailable", "bad"); text("freshness", "Last values may be stale"); syncControls();
    }
    throw e;
  }
  requireSession(id);
  if (request >= appliedRequest) {
    appliedRequest = request;
    snapshot = next; fresh = true;
    render(next);
    status(next.broker.available ? "Connected · Live" : "Broker unavailable", next.broker.available ? "ok" : "warn");
    text("freshness", `Updated ${new Date().toLocaleTimeString()}`);
  }
  return next;
}
async function refresh() {
  if (!token || busy || polling || loginBusy) { schedule(); return; }
  const id = session;
  polling = true; syncControls();
  try {
    await loadState(id);
    if (session === id && refreshNotice) notice("Live data restored.");
  } catch (e) {
    if (session === id) { notice(e.message, true); refreshNotice = true; }
  } finally {
    if (session === id) { polling = false; syncControls(); schedule(); }
  }
}
function tableRow(row) {
  const tr = element("tr");
  for (const value of row) {
    const td = element("td");
    if (value instanceof Node) td.append(value); else td.textContent = value ?? "—";
    tr.append(td);
  }
  return tr;
}
function emptyRow(columns, message) {
  const tr = element("tr"), td = element("td", message, "muted");
  td.colSpan = columns; tr.append(td); return tr;
}
function fillTable(id, rows, columns) {
  $(id).replaceChildren(...(rows.length ? rows.map(tableRow) : [emptyRow(columns, "No records yet.")]));
}
function clearInspector() {
  inspectorTrigger = null;
  const dialog = $("event-inspector");
  if (dialog.open) dialog.close();
  ["inspector-title", "inspect-topic", "inspect-position", "inspect-observed", "inspect-id", "inspect-key", "inspect-service", "selected", "copy-status"].forEach(id => text(id, ""));
}
function inspectEvent(row, trigger) {
  if (!token) return;
  const p = row.payload;
  inspectorTrigger = trigger;
  text("inspector-title", p.event_type.replace("deployment.", "Deployment ").replaceAll("_", " "));
  text("inspect-topic", snapshot?.broker?.topic ?? "deployments.v1");
  text("inspect-position", `${row.partition} / ${row.offset}`);
  text("inspect-observed", date(row.received_at));
  text("inspect-id", p.event_id); text("inspect-key", p.deployment_id);
  text("inspect-service", `${p.service} / ${p.environment}`);
  text("selected", JSON.stringify(p, null, 2)); text("copy-status", "");
  const dialog = $("event-inspector");
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0; $("close-inspector").focus();
}
function auditRows(records, full) {
  return records.map(row => {
    const p = row.payload, type = p.event_type.replace("deployment.", "");
    const name = element("div");
    name.append(element("span", type.replaceAll("_", " "), `event-label ${type}`));
    if (full) name.append(element("small", p.event_id), element("small", `deployment ${p.deployment_id}`));
    const cells = [name, p.service, `${row.partition} / ${row.offset}`, p.revision, date(row.received_at)];
    if (full) {
      const actions = element("div", undefined, "table-actions"), inspect = element("button", "Inspect", "secondary"), replay = element("button", "Replay", "secondary");
      inspect.type = replay.type = "button";
      inspect.setAttribute("aria-haspopup", "dialog");
      replay.dataset.mutation = "true";
      inspect.addEventListener("click", () => inspectEvent(row, inspect));
      replay.addEventListener("click", () => { if (canWrite()) action(async id => {
        const r = await api(`/api/replay/${p.event_id}`, undefined, "POST", id);
        assert(r.acknowledged === true && r.event_id === p.event_id && validPosition(r.position), "Replay acknowledgment not verified. Check the live evidence before retrying.");
        notice(`Replayed original event at partition ${r.position.partition}, offset ${r.position.offset} (original ${row.partition}/${row.offset}). Compare duplicate counters.`);
      }); });
      actions.append(inspect, replay); cells.push(actions);
    }
    return cells;
  });
}
function renderAudit() {
  if (!snapshot) return;
  const filter = $("audit-filter").value.trim().toLowerCase(), kind = $("audit-type").value;
  const records = snapshot.audit.filter(r => (!kind || r.payload.event_type === kind) &&
    [r.payload.service, r.payload.event_id, r.payload.deployment_id, r.payload.event_type, r.payload.revision, r.payload.environment].some(v => v.toLowerCase().includes(filter)));
  const pages = Math.max(1, Math.ceil(records.length / PAGE_SIZE));
  auditPage = Math.min(Math.max(0, auditPage), pages - 1);
  const start = auditPage * PAGE_SIZE, visible = records.slice(start, start + PAGE_SIZE);
  text("audit-count", records.length ? `Showing ${start+1}–${start+visible.length} of ${records.length} matching · ${snapshot.audit.length} recent` : `0 matching · ${snapshot.audit.length} recent`);
  text("audit-page", `Page ${auditPage+1} of ${pages}`);
  $("audit-prev").disabled = auditPage === 0;
  $("audit-next").disabled = auditPage+1 >= pages;
  // Preserve actual button DOM nodes across unchanged polls and incremental arrivals.
  const signature = JSON.stringify([visible, filter, kind, snapshot.audit.length]);
  if (signature === auditSignature) { syncControls(); return; }
  auditSignature = signature;
  const tbody = $("audit-table"), keep = new Set(), desired = [];
  for (const row of visible) {
    const key = row.payload.event_id, value = JSON.stringify(row);
    let item = auditCache.get(key);
    if (!item || item.value !== value) {
      item = {value, node: tableRow(auditRows([row],true)[0])};
      auditCache.set(key,item);
    }
    keep.add(key); desired.push(item.node);
  }
  for (const key of auditCache.keys()) if (!keep.has(key)) auditCache.delete(key);
  if (!desired.length) tbody.replaceChildren(emptyRow(6,snapshot.audit.length ? "No matching events. Change the filters." : "No events yet. Publish a lifecycle to get started."));
  else {
    const nodes = new Set(desired);
    for (const tr of [...tbody.children]) if (!nodes.has(tr)) tr.remove();
    for (const [i,tr] of desired.entries()) if (tbody.children[i] !== tr) tbody.insertBefore(tr,tbody.children[i] ?? null);
  }
  syncControls();
}
function workerRow(w, g, controls) {
  const row = element("div", undefined, "group"), left = element("div"), right = element("div", undefined, "right");
  left.append(element("b", `${w.consumer[0].toUpperCase()}${w.consumer.slice(1)}`),
    element("small", `${n(w.duplicates)} duplicate deliveries · ${w.online ? "heartbeat active" : "offline"}`));
  right.append(element("span", g?.lag == null ? "Lag unknown" : `Lag ${n(g.lag)}`, "lag"));
  const current = w.online ? (w.paused ? "Paused" : w.pause_requested ? "Pausing…" : "Running") : "Offline";
  right.append(element("span", current, `pill ${w.online ? (w.paused || w.pause_requested ? "warn" : "ok") : "bad"}`));
  if (controls) {
    const button = element("button", w.pause_requested ? "Resume" : "Pause", "secondary");
    button.dataset.mutation = "control"; button.type = "button";
    button.addEventListener("click", () => action(async id => {
      await api(`/api/consumers/${w.consumer}/pause`, {paused: !w.pause_requested}, "POST", id);
      notice(`${w.consumer}: pause state requested; wait for the next worker heartbeat.`);
    }));
    right.append(button);
  }
  row.append(left, right); return row;
}
function bars(id, entries) {
  const parent = $(id); parent.replaceChildren();
  if (!entries.length) { parent.append(element("p", "No processed events yet.")); return; }
  const max = Math.max(1, ...entries.map(e => e[1]));
  for (const [name, value] of entries) {
    const row = element("div", undefined, "bar-row"), bar = element("progress");
    bar.max = max; bar.value = value; bar.setAttribute("aria-label", name);
    row.append(element("span", name), element("b", n(value)), bar); parent.append(row);
  }
}
function render(s) {
  const {counts, analytics, broker, workers} = s;
  const aw = worker(s, "analytics");
  text("gap-count", n(aw?.commit_gap_crashes)); text("gap-duplicates", n(aw?.duplicates));
  text("gap-state", aw?.commit_gap_armed ? "Armed" : aw?.online ? "Ready" : "Offline");
  text("broker-dlq", n(broker.dlq_records)); text("kpi-audit", n(counts.audit));
  text("kpi-analytics", n(counts.analytics)); text("kpi-success", n(analytics.succeeded)); text("kpi-dlq", n(counts.dlq));
  text("distinct", n(analytics.deployments));
  const denominator = analytics.succeeded + analytics.failed;
  text("ratio", denominator ? `${(analytics.succeeded / denominator * 100).toFixed(1)}%` : "—");
  text("avg-duration", analytics.avg_duration_ms === null ? "—" : `${n(analytics.avg_duration_ms)} ms`);
  text("rolled-back", n(analytics.rolled_back));
  text("broker-state", broker.available ? "Broker reachable" : "Broker unavailable");
  $("broker-state").className = `pill ${broker.available ? "ok" : "bad"}`;
  $("groups").replaceChildren(...workers.map(w => workerRow(w, group(s,w.consumer), false)));
  // Avoid replacing pause/resume buttons on each heartbeat-only refresh.
  const controlState = JSON.stringify(workers.map(w => [w.consumer,w.online,w.paused,w.pause_requested,w.duplicates,group(s,w.consumer)?.lag]));
  if (controlState !== controlSignature) {
    controlSignature = controlState;
    $("controls").replaceChildren(...workers.map(w => workerRow(w, group(s,w.consumer), true)));
  }
  for (const w of workers) text(`${w.consumer}-node`, w.online ? (w.paused ? "Paused" : "Processing") : "Offline");
  fillTable("recent", auditRows(s.audit.slice(0,7), false), 5); renderAudit();
  bars("outcomes", [["Started",analytics.started],["Succeeded",analytics.succeeded],["Failed",analytics.failed],["Rolled back",analytics.rolled_back]]);
  bars("by-service", s.services.map(r => [r.service,r.events]));
  const offsets = [];
  for (const g of Object.values(broker.groups)) for (const p of g.partitions) {
    offsets.push([g.group_id,p.partition,p.earliest,p.end,p.committed ?? "Not committed",p.lag,p.retention_gap ? "YES" : "No"]);
  }
  fillTable("offsets",offsets,7);
  fillTable("dead-table",s.dead_letters.map(r => [r.consumer,`${r.partition} / ${r.offset}`,r.reason,date(r.received_at)]),4);
  syncControls();
}
async function action(fn) {
  if (!token || busy) return;
  const id = session; busy = true; clearTimeout(timer); syncControls();
  try { await fn(id); await loadState(id); }
  catch (e) {
    if (id === session) { fresh = false; status("Refresh required", "warn"); text("freshness", "Last values may be stale"); }
    if (id === session || !token) notice(e.message, true);
  }
  finally { if (id === session) { busy = false; syncControls(); schedule(); } }
}
function newEvent(deployment_id, event_type, duration_ms, options = {}) {
  return {schema_version:1,event_id:crypto.randomUUID(),deployment_id,event_type,
    service:options.service ?? $("service").value, environment:options.environment ?? $("environment").value,
    revision:options.revision ?? $("revision").value, occurred_at:new Date().toISOString(),duration_ms};
}
function validPosition(p) {
  return p?.topic === "deployments.v1" && Number.isInteger(p.partition) && p.partition >= 0 && Number.isInteger(p.offset) && p.offset >= 0;
}
async function drain() {
  if (!pending.length || !canWrite()) return;
  await action(async id => {
    try {
      while (pending.length) {
        const response = await api("/api/events", pending[0], "POST", id);
        assert(response.acknowledged === true && response.event?.event_id === pending[0].event_id && validPosition(response.position), "Broker acknowledgment not verified.");
        receipts.push(response); pending.shift(); text("receipt", JSON.stringify(receipts, null, 2));
      }
      notice("Lifecycle acknowledged by Kafka. Check the two independent consumer projections.");
    } catch (e) {
      if (id === session) notice(`${e.message} ${pending.length} event(s) remain in this page's retry queue.`, true);
      else throw e;
    }
  });
}

// Guided experiments. Every successful check is based on fresh API data and
// exact event IDs/positions. No demo values or client-side fake outcomes.
const lessons = [
  {title:"From event to evidence",category:"01 · Foundations",why:"A release has finished. Audit needs a record; analytics needs a metric. Neither team should block the other.",
    concept:"A producer appends records to Kafka. Both consumer groups read independently. The same deployment ID is the partition key; an acknowledgment is not proof of database processing.",
    question:"A producer publishes started and succeeded events with the same deployment key. What should happen?",choices:["Only one group receives each event.","Both groups process both events, in the same partition order.","Kafka waits for both databases before acknowledging the producer."],correct:1,
    explanation:"Each group has its own committed offsets. Kafka acknowledgment and consumer processing are separate operations.",
    operation:"Publish one synthetic lifecycle, then verify both projections and their committed positions.",tool:"producer",takeaway:"Decouple producers from downstream work. Confirm broker delivery and business processing separately."},
  {title:"Backlog without an outage",category:"02 · Consumer isolation",why:"The analytics team is slow. The release audit must keep processing even if reports are delayed.",
    concept:"Lag measures the distance between a group's committed position and Kafka's end offset. Pausing one group must not pause the other.",
    question:"If Analytics stops reading while the producer continues, what happens to Audit?",choices:["Audit continues; only Analytics develops a backlog.","Kafka stops accepting events.","Both groups stop because they share a topic."],correct:0,
    explanation:"Independent group IDs maintain independent progress. The lag is a measurable signal, not a failure of the producer.",
    operation:"Pause Analytics, publish a lifecycle, measure lag, hold the backlog for 18 seconds, then automatically resume and verify recovery. Do not close the tab or run other writes during the experiment.",tool:"reliability",takeaway:"A slow consumer should not take down the producer or other consumer groups. Lag provides time to intervene."},
  {title:"Same event, new offset",category:"03 · Idempotency",why:"An uncertain acknowledgment causes a client to retry a previously accepted record. Reports must not count it twice.",
    concept:"An offset identifies a Kafka record position. An event ID identifies the business event. A unique database key makes repeated delivery safe.",
    question:"What changes when the exact same event ID is replayed?",choices:["The original offset is overwritten.","Both business projections gain another unique row.","Kafka appends a new record; each projection keeps one unique row."],correct:2,
    explanation:"At-least-once delivery allows redelivery. Deduplication belongs at the durable side effect boundary.",
    operation:"Seed one event, replay its exact ID, and verify the new offset, duplicate counters and unchanged unique counts.",tool:"audit",takeaway:"Producer retries and consumer redelivery are normal. Business idempotency is what prevents repeated side effects."},
  {title:"Poison record isolation",category:"04 · Fault containment",why:"One malformed notification arrives. A bad record must not block all later valid work.",
    concept:"Consumers validate the event contract, write sanitized dead-letter evidence and commit the invalid record's position only after durable handling.",
    question:"What should happen when an incompatible record is received?",choices:["Discard every later event in the partition.","Quarantine the invalid record, acknowledge it safely, and keep processing.","Retry the invalid schema forever."],correct:1,
    explanation:"A dead-letter queue isolates non-recoverable data errors while preserving evidence for investigation.",
    operation:"Send one fixed invalid record, verify both consumers' DLQ evidence and broker records, then prove a fresh valid lifecycle still completes.",tool:"reliability",takeaway:"Treat malformed data differently from transient outages. Quarantine it without blocking the stream."},
  {title:"Commit gap and redelivery",category:"05 · Crash consistency",why:"A worker saves its work in SQL, then crashes before confirming its Kafka offset. The service must recover without duplicating the business record.",
    concept:"The database commit and Kafka offset commit are not one atomic transaction. Durable event IDs protect the gap; the worker's actual process exits once and is restarted by Docker.",
    question:"After SQL commits but before Kafka commits, what should a safe worker do after restart?",choices:["Skip the event even if Kafka has not acknowledged it.","Insert another business row to be safe.","Receive it again, recognize the existing ID, and commit the offset."],correct:2,
    explanation:"A durable commit followed by a failed acknowledgment produces redelivery, not a second business operation.",
    operation:"Arm a one-shot crash for a synthetic event. Verify the durable crash marker, duplicate counter, recovered heartbeat and committed offsets. The CLI verifier separately proves the Docker restart count.",tool:"reliability",takeaway:"This is at-least-once delivery with idempotent effects, not an exactly-once distributed transaction."}
];
const names = ["audit", "analytics"];
function renderLessonList() {
  const list = $("lesson-list"); list.replaceChildren();
  lessons.forEach((lesson, i) => {
    const result = lessonResults.get(i);
    const button = element("button", undefined, `lesson-link${i === lessonIndex ? " active" : ""}${result?.status === "verified" ? " verified" : ""}`);
    button.type = "button"; button.disabled = busy;
    if (i === lessonIndex) button.setAttribute("aria-current", "step");
    const copy = element("span");
    copy.append(element("span",lesson.title,"lesson-link-title"),element("small",result?.status === "verified" ? "Verified this session" : result?.status === "failed" ? "Needs inspection" : "Experiment"));
    button.append(element("span",String(i+1).padStart(2,"0"),"lesson-no"),copy);
    button.addEventListener("click", () => { if (!busy) { lessonIndex = i; answer = null; renderLesson(); } });
    list.append(button);
  });
  text("lesson-progress", `${[...lessonResults.values()].filter(x => x.status === "verified").length} / ${lessons.length} verified this session`);
}
function renderEvidence() {
  const result = lessonResults.get(lessonIndex), parent = $("lesson-evidence");
  parent.replaceChildren();
  if (!result?.logs.length) parent.append(element("li","Run an experiment to collect evidence.","empty-evidence"));
  else for (const entry of result.logs) {
    const li = element("li");
    li.append(element("span",entry.time,"evidence-time"),element("span",entry.message,entry.type === "pass" ? "evidence-pass" : entry.type === "error" ? "evidence-error" : "")); parent.append(li);
  }
  text("lesson-clock",result?.status === "running" ? "Experiment running" : "");
  const status = result?.status ?? "idle";
  text("lesson-state", {idle:"Not started",running:"Running",verified:"Verified",failed:"Needs inspection"}[status]);
  $("lesson-state").className = `pill ${status === "verified" ? "ok" : status === "failed" ? "bad" : status === "running" ? "warn" : "muted"}`;
  $("lesson-summary").hidden = status !== "verified" && status !== "failed";
  text("lesson-summary",status === "verified" ? lessons[lessonIndex].takeaway : status === "failed" ? "No success claimed. Inspect the live state; do not assume a timed-out write did not happen. Resume any paused consumer before retrying." : "");
}
function renderLesson() {
  const l = lessons[lessonIndex];
  text("lesson-category",l.category); text("lesson-title",l.title); text("lesson-why",l.why);
  text("lesson-concept",l.concept); text("lesson-question",l.question); text("lesson-operation",l.operation);
  text("lesson-feedback",answer === null ? "Choose what you expect to happen before running the experiment." : `${answer === l.correct ? "Correct. " : "Not quite. "}${l.explanation}`);
  const choices = $("lesson-choices"); choices.replaceChildren();
  l.choices.forEach((choice,i) => {
    const label = element("label",undefined,"choice"), input = element("input");
    input.type = "radio"; input.name = "prediction"; input.value = String(i); input.checked = answer === i; input.disabled = busy;
    input.addEventListener("change",() => { if (!busy) { answer = i; text("lesson-feedback",`${i === l.correct ? "Correct. " : "Not quite. "}${l.explanation}`); syncControls(); } });
    label.append(input,element("span",choice)); choices.append(label);
  });
  text("lesson-next",lessonIndex === lessons.length-1 ? "Back to first experiment" : "Next experiment →");
  renderLessonList(); renderEvidence(); syncControls();
}
function evidence(result, message, type = "info") {
  result.logs.push({time:new Date().toLocaleTimeString("en-GB"),message,type});
  if (result.logs.length > 30) result.logs.shift();
  renderEvidence();
}
function assert(condition, message) { if (!condition) throw new Error(message); }
const sleep = ms => new Promise(resolve => setTimeout(resolve,ms));
async function waitState(id, predicate, description, seconds=65) {
  const deadline = Date.now() + seconds*1000;
  while (Date.now() < deadline) {
    requireSession(id);
    const s = await loadState(id);
    if (predicate(s)) return s;
    await sleep(1200);
  }
  throw new Error(`Timed out: ${description}.`);
}
function committed(s,name,position) {
  const p = group(s,name)?.partitions?.find(x => x.partition === position.partition);
  return Number.isInteger(p?.committed) && p.committed > position.offset && !p.retention_gap;
}
function auditHas(s, receipt) {
  return s.audit.some(r => r.payload.event_id === receipt.event.event_id && r.partition === receipt.position.partition && r.offset === receipt.position.offset);
}
function caughtUp(s) { return s.broker.available && names.every(name => online(s,name) && group(s,name)?.lag === 0); }
function freshProcessed(s, baseline, writes) {
  return caughtUp(s) && names.every(name => s.counts[name] === baseline.counts[name]+writes.length && writes.every(r => committed(s,name,r.position))) && writes.every(r => auditHas(s,r));
}
function samePartition(writes) {
  return writes.length === 2 && writes[0].event.deployment_id === writes[1].event.deployment_id &&
    writes[0].position.partition === writes[1].position.partition && writes[1].position.offset > writes[0].position.offset;
}
function positionLabel(position) { return `partition ${position.partition}, offset ${position.offset}`; }
async function publishSynthetic(id, result, lifecycle = true) {
  const deployment = crypto.randomUUID(), opts = {service:"event-platform",environment:"staging",revision:"a1b2c3d"};
  const events = lifecycle ? [newEvent(deployment,"deployment.started",null,opts),newEvent(deployment,"deployment.succeeded",1200,opts)] : [newEvent(deployment,"deployment.succeeded",1200,opts)];
  const writes = [];
  for (const event of events) {
    // Keep the immutable identity in the evidence even if the acknowledgment fails.
    evidence(result,`Submitting ${event.event_type}: ${event.event_id}`);
    const r = await api("/api/events",event,"POST",id);
    assert(r.acknowledged === true && r.event.event_id === event.event_id && validPosition(r.position),"Broker acknowledgment identity mismatch.");
    writes.push(r); evidence(result,`Kafka acknowledged ${positionLabel(r.position)}.`,"pass");
  }
  if (lifecycle) { assert(samePartition(writes),"Lifecycle partition or offset ordering mismatch."); evidence(result,"Both records share one deployment key and have increasing offsets.","pass"); }
  return writes;
}
async function proveFresh(id, result, baseline, writes) {
  const s = await waitState(id,s => freshProcessed(s,baseline,writes),"both groups processing the exact published records");
  evidence(result,`Audit ${baseline.counts.audit} → ${s.counts.audit}; Analytics ${baseline.counts.analytics} → ${s.counts.analytics}. Both groups committed beyond the written offsets; both lags are zero.`,"pass");
  return s;
}
async function runLesson(index, id, result) {
  const initial = await loadState(id);
  assert(initial.broker.available && names.every(name => online(initial,name)),"Both consumers must be online, resumed and unarmed. Inspect Reliability first.");
  const base = await waitState(id,caughtUp,"initial consumer catch-up",45);
  evidence(result,`Fresh baseline: Audit ${base.counts.audit}, Analytics ${base.counts.analytics}; both groups online and caught up.`);
  if (index === 0) {
    await proveFresh(id,result,base,await publishSynthetic(id,result));
  } else if (index === 1) {
    let writes, pausedRequested = false;
    try {
      // Mark the intent before the network call; a timeout may still apply it.
      pausedRequested = true;
      await api("/api/consumers/analytics/pause",{paused:true},"POST",id);
      await waitState(id,s => worker(s,"analytics")?.online && worker(s,"analytics")?.paused && worker(s,"analytics")?.pause_requested,"Analytics pause confirmation");
      evidence(result,"Analytics heartbeat confirms its assigned partitions are paused.","pass");
      writes = await publishSynthetic(id,result);
      const blocked = await waitState(id,s => online(s,"audit") && worker(s,"analytics")?.paused && group(s,"analytics")?.lag >= writes.length && group(s,"audit")?.lag === 0 && s.counts.audit === base.counts.audit+writes.length && s.counts.analytics === base.counts.analytics && writes.every(r => auditHas(s,r) && committed(s,"audit",r.position)),"Audit progressing while Analytics is paused");
      evidence(result,`Audit ${base.counts.audit} → ${blocked.counts.audit}; Analytics remains ${blocked.counts.analytics}; broker reports Analytics lag ${blocked.broker.groups.analytics.lag}.`,"pass");
      evidence(result,"Holding the backlog for 18 seconds. You may inspect the native Prometheus Alerts tab. The browser does not attest alert firing.");
      await sleep(18000); requireSession(id);
    } finally {
      if (pausedRequested && id === session && token) {
        try { await api("/api/consumers/analytics/pause",{paused:false},"POST",id); evidence(result,"Resume requested for Analytics."); }
        catch (e) { evidence(result,"Automatic resume not confirmed. Reconnect and resume Analytics from Reliability.","error"); throw e; }
      }
    }
    await proveFresh(id,result,base,writes);
  } else if (index === 2) {
    const writes = await publishSynthetic(id,result,false), seed = writes[0];
    const before = await proveFresh(id,result,base,writes);
    const replay = await api(`/api/replay/${seed.event.event_id}`,undefined,"POST",id);
    assert(replay.acknowledged === true && replay.event_id === seed.event.event_id && replay.position.partition === seed.position.partition && replay.position.offset > seed.position.offset,"Replay did not acknowledge a new position for the same ID.");
    evidence(result,`Same event ID: ${replay.event_id}; new ${positionLabel(replay.position)}.`,"pass");
    const after = await waitState(id,s => caughtUp(s) && names.every(g => s.counts[g] === before.counts[g] && worker(s,g).duplicates === worker(before,g).duplicates+1 && committed(s,g,replay.position)) && auditHas(s,seed),"deduplicated replay in both groups");
    evidence(result,`Unique rows unchanged (${after.counts.audit} audit, ${after.counts.analytics} analytics); each duplicate counter increased by one; both committed the replay.`,"pass");
  } else if (index === 3) {
    assert(Number.isInteger(base.broker.dlq_records),"Broker DLQ record count unavailable.");
    const r = await api("/api/drills/poison",undefined,"POST",id);
    assert(r.acknowledged === true,"Poison write was not acknowledged.");
    evidence(result,`Invalid record acknowledged at ${positionLabel(r.position)}.`);
    const dead = await waitState(id,s => caughtUp(s) && s.counts.dlq === base.counts.dlq+2 && s.broker.dlq_records >= base.broker.dlq_records+2 && names.every(g => s.counts[g] === base.counts[g] && committed(s,g,r.position) && s.dead_letters.some(row => row.consumer === g && row.partition === r.position.partition && row.offset === r.position.offset)),"both groups quarantining the exact poison record");
    evidence(result,`Both groups persisted DLQ evidence at the same source position; Kafka DLQ records ${base.broker.dlq_records} → ${dead.broker.dlq_records}. No valid projection rows added.`,"pass");
    await proveFresh(id,result,dead,await publishSynthetic(id,result));
  } else if (index === 4) {
    const r = await api("/api/drills/commit-gap",undefined,"POST",id);
    assert(r.acknowledged === true,"Crash drill write not confirmed.");
    evidence(result,`One-shot event ${r.event.event_id} acknowledged at ${positionLabel(r.position)}. Waiting for durable crash and redelivery evidence.`);
    const before = worker(base,"analytics");
    const after = await waitState(id,s => freshProcessed(s,base,[r]) && worker(s,"analytics").commit_gap_crashes === before.commit_gap_crashes+1 && worker(s,"analytics").duplicates === before.duplicates+1,"commit-gap recovery and idempotent redelivery",100);
    const w = worker(after,"analytics");
    evidence(result,`Crash markers ${before.commit_gap_crashes} → ${w.commit_gap_crashes}; duplicate deliveries ${before.duplicates} → ${w.duplicates}. Both projections gained exactly one row; heartbeat recovered and committed offsets caught up.`,"pass");
  }
}
async function startLesson() {
  if (!canWrite() || answer === null || pending.length) return;
  const id = session, index = lessonIndex, result = {status:"running",logs:[]};
  lessonResults.set(index,result); busy = true; clearTimeout(timer); renderLessonList(); renderEvidence(); syncControls();
  try {
    await runLesson(index,id,result); requireSession(id);
    result.status = "verified"; evidence(result,"All required checks for this experiment passed.","pass");
  } catch (e) {
    if (id === session) { result.status = "failed"; evidence(result,e.message,"error"); }
    else if (!token) notice("Session lost during a drill. Reconnect and inspect Reliability; resume Analytics if it is paused.",true);
  } finally {
    if (id === session) { busy = false; renderLessonList(); renderEvidence(); syncControls(); schedule(); }
  }
}
$("login-form").addEventListener("submit",async e => {
  e.preventDefault(); if (loginBusy) return;
  loginBusy = true; e.currentTarget.querySelector("button").disabled = true;
  const id = ++session; token = $("token").value.trim(); $("token").value = "";
  try {
    await loadState(id); requireSession(id);
    $("login").hidden = true; $("workspace").hidden = false; $("disconnect").hidden = false; $("refresh").hidden = false;
    $("notice").hidden = true; show("overview"); renderLesson();
  } catch (err) { if (session === id) logout(); notice(err.message,true); }
  finally { if (session === id) { loginBusy = false; syncControls(); schedule(); } }
});
$("disconnect").addEventListener("click",()=>{ if (!busy) logout(); });
document.querySelectorAll("[data-view],[data-jump]").forEach(button => button.addEventListener("click",()=>show(button.dataset.view || button.dataset.jump)));
$("refresh").addEventListener("click",refresh);
$("dismiss-notice").addEventListener("click",()=>{ $("notice").hidden = true; refreshNotice = false; });
$("audit-filter").addEventListener("input",()=>{ auditPage = 0; renderAudit(); });
$("audit-type").addEventListener("change",()=>{ auditPage = 0; renderAudit(); });
$("audit-prev").addEventListener("click",()=>{ auditPage--; renderAudit(); });
$("audit-next").addEventListener("click",()=>{ auditPage++; renderAudit(); });
$("close-inspector").addEventListener("click",()=>$("event-inspector").close());
$("event-inspector").addEventListener("close",()=>{
  const trigger = inspectorTrigger; inspectorTrigger = null;
  if (!$("event-inspector").open) {
    ["inspect-topic", "inspect-position", "inspect-observed", "inspect-id", "inspect-key", "inspect-service", "selected", "copy-status"].forEach(id => text(id,""));
    if (token && trigger) (trigger.isConnected ? trigger : $("audit-filter")).focus();
  }
});
$("copy-envelope").addEventListener("click",async()=>{
  const id = session, content = $("selected").textContent;
  if (!token || !$("event-inspector").open || !content) return;
  try {
    await navigator.clipboard.writeText(content);
    if (session === id && $("event-inspector").open && $("selected").textContent === content) text("copy-status","JSON copied.");
  } catch {
    if (session !== id || !$("event-inspector").open || $("selected").textContent !== content) return;
    const range = document.createRange(); range.selectNodeContents($("selected"));
    const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
    text("copy-status","JSON selected. Use Ctrl+C or Command+C to copy.");
  }
});
$("producer-form").addEventListener("submit",e=>{
  e.preventDefault(); if (pending.length || !canWrite()) return;
  const id=crypto.randomUUID(); receipts=[];
  pending=[newEvent(id,"deployment.started",null),newEvent(id,$("outcome").value,Number($("duration").value))]; drain();
});
$("retry").addEventListener("click",drain);
$("poison").addEventListener("click",()=>action(async id=>{
  const r=await api("/api/drills/poison",undefined,"POST",id);
  assert(r.acknowledged === true && validPosition(r.position), "Poison acknowledgment not verified."); notice(`Poison record accepted at ${r.position.partition}/${r.position.offset}. Inspect the dead-letter evidence.`);
}));
$("commit-gap").addEventListener("click",()=>action(async id=>{
  const r=await api("/api/drills/commit-gap",undefined,"POST",id);
  assert(r.acknowledged === true && validPosition(r.position), "Crash drill acknowledgment not verified."); notice(`Commit-gap drill accepted at ${r.position.partition}/${r.position.offset}. Watch the persisted crash and duplicate counters; acknowledgment alone does not prove recovery.`);
}));
$("lesson-run").addEventListener("click",startLesson);
$("lesson-open").addEventListener("click",()=>show(lessons[lessonIndex].tool));
$("lesson-next").addEventListener("click",()=>{ if (!busy) { lessonIndex=(lessonIndex+1)%lessons.length; answer=null; renderLesson(); } });
renderLesson(); syncControls();
