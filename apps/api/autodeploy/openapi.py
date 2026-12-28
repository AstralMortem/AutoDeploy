"""What /api/docs says about the API as a whole."""

DESCRIPTION = """Everything that the panel does goes through this API.

**Login.** Create an API token in the panel, under *Account*, and send it with every request as
`Authorization: Bearer ad_...`. Here, press *Authorize* and paste it. A token acts as the user who
created it, with the same role and the same projects. A read-only token can only use GET. A few endpoints
for accounts and tokens need a signed-in browser and refuse API tokens. They say so.

**Errors** are JSON: `detail` is for people, `code` is for programs. A project that you have no access to
answers 404, as if it did not exist.

**Slow work** runs in the background: the answer is 202, and the result shows up in the status of the
deployment, resource or job run.

**Times** are in UTC."""

TAGS = [
    {"name": "projects", "description": "A project holds environments. Start here to find ids."},
    {"name": "members", "description": "Which users see and change a project."},
    {
        "name": "environments",
        "description": "Such as production and staging. Each has a network of its own, and its own "
        "applications and resources.",
    },
    {"name": "applications", "description": "What is built or pulled, and how it runs."},
    {"name": "variables", "description": "Environment variables. Changes apply on the next deployment."},
    {"name": "deployments", "description": "Deploy, follow, roll back; and the jobs of applications."},
    {
        "name": "resources",
        "description": "Databases, caches and queues, and which application uses them.",
    },
    {"name": "domains", "description": "Domains of applications, and the connection to Cloudflare."},
    {"name": "github", "description": "The GitHub App, repositories, and autodeploy.yaml files."},
    {"name": "catalog", "description": "Ready applications to install."},
    {
        "name": "observability",
        "description": "Logs, metrics, traces, errors, dashboards and alert rules. Most of it needs the "
        "observability stack.",
    },
    {"name": "infrastructure", "description": "The server itself and its shared services."},
    {"name": "operations", "description": "Events, the audit log, backups and alert channels."},
    {"name": "settings", "description": "Name, domains and address of this installation."},
    {"name": "users", "description": "Who can sign in. For administrators."},
    {"name": "tokens", "description": "The own API tokens. Only from a signed-in browser."},
    {"name": "auth", "description": "Sessions of browsers. Scripts use an API token instead."},
    {"name": "setup", "description": "The first administrator."},
]
