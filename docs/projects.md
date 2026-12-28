# Projects and environments

## Create a project

**New project** on **Overview** or **Projects** has three ways to start. Only administrators can create projects.

| Start from | Result |
|---|---|
| **GitHub** | Reads [`autodeploy.yaml`](autodeploy-yaml.md) from a repository, asks for its secrets, then creates and deploys everything in one step |
| **Empty** | A project with one environment, `production` |
| **Compose** | Converts a `docker-compose.yml` into an `autodeploy.yaml`. Creates nothing: see [Migration](migration.md#applications) |

## Environments

Add one with **Environment** next to the tabs on the page of the project. A new environment is empty. To fill it like
another one, use an `autodeploy.yaml`: press **Recreate from file** in the new environment and pick a branch.

Each environment has:

- its own Docker network. Applications inside reach each other by name, others cannot;
- its own applications, services and variables. Nothing is shared with `production`;
- the switch **Create previews for pull requests**: see [GitHub](github.md#previews-of-pull-requests).

An environment named `production` is deployed first when several deployments wait.

## Export

**Export** on the page of the project gives the chosen environment as `autodeploy.yaml` or `docker-compose.yml`. Secrets
are listed by name, without their values.

## Delete

Deleting is done from the inside out, so nothing disappears by accident:

1. Delete the applications. Their volumes stay, unless you tick **Also delete the data in its volumes**.
2. Delete the services. A service cannot be deleted while an application is linked to it.
3. Delete the environment, or the project.

Previews are the exception: deleting one deletes its applications and databases too.

Renaming a project does not rename its dashboards and alert rules. They belong to a project by the start of their name:
see [Dashboards](dashboards.md#who-sees-what).
