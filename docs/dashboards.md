# Dashboards

**Monitoring** shows charts of metrics and logs. It needs the [observability stack](observability.md).

Four dashboards come with AutoDeploy: Applications, Containers, Logs and Monitoring stack. They cannot be changed, because an
upgrade may replace them; **Duplicate** makes a copy that can. Only administrators can create and edit dashboards.

For one application the **Metrics**, **Logs** and **Traces** tabs on its page need no dashboard.

## Panels

| Panel | Query |
|---|---|
| Line chart, current values, table | PromQL, or LogQL that counts lines. A table has one column per query |
| Log lines | one LogQL query; the newest 1000 lines |
| Text | none |

- **Variables** are filters above the dashboard. Use them as a regular expression: `up{env=~"$env"}`. Nothing chosen
  matches everything. Loki needs one filter that cannot be empty: `{service=~".+", env=~"$env"}`.
- `$__rate_interval` is a window that fits the time range: `rate(http_requests_total[$__rate_interval])`.
  `$__range` is the whole range.
- **Name** is the text in the legend; `{{service}}` puts in a label.

A chart shows at most 30 lines and a table 500 rows. A dashboard has at most 50 panels and 10 variables. The labels to filter by
are listed under [What an application gets](observability.md#what-an-application-gets).

## Who sees what

A dashboard belongs to a project when its name starts with the name of the project and a colon: `shop: Overview`. Members see the
dashboards of their projects. All others, also the four built-in ones, are for administrators, because they show every project.
The same goes for [alert rules](alerts.md).

Members can only run the saved queries. After renaming a project, rename its dashboards and rules too.

## Keep them in a repository

- Dashboards of a project can be part of its [`autodeploy.yaml`](autodeploy-yaml.md#dashboards-and-alerts).
- They can be [imported from and exported to Grafana](migration.md#dashboards-and-alerts).
- They are stored in AutoDeploy's database, and so in its backups.
