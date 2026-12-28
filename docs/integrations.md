# API and MCP

Scripts, CI and AI assistants use AutoDeploy with an API token. Create one in the panel: **Account > API tokens**.
It is shown once.

- A token acts as you, with the role you have at that moment. Deleting your account deletes your tokens.
- **Read only** refuses everything that changes something. Prefer it, above all for AI assistants.
- A token that can write can deploy, which means running containers on the server. Treat it like a password.
- Changing your password does not end tokens. Delete them on the same page.
- The audit log shows the name of the token next to your e-mail.
- Set a panel domain first: over plain HTTP the token can be read on the way.

Tokens, passwords and changes to users need the panel. An administrator's token can use the other administrator endpoints.

## API

The base address is `https://<panel>/api/v1`. All endpoints are listed at `/api/docs` when you are signed in, and the
schema for client generators is `/api/openapi.json`, which also accepts a token.

```bash
export AUTODEPLOY=https://panel.example.com/api/v1
export TOKEN=ad_...

curl -fsS "$AUTODEPLOY/projects" -H "Authorization: Bearer $TOKEN"
```

Deploy from CI and wait for the result:

```bash
id=$(curl -fsS -X POST "$AUTODEPLOY/applications/$APP_ID/deployments" -H "Authorization: Bearer $TOKEN" | jq -r .id)
while log=$(curl -fsS "$AUTODEPLOY/deployments/$id/logs" -H "Authorization: Bearer $TOKEN") \
  && [ "$(jq .in_progress <<<"$log")" = true ]; do sleep 5; done
[ "$(jq -r .status <<<"$log")" = active ]
```

`logs` returns up to 1000 lines. For more, pass the last `position` as `?after=`. Errors have a readable `detail`, and most
have a `code`. Browsers on other origins cannot call the API: requests that change something are refused.

## MCP server

`https://<panel>/mcp` gives AI assistants the API as tools: projects, applications, variables, deployments and their logs,
databases, domains, monitoring and GitHub. Claude Code:

```bash
claude mcp add --transport http autodeploy https://panel.example.com/mcp --header "Authorization: Bearer ad_..."
```

Other clients take the same address and header, usually as:

```json
{
  "mcpServers": {
    "autodeploy": {
      "type": "http",
      "url": "https://panel.example.com/mcp",
      "headers": { "Authorization": "Bearer ad_..." }
    }
  }
}
```

Not available as tools: users, platform settings, backups, setting up GitHub, and revealing the credentials of a database.
Logs and variables that are not marked secret are readable, so they reach the assistant and its provider.

Clients that only sign in with OAuth, such as custom connectors on claude.ai, cannot connect yet.
