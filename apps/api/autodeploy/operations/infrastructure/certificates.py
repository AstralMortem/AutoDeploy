import asyncio
import ssl
from datetime import timedelta

from cryptography import x509

from autodeploy.operations.core.application.ports import ICertificateProbe
from autodeploy.shared.core.domain import clock

CERTIFICATE_DAYS = 14  # Traefik renews 30 days ahead, so this means that renewal fails


class TraefikCertificateProbe(ICertificateProbe):
    async def problem(self, hostname: str) -> str | None:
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
    left = certificate.not_valid_after_utc - clock.now()
    return f"The certificate expires in {left.days} days" if left < timedelta(days=CERTIFICATE_DAYS) else None
