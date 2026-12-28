# Jobs

A job is a command of an application that runs on a schedule, or when you start it: clean up, import, send reports.
Jobs are in the application's **Jobs** tab, or in [`autodeploy.yaml`](autodeploy-yaml.md#scheduled-jobs).

A job runs in a new container with the image, variables, services, volumes and limits of the version that is live. The image needs a
shell (`sh`).

| Setting | Meaning |
|---|---|
| Name | lowercase letters, digits and dashes |
| Command | runs in a shell, for example `python manage.py clearsessions` |
| Schedule | cron with five fields: minute, hour, day, month, weekday. **In UTC.** Empty: only by hand |
| Stop it after | 60 minutes by default, a day at most |

Changes apply at once, without a deployment.

| Schedule | Runs |
|---|---|
| `0 * * * *` | every hour |
| `0 3 * * *` | every night at 03:00 |
| `0 8 * * 1` | every Monday at 08:00 |

## Good to know

- It does not start while its last run is still going, or while the application is stopped or not deployed.
- When the server was down, one run makes up for those missed in the last hour. Older ones are skipped.
- A scheduled job that fails raises an [alert](alerts.md). A job fails when its command ends with another code than 0.
- The last 20 runs are kept, each with its last 2000 lines of output. The output appears when the run has ended.
- In previews of pull requests jobs run only by hand.
- An application can have 20 jobs.
