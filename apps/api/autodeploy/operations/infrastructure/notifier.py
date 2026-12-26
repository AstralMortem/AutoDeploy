import httpx

from autodeploy.operations.core.application.ports import INotifier


class WebhookNotifier(INotifier):
    async def send(self, url: str, *, title: str, message: str, text: str) -> None:
        # "text" is read by Slack, Mattermost and Google Chat, "content" by Discord.
        body = {"text": text, "content": text, "title": title, "message": message}
        async with httpx.AsyncClient(timeout=15) as http:
            response = await http.post(url, json=body)
        if response.is_error:  # not raise_for_status: its message contains the URL, which is a secret
            raise RuntimeError(f"The webhook answered {response.status_code}")
