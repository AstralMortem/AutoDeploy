# Alerts

**Alerts** shows what is wrong now (**Open**), the **Rules**, and for administrators the **Configuration**. **Activity** has the history.

> **Tip:** Without a channel, alerts are only in the panel. Add one under **Alerts > Configuration**, and send a test.

## Always reported

These need no setup and no observability stack:

- a deployment, a scheduled job or a backup failed
- an application is crashing
- a shared service, such as PostgreSQL, is not healthy
- a certificate is about to end
- the disk is almost full (85% by default)
- an application has a new [error](errors.md), or a resolved one is back. At most one message every 5 minutes for each application

## Channels

| Kind | Needs |
|---|---|
| Webhook | the URL of an incoming webhook: Slack, Discord, Mattermost, Google Chat |
| Telegram | a bot token from @BotFather, and the id of the chat. A person has to write to the bot first; to a group or channel the bot has to be added |

Each channel has a lowest level: info, warning or error. URLs and tokens are stored encrypted and never shown again.

There are no alerts by e-mail.

> **Note:** Channels were tested against a simulated receiver, not with real Slack or Telegram.

## For all alerts

- **Pause all** holds messages back for some hours, for example during maintenance. Alerts that are still open then
  are sent. What ended meanwhile, and single events such as a failed deployment, are only in **Activity**.
- **Repeat while an alert is open** reminds you.
- **Also tell when a problem is gone** is on by default.

## Rules

A rule is a query and a limit: "more than 5% of the requests fail for 10 minutes". Rules need the
[observability stack](observability.md). Only administrators can change them; members see those of their projects, by
[the start of the name](dashboards.md#who-sees-what).

- The worker runs each query every minute and compares every series with the limit. Each series is an alert of its own, at most 20
  of one rule. So group the query by what tells alerts apart: `sum by (service, env) (...)`.
- A series over the limit is *pending* until the minutes of the rule have passed, then it is *firing*.
- No data is no alert.
- When Prometheus or Loki does not answer for 5 minutes, alerts stay as they are and that is reported itself.

Twelve rules are there from the start. They are ordinary rules: change, turn off or delete them. An upgrade does not
bring them back.

Rules can be kept in [`autodeploy.yaml`](autodeploy-yaml.md#dashboards-and-alerts), and
[imported and exported](migration.md#dashboards-and-alerts) for Grafana and Prometheus.
