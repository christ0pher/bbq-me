"""Reading the session's repository with git (imperative shell, read-only)."""

import asyncio
from pathlib import Path

from bbq_me.kernel import Refused
from bbq_me.slices.execution.core import CommitInfo

_SEP = "\x1f"
_END = "\x1e"
MAX_DIFF_BYTES = 2_000_000


async def _git(repo: str, *args: str) -> str:
    if not Path(repo).is_dir():  # noqa: ASYNC240 (one stat call)
        raise Refused(f"repository {repo} does not exist (update it with `bbq-me session update --repo`)")
    process = await asyncio.create_subprocess_exec(
        "git", "-C", repo, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await process.communicate()
    if process.returncode != 0:
        raise Refused(f"git {args[0]} failed: {err.decode(errors='replace').strip()}")
    return out.decode(errors="replace")


async def commit_info(repo: str, ref: str) -> CommitInfo:
    out = await _git(repo, "show", "-s", f"--format=%H{_SEP}%s{_SEP}%b{_SEP}%an{_SEP}%cI", f"{ref}^{{commit}}", "--")
    sha, subject, body, author, committed_at = out.rstrip("\n").split(_SEP, 4)
    return CommitInfo(
        sha=sha,
        subject=subject,
        body=body.strip(),
        author=author,
        committed_at=committed_at,
        files=await commit_files(repo, sha),
    )


async def commit_files(repo: str, sha: str) -> tuple[str, ...]:
    """The paths the commit changes (first parent for merges); both names of a rename."""
    out = await _git(repo, "show", "--format=", "--name-status", "-z", "--find-renames", "--first-parent", sha, "--")
    tokens = [t for t in out.split("\0") if t]
    paths: list[str] = []
    index = 0
    while index < len(tokens):
        names = 2 if tokens[index][:1] in ("R", "C") else 1  # R100 old new
        paths += tokens[index + 1 : index + 1 + names]
        index += 1 + names
    return tuple(dict.fromkeys(paths))


async def worktree_changes(repo: str) -> list[str]:
    """Paths with uncommitted changes (staged, unstaged, untracked and not ignored).

    Without optional locks: the agent runs its own git commands in the same repository."""
    out = await _git(repo, "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all")
    tokens = out.split("\0")
    paths: list[str] = []
    index = 0
    while index < len(tokens):
        entry = tokens[index]
        index += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:])
        if entry[0] in ("R", "C") and index < len(tokens):  # `R  new\0old`
            paths.append(tokens[index])
            index += 1
    return paths


async def commit_diff(repo: str, sha: str) -> str:
    """The commit's patch (first parent for merges), cut at MAX_DIFF_BYTES."""
    out = await _git(repo, "show", "--format=", "--patch", "--no-color", "--find-renames", "--first-parent", sha, "--")
    if len(out) > MAX_DIFF_BYTES:
        out = out[:MAX_DIFF_BYTES].rsplit("\n", 1)[0] + "\n"
    return out


async def trailer_commits(repo: str, branch: str | None, since: str | None) -> list[tuple[str, str]]:
    """(sha, Plan-Step trailer value) of commits on `branch` (default HEAD) since `since`."""
    args = ["log", f"--format=%H{_SEP}%(trailers:key=Plan-Step,valueonly,separator=%x2C){_END}"]
    if since:
        args.append(f"--since={since}")
    args += [branch or "HEAD", "--"]
    out = await _git(repo, *args)
    result = []
    for record in out.split(_END):
        record = record.strip()
        if not record:
            continue
        sha, _, trailer = record.partition(_SEP)
        if trailer.strip():
            result.append((sha.strip(), trailer.strip()))
    return result
