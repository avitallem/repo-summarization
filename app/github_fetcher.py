from __future__ import annotations

import base64
import os
from urllib.parse import urlparse

import httpx

GITHUB_API_BASE = "https://api.github.com"


class GitHubFetcherError(Exception):
    pass


def parse_github_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url.strip())
    if parsed.netloc not in {"github.com", "www.github.com"}:
        raise ValueError("URL must be a github.com repository URL")

    segments = [s for s in parsed.path.strip("/").split("/") if s]
    if len(segments) < 2:
        raise ValueError("GitHub URL must include owner and repository")

    owner = segments[0]
    repo = segments[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if not owner or not repo:
        raise ValueError("Invalid GitHub repository URL")

    return owner, repo


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "repo-summarization-assignment",
    }
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def fetch_repo_tree(owner: str, repo: str) -> tuple[dict, list[dict]]:
    async with httpx.AsyncClient(timeout=30.0, headers=_headers()) as client:
        repo_resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
        repo_resp.raise_for_status()
        repo_data = repo_resp.json()

        default_branch = repo_data["default_branch"]
        tree_resp = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{default_branch}",
            params={"recursive": "1"},
        )
        tree_resp.raise_for_status()
        tree_data = tree_resp.json()

    repo_info = {
        "name": repo_data.get("full_name") or f"{owner}/{repo}",
        "description": repo_data.get("description") or "",
        "language": repo_data.get("language") or "",
        "topics": repo_data.get("topics") or [],
        "default_branch": default_branch,
    }
    tree = tree_data.get("tree", [])
    return repo_info, tree


async def fetch_file_content(owner: str, repo: str, path: str) -> str | None:
    async with httpx.AsyncClient(timeout=30.0, headers=_headers()) as client:
        response = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}")

    if response.status_code == 404:
        return None
    response.raise_for_status()

    data = response.json()
    if isinstance(data, list):
        return None

    if data.get("encoding") == "base64":
        try:
            decoded = base64.b64decode(data.get("content", ""), validate=False)
            return decoded.decode("utf-8", errors="ignore")
        except Exception as exc:  # noqa: BLE001
            raise GitHubFetcherError(f"Failed to decode file {path}: {exc}") from exc

    download_url = data.get("download_url")
    if not download_url:
        return None

    async with httpx.AsyncClient(timeout=30.0, headers=_headers()) as client:
        raw_resp = await client.get(download_url)
        raw_resp.raise_for_status()
        return raw_resp.text
