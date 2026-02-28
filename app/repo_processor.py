from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

MAX_CONTEXT_TOKENS = 12_000

SKIP_DIRECTORIES = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "vendor",
    ".idea",
    ".vscode",
    "coverage",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
}

SKIP_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".svg",
    ".webp",
    ".mp3",
    ".mp4",
    ".wav",
    ".avi",
    ".mov",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".7z",
    ".rar",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".o",
    ".a",
    ".pyc",
    ".pyo",
    ".class",
    ".jar",
    ".lock",
    ".map",
}

SKIP_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Pipfile.lock",
    "poetry.lock",
    "composer.lock",
    "Gemfile.lock",
    "go.sum",
    ".DS_Store",
    "Thumbs.db",
}

PRIORITY_TIER_2 = {
    "package.json",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "Gemfile",
    "composer.json",
    "Makefile",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    ".env.example",
    "requirements.txt",
    "tsconfig.json",
    "webpack.config.js",
    "vite.config.ts",
}

PRIORITY_TIER_3 = {
    "main.py",
    "app.py",
    "index.py",
    "server.py",
    "main.ts",
    "index.ts",
    "app.ts",
    "main.js",
    "index.js",
    "app.js",
    "main.go",
    "main.rs",
    "Main.java",
    "lib.rs",
    "mod.rs",
}


def count_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    if max_tokens <= 0:
        return ""
    max_chars = max_tokens * 4
    return text[:max_chars]


def filter_tree(tree: list[dict]) -> list[dict]:
    filtered: list[dict] = []
    for item in tree:
        if item.get("type") != "blob":
            continue
        path = item.get("path", "")
        if not path:
            continue

        filename = os.path.basename(path)
        path_obj = Path(path)
        directory_parts = set(path_obj.parts[:-1])

        if directory_parts & SKIP_DIRECTORIES:
            continue

        if filename in SKIP_FILENAMES:
            continue

        if any(path.endswith(ext) for ext in SKIP_EXTENSIONS):
            continue

        if path.endswith(".min.js") or path.endswith(".min.css"):
            continue

        if item.get("size", 0) > 100_000:
            continue

        filtered.append(item)

    return filtered


def prioritize_files(filtered_tree: list[dict]) -> list[dict]:
    def score(item: dict) -> tuple[int, int, str]:
        path = item.get("path", "")
        filename = os.path.basename(path)
        depth = path.count("/")

        if filename.upper().startswith("README"):
            return (0, depth, path)
        if filename in PRIORITY_TIER_2:
            return (1, depth, path)
        if filename in PRIORITY_TIER_3:
            return (2, depth, path)
        return (3, depth, path)

    return sorted(filtered_tree, key=score)


def format_repo_metadata(repo_info: dict) -> str:
    topics = repo_info.get("topics") or []
    topics_str = ", ".join(topics) if topics else "None"
    return (
        "## Repository Info\n"
        f"Name: {repo_info.get('name', '')}\n"
        f"Description: {repo_info.get('description', '')}\n"
        f"Primary Language: {repo_info.get('language', '')}\n"
        f"Default Branch: {repo_info.get('default_branch', '')}\n"
        f"Topics: {topics_str}\n"
    )


def format_directory_tree(tree: list[dict]) -> str:
    sorted_paths = sorted(item.get("path", "") for item in tree if item.get("path"))
    lines = ["## Directory Structure"]
    for path in sorted_paths:
        depth = path.count("/")
        indent = "  " * depth
        lines.append(f"{indent}- {path.split('/')[-1]}")
    return "\n".join(lines)


async def build_context(
    owner: str,
    repo: str,
    repo_info: dict,
    tree: list[dict],
    fetch_file_content_func: Callable[[str, str, str], object],
) -> str:
    context_parts: list[str] = []
    current_tokens = 0

    metadata_block = format_repo_metadata(repo_info)
    context_parts.append(metadata_block)
    current_tokens += count_tokens(metadata_block)

    tree_block = format_directory_tree(tree)
    context_parts.append(tree_block)
    current_tokens += count_tokens(tree_block)

    for file_entry in prioritize_files(tree):
        if current_tokens >= MAX_CONTEXT_TOKENS:
            break

        path = file_entry.get("path")
        if not path:
            continue

        content = await fetch_file_content_func(owner, repo, path)
        if not content:
            continue

        file_block = f"\n=== {path} ===\n{content}\n"
        file_tokens = count_tokens(file_block)
        remaining = MAX_CONTEXT_TOKENS - current_tokens

        if file_tokens > remaining:
            truncated = truncate_to_tokens(file_block, max(remaining - 50, 1))
            file_block = f"{truncated}\n... [truncated]"
            file_tokens = count_tokens(file_block)

        context_parts.append(file_block)
        current_tokens += file_tokens

    return "\n".join(context_parts)
