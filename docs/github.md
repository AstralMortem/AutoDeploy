# GitHub

Connecting GitHub lets AutoDeploy read private repositories, deploy on push and make previews of pull requests.

> **Note:** Tested against a simulated GitHub only, never yet with a real GitHub App.

## Connect

You need a [panel domain](domains.md#set-up-once) first: GitHub sends events to the server over HTTPS.

1. Open **GitHub**. Enter an organization, or leave the field empty for your personal account.
2. Press **Create GitHub App**. GitHub asks you to confirm. The App belongs to you, with a name like the platform's.
3. Install the App on the repositories you want. **Add account or repositories** does this again later.

The App may read code, metadata and pull requests, and write deployments and checks. It cannot change your code.

Only administrators can connect or disconnect. Everybody who is signed in sees the list of repositories that the App can read.
If a new repository does not show up, press **Sync**.

## Deploy on push

An application with the source GitHub deploys on every push to its branch. Turn it off with **Deploy on push**, or limit it to some
folders with [**Only when these paths change**](applications.md#monorepos).

GitHub shows each deployment next to the commit, with a link to its log.

## Previews of pull requests

A preview is a temporary environment for one pull request. Turn it on in the environment that should be copied:
**Create previews for pull requests**. One environment of a project can have it. Use a staging environment, not
`production`: **a preview gets the variables of the environment it copies**.

- **When:** a pull request into the branch that an application of this environment deploys is opened.
- **What:** a copy of all applications with their variables, and empty databases. The changed repository is
  deployed from the branch of the pull request.
- **Again:** each push to the pull request deploys again.
- **End:** when the pull request is closed, or 7 days after its last push. Everything in it is deleted, with its data.
- **Forks get none.** Otherwise a stranger could read your secrets with a pull request.
- [Jobs](jobs.md) do not run on their schedule in previews.

## Webhooks

The page shows the newest 20 events and what each led to, for example "1 deployments, 2 not affected". They are kept for 30
days. If nothing arrives, open the App on GitHub: under **Advanced** it shows the deliveries and the answers.

## Disconnect

Pushes stop deploying, and private repositories can no longer be built. Running applications keep running. The App
stays on GitHub until you delete it there.
