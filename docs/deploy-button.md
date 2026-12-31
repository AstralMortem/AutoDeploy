# Deploy button

A button for the README of your project. Whoever has AutoDeploy can then deploy it in a few clicks:

[![Deploy to AutoDeploy](deploy.svg)](https://astralmortem.github.io/AutoDeploy/deploy.html?repository=owner/name)

```markdown
[![Deploy to AutoDeploy](https://astralmortem.github.io/AutoDeploy/deploy.svg)](https://astralmortem.github.io/AutoDeploy/deploy.html?repository=owner/name)
```

Replace `owner/name` with your repository on GitHub. It has to be public and have an [`autodeploy.yaml`](autodeploy-yaml.md) in its root.
For a branch other than the default one add `&branch=name`.

## What happens

1. The button opens a small page that asks for the address of the panel, and remembers it in the browser. No server learns it.
2. The panel opens **New project** with the repository filled in, after a login if needed. It shows what the file describes and asks for
   the secrets.
3. **Create and deploy** starts it. Until then nothing is created. Only administrators can do this.

## Good to know

- The code of the repository runs on your server. Look at it first, as with any software from the internet.
- The GitHub App is not needed. So a push does not deploy: press **Deploy** for a newer version. For your own repositories
  choose them from the list under **New project** instead.
- Leave `domains` out of a file that is meant for others: the applications get an address under their own domain.
- GitHub allows 60 such requests an hour from one server.
