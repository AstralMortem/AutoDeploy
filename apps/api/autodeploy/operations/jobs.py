"""Alerts, notifications and cleanup. Worker only."""

import asyncio
import ssl
from datetime import timedelta
from typing import Any

import httpx
import structlog
from cryptography import x509
from sqlalchemy import delete, or_, select

from autodeploy.core.crypto import decrypt
from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.jobs import Job, JobContext, job, periodic
from autodeploy.deployments.models import DeploymentLog
from autodeploy.identity.settings import load, load_settings
from autodeploy.infrastructure.status import ServerStatus
from autodeploy.networking.models import Domain
from autodeploy.operations.events import Notifications, set_alert
from autodeploy.operations.models import AuditEntry, Event
from autodeploy.projects.models import Application
from autodeploy.resources.status import ServicesStatus

log = structlog.get_logger("autodeploy.operations")

DISK_PERCENT = 85
CERTIFICATE_DAYS = 14  # Traefik renews 30 days ahead, so this means that renewal fails


@job("notification.send")
async def send(ctx: JobContext) -> None:
    async with session_scope() as session:
        target = await load(session, "notifications", Notifications)
        settings = await load_settings(session)
    if target is None:
        return
    title, message, link = ctx.payload["title"], ctx.payload["message"], ctx.payload["link"]
    lines = [f"[{settings.platform_name}] {title}", message[:1000]]
    if link and settings.platform_domain:
        lines.append(f"https://{settings.platform_domain}{link}")
    text = "\n".join(line for line in lines if line)
    # "text" is read by Slack, Mattermost and Google Chat, "content" by Discord.
    body: dict[str, Any] = {"text": text, "content": text, "title": title, "message": message}
    async with httpx.AsyncClient(timeout=15) as http:
        response = await http.post(decrypt(target.webhook_url), json=body)
    if response.is_error:  # not raise_for_status: its message contains the URL, which is a secret
        raise RuntimeError(f"The webhook answered {response.status_code}")


@periodic(60)
async def check_alerts() -> None:
    async with session_scope() as session:
        if server := await load(session, "server_status", ServerStatus):
            percent = round(100 * server.disk_used / server.disk_total)
            problem = f"{percent}% used" if percent >= DISK_PERCENT else None
            await set_alert(session, "disk", problem, "The disk is almost full", "/infrastructure")
        if services := await load(session, "services", ServicesStatus):
            for kind, status in services.services.items():
                problem = status.error if status.installed and not status.healthy else None
                await set_alert(
                    session, f"service:{kind}", problem, f"{kind} is not healthy", "/infrastructure"
                )
        crashing = {}
        for row in await session.scalars(select(Application).where(Application.runtime_status == "crashing")):
            crashing[f"app:{row.id}"] = row
        open_keys = await session.scalars(
            select(Event.key).where(Event.key.startswith("app:"), Event.resolved_at.is_(None))
        )
        for key in {*crashing, *filter(None, open_keys.all())}:
            app = crashing.get(key)
            name = f"{app.name} ({app.environment.project.name} / {app.environment.name})" if app else ""
            problem = "Its container keeps restarting. See its logs." if app else None
            await set_alert(session, key, problem, f"{name} is crashing", f"/applications/{key[4:]}")


async def _certificate_problem(hostname: str) -> str | None:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # the point is to look at a certificate that may be bad
    try:
        async with asyncio.timeout(5):
            _, writer = await asyncio.open_connection(
                "ad-traefik", 443, ssl=context, server_hostname=hostname
            )
        connection = writer.get_extra_info("ssl_object")
        data = connection.getpeercert(binary_form=True)
        writer.close()
    except OSError as error:
        return f"Traefik does not answer over HTTPS: {type(error).__name__}"
    return certificate_problem(data)


def certificate_problem(data: bytes) -> str | None:
    certificate = x509.load_der_x509_certificate(data)
    if "TRAEFIK DEFAULT CERT" in certificate.subject.rfc4514_string():
        return (
            "No certificate was issued. Port 80 has to be reachable from the internet; see the Traefik log."
        )
    left = certificate.not_valid_after_utc - utcnow()
    return f"The certificate expires in {left.days} days" if left < timedelta(days=CERTIFICATE_DAYS) else None


@periodic(3600)
async def check_certificates() -> None:
    async with session_scope() as session:
        hosts = (await session.scalars(select(Domain.hostname).where(Domain.https, Domain.verified))).all()
        open_keys = (
            await session.scalars(
                select(Event.key).where(Event.key.startswith("tls:"), Event.resolved_at.is_(None))
            )
        ).all()
    problems = {f"tls:{host}": await _certificate_problem(host) for host in hosts}
    async with session_scope() as session:
        for key in {*problems, *filter(None, open_keys)}:
            await set_alert(session, key, problems.get(key), f"Certificate problem: {key[4:]}")


@periodic(24 * 3600)
async def purge() -> None:
    now = utcnow()
    async with session_scope() as session:
        await session.execute(
            delete(DeploymentLog).where(DeploymentLog.created_at < now - timedelta(days=30))
        )
        await session.execute(delete(Job).where(Job.finished_at < now - timedelta(days=7)))
        await session.execute(delete(AuditEntry).where(AuditEntry.created_at < now - timedelta(days=365)))
        closed = or_(Event.key.is_(None), Event.resolved_at.is_not(None))
        await session.execute(delete(Event).where(closed, Event.created_at < now - timedelta(days=90)))
