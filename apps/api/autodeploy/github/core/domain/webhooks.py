"""What the platform needs from GitHub's webhooks."""

from typing import Any


def extract(event: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """The few fields the job needs; whole payloads reach megabytes. None: nothing to do."""
    match event:
        case "push" if payload["ref"].startswith("refs/heads/") and not payload["deleted"]:
            commit = payload["head_commit"] or {}
            return {
                "repository": payload["repository"]["full_name"],
                "branch": payload["ref"].removeprefix("refs/heads/"),
                "commit": payload["after"],
                "message": commit.get("message", "")[:500],
                "author": payload["sender"]["login"],
                "files": _changed_files(payload),
            }
        case "pull_request" if payload["action"] in ("opened", "reopened", "synchronize", "closed"):
            pull = payload["pull_request"]
            repository = payload["repository"]["full_name"]
            # A fork's code would run with this project's variables. Its repository is null once deleted.
            if (pull["head"]["repo"] or {}).get("full_name") != repository:
                return None
            return {
                "action": payload["action"],
                "repository": repository,
                "number": payload["number"],
                "base": pull["base"]["ref"],
                "branch": pull["head"]["ref"],
                "commit": pull["head"]["sha"],
                "title": pull["title"][:500],
                "author": payload["sender"]["login"],
            }
        case "installation":
            installation = payload["installation"]
            return {
                "action": payload["action"],
                "installation_id": installation["id"],
                "account": installation["account"]["login"],
            }
        case "repository" if payload["action"] == "renamed":
            owner = payload["repository"]["owner"]["login"]
            return {
                "old": f"{owner}/{payload['changes']['repository']['name']['from']}",
                "new": payload["repository"]["full_name"],
            }
    return None


def _changed_files(payload: dict[str, Any]) -> list[str] | None:
    """None when GitHub does not say: new or force-pushed branches, and very large pushes."""
    commits = payload.get("commits") or []
    if payload.get("created") or payload.get("forced") or not 0 < len(commits) < 1000:
        return None
    files = {name for commit in commits for kind in ("added", "removed", "modified") for name in commit[kind]}
    return sorted(files) if len(files) <= 3000 else None
