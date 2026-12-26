import httpx

from autodeploy.operations.core.application.exceptions import NotificationFailed
from autodeploy.operations.core.application.ports import INotifier
from autodeploy.operations.core.domain.enums import ChannelKind
from autodeploy.operations.core.domain.settings import Channel

TELEGRAM = "https://api.telegram.org"


class HttpNotifier(INotifier):
    """The URLs contain a secret, so errors must not mention them."""

    async def send(self, channel: Channel, secret: str, *, title: str, message: str, text: str) -> None:
        if channel.kind is ChannelKind.TELEGRAM:
            url = f"{TELEGRAM}/bot{secret}/sendMessage"
            body = {"chat_id": channel.chat_id, "text": text}
        else:
            url = secret
            # "text" is read by Slack, Mattermost and Google Chat, "content" by Discord.
            body = {"text": text, "content": text, "title": title, "message": message}
        try:
            async with httpx.AsyncClient(timeout=15) as http:
                response = await http.post(url, json=body)
        except httpx.HTTPError as error:
            raise NotificationFailed(f"{channel.name} is not reachable: {type(error).__name__}") from None
        if response.is_error:
            raise NotificationFailed(f"{channel.name} answered {response.status_code}{_reason(response)}")


def _reason(response: httpx.Response) -> str:
    """Telegram explains itself: "chat not found", "bot was blocked by the user"."""
    try:
        return f": {str(response.json()['description'])[:200]}"
    except ValueError, KeyError, TypeError:
        return ""
