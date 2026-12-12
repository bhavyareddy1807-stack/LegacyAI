"""GitHub REST API publisher for migrated Java code and verification reports."""

from __future__ import annotations

import base64
import os
from typing import Any

import httpx
from pydantic import BaseModel, Field

from backend.testing.java_runner import extract_class_name

GITHUB_API_BASE = "https://api.github.com"


class PublishRequest(BaseModel):
    """Request payload for `POST /api/publish`."""

    repo_owner: str
    repo_name: str
    branch: str = "migrated-java"
    java_code: str
    report_markdown: str


class PublishResponse(BaseModel):
    """UnifiedResponse envelope for `stage='publishing'`."""

    success: bool
    stage: str = "publishing"
    status: str
    data: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    traceability: list[Any] = Field(default_factory=list)


def _upsert_file(
    client: httpx.Client,
    owner: str,
    repo: str,
    branch: str,
    file_path: str,
    content: str,
    commit_message: str,
) -> str:
    """Create or update a file on a GitHub branch and return the commit SHA."""
    endpoint = f"/repos/{owner}/{repo}/contents/{file_path}"
    existing_sha: str | None = None

    get_resp = client.get(endpoint, params={"ref": branch})
    if get_resp.status_code == 200:
        existing_sha = get_resp.json().get("sha")

    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    body: dict[str, Any] = {
        "message": commit_message,
        "content": encoded,
        "branch": branch,
    }
    if existing_sha:
        body["sha"] = existing_sha

    put_resp = client.put(endpoint, json=body)
    put_resp.raise_for_status()
    return str(put_resp.json().get("commit", {}).get("sha", ""))


def publish_to_github(
    request: PublishRequest,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> PublishResponse:
    """Create branch, commit Java + report, and open a Pull Request via GitHub API."""
    resolved_token = token or os.environ.get("GITHUB_TOKEN")
    if not resolved_token:
        return PublishResponse(
            success=False,
            stage="publishing",
            status="failed",
            data={},
            errors=["GITHUB_TOKEN environment variable is not set."],
        )

    headers = {
        "Authorization": f"Bearer {resolved_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    class_name = extract_class_name(request.java_code)
    java_path = f"migrated/{class_name}.java"
    report_path = "migrated/MIGRATION_REPORT.md"

    try:
        with httpx.Client(
            base_url=GITHUB_API_BASE,
            headers=headers,
            timeout=15.0,
            transport=transport,
        ) as client:
            repo_resp = client.get(f"/repos/{request.repo_owner}/{request.repo_name}")
            repo_resp.raise_for_status()
            default_branch = repo_resp.json().get("default_branch", "main")

            ref_resp = client.get(
                f"/repos/{request.repo_owner}/{request.repo_name}/git/ref/heads/{default_branch}"
            )
            ref_resp.raise_for_status()
            base_sha = ref_resp.json()["object"]["sha"]

            create_ref = client.post(
                f"/repos/{request.repo_owner}/{request.repo_name}/git/refs",
                json={"ref": f"refs/heads/{request.branch}", "sha": base_sha},
            )
            if create_ref.status_code not in (200, 201, 422):
                create_ref.raise_for_status()

            java_sha = _upsert_file(
                client=client,
                owner=request.repo_owner,
                repo=request.repo_name,
                branch=request.branch,
                file_path=java_path,
                content=request.java_code,
                commit_message=f"feat(migration): add {class_name}.java",
            )
            report_sha = _upsert_file(
                client=client,
                owner=request.repo_owner,
                repo=request.repo_name,
                branch=request.branch,
                file_path=report_path,
                content=request.report_markdown,
                commit_message="docs(migration): add equivalence verification report",
            )

            pr_resp = client.post(
                f"/repos/{request.repo_owner}/{request.repo_name}/pulls",
                json={
                    "title": f"LegacyX AI: Migrate {class_name} to Java 21",
                    "head": request.branch,
                    "base": default_branch,
                    "body": request.report_markdown,
                },
            )
            if pr_resp.status_code == 422:
                existing_prs = client.get(
                    f"/repos/{request.repo_owner}/{request.repo_name}/pulls",
                    params={
                        "head": f"{request.repo_owner}:{request.branch}",
                        "state": "open",
                    },
                )
                existing_prs.raise_for_status()
                prs = existing_prs.json()
                pr_url = prs[0]["html_url"] if prs else ""
            else:
                pr_resp.raise_for_status()
                pr_url = pr_resp.json().get("html_url", "")

            return PublishResponse(
                success=True,
                stage="publishing",
                status="completed",
                data={
                    "repo": f"{request.repo_owner}/{request.repo_name}",
                    "branch": request.branch,
                    "base_branch": default_branch,
                    "pr_url": pr_url,
                    "files_committed": [java_path, report_path],
                    "commit_shas": [java_sha, report_sha],
                },
            )
    except httpx.HTTPStatusError as exc:
        return PublishResponse(
            success=False,
            stage="publishing",
            status="failed",
            data={},
            errors=[
                f"GitHub API error {exc.response.status_code}: {exc.response.text}"
            ],
        )
    except httpx.HTTPError as exc:
        return PublishResponse(
            success=False,
            stage="publishing",
            status="failed",
            data={},
            errors=[f"GitHub network error: {exc}"],
        )
