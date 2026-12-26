# Run the application foundation

## Prerequisites

- Python 3.12+

## Setup

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
```

## Start

```powershell
.venv\Scripts\python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Health check:

```text
GET http://127.0.0.1:8000/health
```

## Test

```powershell
.venv\Scripts\python -m pytest
```

Configuration is validated at startup. `DATABASE_URL` currently supports only
SQLite paths in `sqlite:///...` form. Evaluation routes are not implemented or
exposed yet. The first health check initializes the schema and reports
`APP_ENV`.
