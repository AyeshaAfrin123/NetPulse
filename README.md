# NetPulse

A simple modular monolith built with FastAPI.

Device and alert data is held in process memory, so it remains available across
requests and is cleared when the application restarts. No database or disk
persistence is used. After a restart, `/devices` and `/alerts` are empty.

`GET /devices/summary` returns device totals, online and offline counts, and
sorted unique device types. The `summary` path is reserved for this endpoint.

`GET /devices/{device_id}/probe` simulates reachability without contacting the
device or changing its status or alerts.

## Start

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

With the virtual environment activated, run the async probe demonstration from
the project root:

```bash
python -m examples.async_probe_demo
```
