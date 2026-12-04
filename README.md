# NetPulse

A simple modular monolith built with FastAPI.

Device and alert data is stored in local SQLite and survives application restarts.

The database foundation uses SQLAlchemy 2.x and local SQLite. Application startup
creates the tables in `netpulse.db` (relative to the working directory); this file
is ignored by Git. Device and alert routes have function-scoped sessions that
commit before the response is sent, roll back on exceptions, and always close.
`SQLAlchemyDeviceRepository` implements the existing repository contract using a
caller-owned session and never commits. Each request receives a service and
repository sharing the same session. HTTP routes always use the SQLAlchemy
repository; there is no in-memory fallback. The in-memory implementation remains
available for isolated tests.
The alert table preserves the existing UUID-string ID and severity field.
Alert timestamps are stored in UTC and restored with UTC timezone information
when read from SQLite; naive timestamps are interpreted as UTC. Legacy `Device`
records store NULL for type, IP address, and status; complete records require all
three fields. Both forms round-trip without changing the Pydantic schemas.

## Logging

At startup, NetPulse integrates structlog with standard Python logging and emits
application events as JSON. It records `device_registration_requested`,
`device_registered`, `device_status_changed`, and `offline_alert_created` at
INFO, handled device errors at WARNING, and unexpected request failures at ERROR.
Each request has a `request_completed` event with its method, route path,
status code, and elapsed time. HTTP events also carry the request-scoped request
ID. Error stack traces omit exception messages and source lines.

For example, a status change and its request completion can share a request ID:

```json
{"event":"device_status_changed","level":"info","timestamp":"2026-01-01T12:00:00Z","request_id":"lab-trace-401","device_id":"RTR-401","status":"offline"}
{"event":"request_completed","level":"info","timestamp":"2026-01-01T12:00:00Z","request_id":"lab-trace-401","method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":12.5}
```

`request_id` correlates events for an HTTP request; `device_id` identifies a
device across requests. Clients can supply `X-Request-ID` using 1-64 ASCII
letters, digits, underscores, or hyphens; otherwise NetPulse generates an ID.
The response returns the chosen ID in the same header. Use a fresh request ID
per request when possible. Uvicorn startup and access logs remain plain text.

Redaction masks top-level fields named `password`, `token`, `api_key`,
`authorization`, or `secret`, regardless of case. This is a last-resort safety
net: never log whole request bodies, credentials, personal data, connection URLs,
or nested sensitive structures. Do not put secrets in paths or query strings.
Application request logs omit query strings and bodies.

`GET /devices/summary` returns device totals, online and offline counts, and
sorted unique device types. The `summary` path is reserved for this endpoint.

`GET /analytics/devices` returns read-only device and alert analytics:
`total_devices`, `online_count`, `offline_count`, `counts_by_device_type`,
`counts_by_status`, `counts_by_type_and_status` (online and offline counts per
type), `total_alerts`, `alerts_per_device`,
`repeated_alert_devices`, and `latest_alerts`. Grouped counts include a null
group for legacy devices without a type or status. Alert counts include devices
with zero alerts; repeated devices have at least two alerts and are sorted by
count descending, then device ID. `latest_alerts` contains the latest alert per
existing device, ordered by timestamp descending and then alert ID descending;
ties for a device use the greatest alert ID. Alert timestamps are UTC.

The existing schema does not declare a foreign key from alerts to devices:
`total_alerts` counts all alert rows, including any orphaned alerts, while the
per-device and latest lists include only alerts associated with existing devices.
Empty databases return zero totals and empty lists. Device and alert rows are
not changed by this endpoint.

`POST /devices` requires a nonblank `name`, `device_type` (`router`, `switch`,
or `server`), and valid IPv4 `ip_address`. `status` defaults to `online` and
may be `online` or `offline`. `device_id` is optional; when omitted or empty,
the server generates a UUID. A successful registration returns HTTP 201 and
the complete device. An existing device ID returns HTTP 409; invalid input
returns HTTP 422. Names and IP addresses are not required to be unique.

`GET /devices` returns a JSON list and accepts optional `status`, `device_type`,
and `search` filters. Search is a case-insensitive substring match across device
ID, name, type, IP address, and status; surrounding whitespace is ignored.
Filters can be combined. Results are sorted by device ID before pagination.
`limit` accepts values from 1 to 100 and `offset` must be non-negative. With
neither parameter, all matches are returned; with only `offset`, the default
page size is 20.

`GET /devices/{device_id}/probe` simulates reachability without contacting the
device or changing its status or alerts.

## Start

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the Swagger walkthrough.

### Frontend

Keep FastAPI running in the first terminal. In a second terminal at the project
root, run:

```bash
cd frontend
npm install
npm run build
npm run dev
```

Open the local URL printed by Vite (usually http://localhost:5173).
The development server proxies `/devices` and `/analytics` to
http://127.0.0.1:8000 without rewriting the API paths. The dashboard fetches
device inventory and analytics on page load; summary cards and analytics use
the API's full-inventory counts. Use **Add Device** to register a device;
the dashboard refreshes the inventory and analytics after a successful registration.
Search and status/type filters request matching inventory from the API; summary
cards continue to represent all devices. **Clear Filters** restores the full list.
Production hosting must also forward `/devices` and `/analytics` to FastAPI;
the Vite development proxy is not included in the static build.

Uvicorn is the ASGI server; FastAPI is the ASGI application. ASGI supports async
endpoints such as the simulated probe, while the older synchronous WSGI interface
uses a synchronous request/response callable. Most database routes use `def`, so
FastAPI runs them in a worker thread. The async probe currently performs one
synchronous SQLAlchemy lookup before awaiting its simulated I/O: this is a
small-lab trade-off that can block the event loop. Outside this lab, offload that
lookup to a worker thread or use an async database session.

With the virtual environment activated, run the async probe demonstration from
the project root:

```bash
python -m examples.async_probe_demo
```

Run the standalone SQLite CRUD demonstration from the project root:

```bash
python -m examples.sqlite_crud_demo
```

It explains Create, Read, Update, and Delete using a temporary SQLite database,
including `session.delete()`. The temporary database is removed afterward;
`netpulse.db` is untouched. The public API has no DELETE endpoint.

Seed the 15 demo devices into the configured `netpulse.db` from the project root:

```bash
python -m scripts.seed_devices
```

The command skips records matching a demo device's name or IP address and prints
inserted and skipped counts. It leaves existing records unchanged.

For the Hands-on 7 alert analytics demonstration, back up `netpulse.db` first
using SQLite's backup API, then run from the project root:

```bash
python -m scripts.seed_demo_alerts
python -m scripts.seed_demo_alerts  # safe to repeat
python -m scripts.seed_demo_alerts --cleanup
```

The seed adds two clearly marked alerts for an existing device, preferring one
without alerts. It leaves devices and existing alerts unchanged and refuses
conflicting alert IDs. Cleanup removes only the two exact demo ID/message pairs;
it does not restore the entire backup or remove other alerts.

## Tests

```bash
python -m pytest -q
```

Each test receives a fresh temporary SQLite file with its own schema. Fixtures
redirect database sessions and application startup to test databases and dispose
the engines afterward; TestClient tests override `get_session` with a temporary
session using the same commit/rollback boundary and clear the override on teardown.
Tests never use the normal `netpulse.db`. The original
in-memory service cases and `asyncio.run` probe checks remain covered alongside
SQLite persistence, HTTP errors, alerts, and transaction rollback.
