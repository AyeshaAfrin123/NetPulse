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

At startup, NetPulse configures standard Python logging with INFO as the default
level without replacing existing Uvicorn handlers. It records `device.registered`
at INFO and `device.not_found` at WARNING, including only a safely quoted device
ID alongside each event name.

`GET /devices/summary` returns device totals, online and offline counts, and
sorted unique device types. The `summary` path is reserved for this endpoint.

`GET /devices/{device_id}/probe` simulates reachability without contacting the
device or changing its status or alerts.

## Start

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the Swagger walkthrough.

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

## Tests

```bash
python -m pytest -q
```

Each test receives a fresh temporary SQLite file with its own schema. Fixtures
redirect database sessions and application startup to test databases and dispose
the engines afterward; tests never use the normal `netpulse.db`. The original
in-memory service cases and `asyncio.run` probe checks remain covered alongside
SQLite persistence, HTTP errors, alerts, and transaction rollback.
