# Domains

## Set up once

**Settings > Platform:**

| Field | Example | Needs |
|---|---|---|
| Panel domain | `panel.example.com` | an A record to the server |
| Applications domain | `apps.example.com` | a wildcard record: `*.apps.example.com` |
| Server public IP | `203.0.113.10` | |

Once the DNS record of the panel domain leads here, the panel answers only on that domain, over HTTPS.

## Domains of an application

The **Domains** tab of an application that has a port:

- **Generate** makes `<application>-<environment>.<applications domain>`.
- **Add domain** takes your own, such as `shop.example.com`. Create an A record for it that points to the server.

AutoDeploy checks DNS every minute. When the domain leads to this server, it gets a certificate from Let's Encrypt, and
plain HTTP is redirected to HTTPS. This needs port 80 open to the internet. Certificates are renewed by themselves; if that
fails, an [alert](alerts.md) comes 14 days before the end.

With **HTTPS** off the domain serves plain HTTP. That is for tests, or when something else in front does HTTPS.

An application can have several domains. A domain can belong to one application only.

## Cloudflare

Optional. With an API token of Cloudflare in **Settings > Cloudflare**, new domains in your zones get their DNS record
automatically, and it is removed together with the domain. The server's public IP must be set.

- The token must be able to edit DNS records in your zones.
- **Proxy traffic through Cloudflare** applies to new records. Set the SSL mode of the zone to **Full**: *Flexible* causes a
  redirect loop.
- A record that already exists is not changed. The Domains tab says so.
- After disconnecting, existing records stay.

Without a token, a proxy such as Cloudflare in front of the server works too: create the records yourself.

## Stays on "Waiting for DNS"

The message below the domain says why:

| Message | Do |
|---|---|
| No DNS record yet | create the record. New records can take some minutes |
| DNS points to ..., which does not lead to this server | correct the address. Behind a proxy, check that port 80 reaches the server |

No certificate: see [Troubleshooting](troubleshooting.md).
