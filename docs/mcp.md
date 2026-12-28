# MCP server

`https://<panel>/mcp` gives AI assistants the [API](api.md) as tools (Model Context Protocol, streamable HTTP): projects,
applications, variables, deployments and their logs, databases, domains, monitoring and GitHub.

It needs an [API token](api.md#tokens). Start with a **read-only** one: the assistant can then look, but not change anything.

## Connect

Claude Code:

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

Clients that only sign in with OAuth, such as custom connectors on claude.ai, cannot connect yet.

## What it can do

Each tool is one endpoint of the API and has the same name as its operation there, for example `projects_list_projects`,
`deployments_deploy` or `deployments_get_deployment_log`. Permissions, checks and the audit log are the same too. Tools that change
something are marked, so that clients can ask first.

Not available as tools: users, tokens, platform settings, backups, the catalog, setting up GitHub, and revealing the credentials of a
database.

> **Warning:** Logs and variables that are not marked secret are readable, so they reach the assistant and its provider.

## Examples of what to ask

- "Why did the last deployment of the shop fail?"
- "Which applications use more memory than last week?"
- "Deploy the API at tag v1.4.0 and tell me when it is live."
