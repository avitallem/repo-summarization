from __future__ import annotations

import json

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from app.github_fetcher import fetch_file_content, fetch_repo_tree, parse_github_url
from app.llm_client import LLMClientError, call_llm
from app.models import ErrorResponse, SummarizeRequest, SummarizeResponse
from app.prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from app.repo_processor import build_context, filter_tree

load_dotenv()

app = FastAPI(title="GitHub Repo Summarizer", version="1.0.0")


@app.post(
    "/summarize",
    response_model=SummarizeResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def summarize(request: SummarizeRequest) -> SummarizeResponse:
    try:
        owner, repo = parse_github_url(request.github_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"status": "error", "message": str(exc)}) from exc

    try:
        repo_info, tree = await fetch_repo_tree(owner, repo)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(status_code=404, detail={"status": "error", "message": "Repository not found or private"}) from exc
        if exc.response.status_code in {403, 429}:
            raise HTTPException(status_code=403, detail={"status": "error", "message": "GitHub API rate limit exceeded"}) from exc
        raise HTTPException(status_code=502, detail={"status": "error", "message": "Failed to fetch repository"}) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail={"status": "error", "message": f"GitHub network error: {exc}"}) from exc

    filtered_tree = filter_tree(tree)
    if not filtered_tree:
        raise HTTPException(status_code=400, detail={"status": "error", "message": "Repository appears empty or has no parsable text files"})

    try:
        context = await build_context(owner, repo, repo_info, filtered_tree, fetch_file_content)
        prompt = USER_PROMPT_TEMPLATE.format(context=context)
        result = await call_llm(SYSTEM_PROMPT, prompt)
        return SummarizeResponse(**result)
    except LLMClientError as exc:
        raise HTTPException(status_code=502, detail={"status": "error", "message": str(exc)}) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail={"status": "error", "message": "LLM returned invalid JSON"}) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail={"status": "error", "message": "LLM timeout"}) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail={"status": "error", "message": f"Internal error: {exc}"}) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
