# Concepts

```mermaid
flowchart TB
  P[Project: shop] --> E1[Environment: production]
  P --> E2[Environment: staging]
  E1 --> A1[Application: api]
  E1 --> A2[Application: worker]
  E1 --> R1[(Service: db)]
  A1 -->|linked| R1
  A2 -->|linked| R1
  A1 --> D[Deployments]
  A1 --> V[Variables]
  A1 --> H[Domains]
  A1 --> J[Jobs]
```

| Word | Meaning |
|---|---|
| **Project** | Everything that belongs together, such as one product. [Members](users.md#members-of-a-project) are added to a project. |
| **Environment** | One running copy of the project: `production`, `staging`. It has its own network, applications, databases and variables. |
| **Application** | One container, and how to get and run it: the source, port, limits and variables. A web server and its background worker are two applications. |
| **Service** | A database, cache or queue on the shared PostgreSQL, MySQL, MongoDB, Redis or RabbitMQ of the server. The API calls it a *resource*. |
| **Link** | Gives an application a service. The address and password arrive as environment variables. |
| **Deployment** | One attempt to bring a version live, with its log. It keeps the settings and variables it was made with, so it can be rolled back to. |
| **Job** | A command of an application that runs on a schedule or by hand, in a container of its own. |
| **Domain** | A hostname that leads to an application. |
| **Preview** | A temporary environment, made for one pull request. |
| **Catalog** | Ready applications from official images. After installing they are ordinary applications. |

## Names are hostnames

Applications in one environment reach each other by name: `http://api:8000`. That is why names have only lowercase
letters, digits and dashes, start with a letter, and are at most 40 characters long. The name of an application cannot be
changed later. `postgres`, `redis`, `rabbitmq`, `mysql`, `mongodb`, `alloy`, `traefik` and `localhost` are taken.

Applications in different environments cannot reach each other over the internal network.

## When a change applies

| Change | Applies |
|---|---|
| Variables, links, settings of an application | with the next deployment |
| Jobs | at once |
| Domains | within about a minute, without a deployment |
| New password of a service | at once: applications that use it are deployed again |

## What happens in the background

The panel and the API only write down what should happen. One worker process does it: builds, deployments, databases,
domains, backups. So most buttons return at once, and the result appears a little later. If the worker stops, running
applications keep running, but nothing new happens until it is back. The state of containers in the panel is up to 15
seconds old.
