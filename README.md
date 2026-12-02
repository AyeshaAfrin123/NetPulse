# NetPulse

A simple modular monolith built with FastAPI.

Device and alert data is held in process memory, so it remains available across
requests and is cleared when the application restarts. No database or disk
persistence is used.

## Start

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```
