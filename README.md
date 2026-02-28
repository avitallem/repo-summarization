# GitHub Repo Summarizer API

A FastAPI service with a single `POST /summarize` endpoint that accepts a public GitHub repository URL and returns a structured summary:
- What the project does
- Main technologies used
- How the repository is organized

## 1) Requirements

- Python 3.10+
- A Nebius Token Factory API key in `NEBIUS_API_KEY`

## 2) Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set:

```bash
NEBIUS_API_KEY=your_real_key
```

## 3) Run

```bash
source .venv/bin/activate
set -a && source .env && set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 4) Test endpoint

```bash
curl -X POST http://localhost:8000/summarize \
  -H "Content-Type: application/json" \
  -d '{"github_url": "https://github.com/psf/requests"}'
```

## Model choice

This implementation uses `meta-llama/Meta-Llama-3.1-70B-Instruct` through Nebius Token Factory because it gives strong instruction-following quality for structured JSON output with reasonable cost/latency for this assignment.

## Repository processing strategy

Because repositories can be large, the service builds context in layers:

1. **Repository metadata first** (name, description, language, topics).
2. **Directory structure next** (all filtered file paths), because it is cheap in tokens and gives global layout.
3. **Priority file selection**:
   - README files
   - manifests/configs (`package.json`, `pyproject.toml`, `requirements.txt`, `Dockerfile`, etc.)
   - common entrypoints (`main.py`, `index.js`, etc.)
   - other files by shallower path depth
4. **Noise filtering** excludes binary/media files, lock files, cache/build directories, minified assets, and files larger than 100KB.
5. **Token-budget control** approximates token count and truncates the final file block if needed.

This ensures useful summaries even for larger repos by preserving the most informative signals first.

## Error handling

Returns `{"status":"error","message":"..."}` with appropriate status codes for:
- invalid GitHub URL (`400`)
- missing/private repo (`404`)
- GitHub rate limit (`403`)
- empty/non-parsable repo (`400`)
- LLM/API/network failures (`502/504/500`)

## Notes

- `NEBIUS_API_KEY` is required.
- Optional `GITHUB_TOKEN` can be provided to increase GitHub API rate limits.
- No API keys are hardcoded.
