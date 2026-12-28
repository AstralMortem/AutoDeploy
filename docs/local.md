# Try it on your computer

Needs Docker with Compose and Buildx. No domain or root access; GitHub and HTTPS do not work this way.

```bash
mkdir -p .local
cat > .local/platform.env <<EOF
AUTODEPLOY_HOME=$PWD/.local
AUTODEPLOY_SOURCE=$PWD
HTTP_PORT=8080
HTTPS_PORT=8443
SETUP_TOKEN=local
SECRET_KEY=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')
PLATFORM_DB_PASSWORD=local
POSTGRES_PASSWORD=local
REDIS_PASSWORD=local
RABBITMQ_PASSWORD=local
COMPOSE_PROFILES=services
EOF
docker compose --env-file .local/platform.env up -d --build --wait
```

Open <http://localhost:8080/setup?token=local>. A quick first deployment: a new application from the **Prebuilt image**
`nginx:alpine` with port `80`. To see it in the browser, add the domain `web.localhost` with HTTPS off and open
<http://web.localhost:8080>.

To remove it with all its data:

```bash
AUTODEPLOY_HOME=$PWD/.local ./scripts/uninstall.sh --delete-data
sudo rm -r .local   # settings and backups
```
