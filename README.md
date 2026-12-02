# Wild Life

Monorepo for the Wild Life life-management app — a single-user
CRM / Calendar / Journal / Planner.

## Layout

| Path   | What                     | Stack             | Wild PC program |
| ------ | ------------------------ | ----------------- | --------------- |
| `api/` | Backend HTTP API         | FastAPI + SQLAlchemy (async), Postgres | `wild-life-api`  |
| `web/` | Frontend SPA             | React + Vite + TanStack Query | `wild-life`      |

Both were previously separate repos (a web app and its API); their
histories are preserved here under `web/` and `api/` respectively.

## Develop

```bash
# backend (port 9005)
cd api && uv sync && uv run wild-life

# frontend (port 5173, proxies to the API via VITE_API_BASE_URL)
cd web && pnpm install && pnpm dev
```

See `api/CLAUDE.md` for backend architecture, models, and migrations.

## Connecting an agent

An assistant uses Wild Life over MCP, in one of two modes. The credential you
configure decides the mode, so give each agent exactly one of these servers,
never both: an agent holding both falls back to the principal's whenever the
worker's limits refuse it, and the two modes become one.

| Mode | When | Server | Token | Its writes are recorded as |
|---|---|---|---|---|
| **As you** | an assistant working with you, in a session you are in | `/mcp` | your owner token (`WILD_LIFE_TOKEN`) | you |
| **As itself** | an agent acting on its own, unattended | `/mcp-worker` | a worker token bound to the agent's own Person | the agent |

Both servers send the agent guide as their instructions: what the concepts
mean, how to behave, and what each mode may write. It lives in
`api/src/wild_life/agent_guide.md`, and the API also serves it without a token at
`GET /agent-guide`, for an agent with only a shell and `curl`.

**As you** (Claude Code, every project):

```bash
claude mcp add -s user --transport http wild-life \
  https://wild-life-api.civil.payne.io/mcp \
  --header "Authorization: Bearer $(wildpc secret get WILD_LIFE_TOKEN)"
```

The header is stored in `~/.claude.json` in plain text, as with any MCP
credential.

**As itself.** Give the agent a Person (create one in the app, or `POST /people`),
then mint its token with the owner token. The raw token is returned once; only
its hash is kept:

```bash
curl -sS -X POST https://wild-life-api.civil.payne.io/admin/tokens \
  -H "Authorization: Bearer $(wildpc secret get WILD_LIFE_TOKEN)" \
  -H 'content-type: application/json' \
  -d '{"label": "planner", "person_id": "<the agent'\''s person id>", "role": "worker"}'
```

Store it as a secret (`wildpc secret set WILD_LIFE_PLANNER_TOKEN`), and hand the
agent its own MCP configuration rather than letting it inherit yours:

```json
{
  "mcpServers": {
    "wild-life": {
      "type": "http",
      "url": "https://wild-life-api.civil.payne.io/mcp-worker",
      "headers": { "Authorization": "Bearer ${WILD_LIFE_PLANNER_TOKEN}" }
    }
  }
}
```

```bash
claude -p "…" --mcp-config planner-mcp.json --strict-mcp-config
```

`--strict-mcp-config` is what keeps the user-scope `/mcp` out of it. List or
revoke worker tokens at `GET /admin/tokens` and
`POST /admin/tokens/{id}/revoke`.

## Deploy

Deployed by [Wild PC](https://git.civilsociety.dev/wild-cloud/wild-pc) as two
programs that point at the subdirectories:

- `wild-life-api` → `api/` (systemd service, `https://wild-life-api.civil.payne.io`)
- `wild-life` → `web/` (static build served by the gateway, `https://wild-life.civil.payne.io`)

```bash
wildpc apply wild-life-api   # rebuild + restart the API service
wildpc apply wild-life       # rebuild + publish the web bundle
```
