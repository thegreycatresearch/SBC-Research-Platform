# Frontend (reserved)

The web interface of the SBC Research Platform (React + TypeScript + Vite) is
scheduled for roadmap **Prompt 09 - Scientific Portal & Global Search Engine**.

Nothing is implemented here yet. Until then the backend exposes interactive
API documentation at `/docs` (Swagger UI) and `/redoc`.

Frontend-facing contracts already defined by the backend:

* `application/problem+json` error envelope (`type`, `title`, `status`, `detail`, `request_id`)
* `X-Request-ID` response header for support/debugging
* paginated list envelope `{ items, total, limit, offset }`
* coordinate payloads carry `is_generalized` / `is_withheld` flags so maps can
  render sensitive records honestly (see `docs/ARCHITECTURE.md`).
