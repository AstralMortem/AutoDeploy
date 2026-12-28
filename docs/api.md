# API

Everything the panel does goes through one HTTP API. Scripts and CI use it with a token. For AI assistants there is the
[MCP server](mcp.md).

| Address | What |
|---|---|
| `https://<panel>/api/v1` | the endpoints |
| `https://<panel>/api/docs` | all endpoints with their fields, to read and to try out |
| `https://<panel>/api/openapi.json` | the OpenAPI schema, for client generators. Needs a login or a token |

## Tokens

Create one in the panel: **Account > API tokens**. It starts with `ad_` and is shown once.

- A token acts as you: same role, same projects. If your role changes, so does what the token can do. Deleting your account deletes your
  tokens.
- **Read only** refuses everything that changes something. Prefer it where it is enough.
- A token that can write can deploy, which means running containers on the server. Treat it like a password.
- Changing your password does not end tokens. Delete them on the same page.
- The audit log shows the name of the token next to your e-mail.
- Set a panel domain first: over plain HTTP the token can be read on the way.

Creating tokens, changing passwords, signing out and changing users need the panel: tokens are refused there. An administrator's token can
use the other administrator endpoints.

## Try it out

`/api/docs` is a Swagger UI.

- **Signed in to the panel?** It opens with your login.
- **Only a token?** Paste it on the page. It is then also set under **Authorize**, and **Try it out** sends it with every request.

> **Warning:** "Try it out" is not a simulation. It works on your server.

The page forgets the token when it is closed or reloaded. The page itself is public, but shows nothing about the API without a
token or login. Your browser loads Swagger UI from `cdn.jsdelivr.net`, in a fixed version with a checksum, so it needs access to the internet.

## Requests

```bash
export AUTODEPLOY=https://panel.example.com/api/v1
export TOKEN=ad_...

curl -fsS "$AUTODEPLOY/projects" -H "Authorization: Bearer $TOKEN"
```

- Bodies and answers are JSON. Times are in UTC.
- The list of projects has the ids of environments and applications, which other endpoints need.
- A `202` means that the work goes on in the background. Read the deployment, resource or job run until it is done.
- Browsers on other origins cannot call the API: requests that change something are refused.

## Errors

```json
{ "detail": "Project not found", "code": "project_not_found" }
```

`detail` is for people and its wording can change. `code` is for programs.

| Status | Meaning |
|---|---|
| 400 | the request makes no sense here, for example an invalid setting |
| 401 | the token is missing, wrong or expired |
| 403 | the token is read-only, or your role is not enough |
| 404 | it does not exist, or you have no access to its project |
| 409 | it does not fit the current state: the name is taken, the database is in use |
| 422 | a field is missing or has the wrong format. `fields` lists each one, instead of `code` |
| 429 | too many failed logins |
| 502 | something else did not answer: GitHub, Cloudflare, the worker, the observability stack |

## Deploy from CI

Start a deployment and wait for the result:

```bash
id=$(curl -fsS -X POST "$AUTODEPLOY/applications/$APP_ID/deployments" -H "Authorization: Bearer $TOKEN" | jq -r .id)
while log=$(curl -fsS "$AUTODEPLOY/deployments/$id/logs" -H "Authorization: Bearer $TOKEN") \
  && [ "$(jq .in_progress <<<"$log")" = true ]; do sleep 5; done
[ "$(jq -r .status <<<"$log")" = active ]
```

`APP_ID` is in the address of the application's page. To deploy a tag, send `{"ref": "v1.4.0"}` as JSON. `logs` returns up to 1000 lines; for
more, pass the last `position` as `?after=`.

## Generate a client

```bash
curl -fsS https://panel.example.com/api/openapi.json -H "Authorization: Bearer $TOKEN" -o autodeploy.json
npx openapi-typescript autodeploy.json -o autodeploy.d.ts
```

Any generator for OpenAPI 3.1 works. The names of operations, such as `deployments_deploy`, are the same as those of the
[MCP tools](mcp.md).
