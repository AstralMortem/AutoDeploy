# Errors

**Errors** in the panel, and the tab of the same name of an application, show exceptions of your applications. AutoDeploy receives what
[Sentry SDKs](https://docs.sentry.io/platforms/) send, groups it and shows the stack trace, the request and what
happened before. This needs no other service; with the [observability stack](observability.md) it also shows the logs of that minute.

## Send errors

Add the Sentry SDK of your language, and start it **without** a DSN. For Python:

```python
import sentry_sdk

sentry_sdk.init()  # reads SENTRY_DSN
```

Each deployment sets `SENTRY_DSN`, `SENTRY_ENVIRONMENT` and `SENTRY_RELEASE` (the commit). An application with
its own `SENTRY_DSN` variable gets none of them, and keeps sending to where it did.

**Websites:** code in a browser needs the public DSN from the **Errors** tab. It exists once the panel has a domain.
Whoever visits the website can read it, and can send errors with it.

## Work with them

- **Resolve** when it is fixed. It opens again, and is reported again, when it happens again.
- **Ignore** when it does not matter. It stays ignored.
- **Grouping:** by the types of the exceptions and the functions of the application they went through, not line numbers.
  A `fingerprint` set in the SDK wins. Minified functions get new names with every build, so those errors start anew.
- Members see the errors of their projects. Viewers cannot resolve or ignore them.

Values whose name looks like a password or token are removed. Messages and source lines are stored as they come.

## Limits

| What | Limit |
|---|---|
| Events kept of each error | the newest 10 |
| Errors kept of each application | 500 |
| Kept after an error was last seen | 30 days |
| Size of an event | 64 KB |
| Accepted from one application | 300 events a minute |

Only errors and messages are stored: no transactions, sessions, replays, attachments or source maps. The trace is shown when the
SDK uses the trace id of OpenTelemetry.
