"""Tests for release_auth feature."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml


def _release_job(sub_project: Path) -> dict[str, Any]:
    workflow = sub_project / '.github' / 'workflows' / 'release.yml'
    return yaml.safe_load(workflow.read_text())['jobs']['release']


def _step(job: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((s for s in job['steps'] if s.get('name') == name), None)


@pytest.mark.parametrize(
    ('sub_project', 'expected_token'),
    [
        ({'vcs_platform': 'github'}, '${{ secrets.GITHUB_TOKEN }}'),
        (
            {'vcs_platform': 'github', 'release_auth': 'github_token'},
            '${{ secrets.GITHUB_TOKEN }}',
        ),
        (
            {'vcs_platform': 'github', 'release_auth': 'github_app'},
            '${{ steps.app-token.outputs.token }}',
        ),
        (
            {'vcs_platform': 'github', 'release_auth': 'pat'},
            '${{ secrets.RELEASE_TOKEN }}',
        ),
    ],
    indirect=['sub_project'],
)
def test_release_auth_token(sub_project: Path, expected_token: str) -> None:
    """Semantic Release pushes with the chosen token."""
    job = _release_job(sub_project)
    semantic_release = _step(job, 'Semantic Release')
    assert semantic_release is not None
    assert semantic_release['env']['GH_TOKEN'] == expected_token

    # Creating the GitHub release isn't a push, so GITHUB_TOKEN is always enough
    publish = _step(job, 'Publish to GitHub Releases')
    assert publish is not None
    assert publish['with']['github_token'] == '${{ secrets.GITHUB_TOKEN }}'  # noqa: S105


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, False),
        ({'vcs_platform': 'github', 'release_auth': 'github_app'}, True),
        ({'vcs_platform': 'github', 'release_auth': 'pat'}, False),
    ],
    indirect=['sub_project'],
)
def test_release_auth_app_token_step(sub_project: Path, expected: bool) -> None:
    """Only the GitHub App choice mints a token, before checkout."""
    job = _release_job(sub_project)
    step = _step(job, 'Create release token')
    assert (step is not None) == expected
    if step is not None:
        assert job['steps'][0] is step
        assert step['id'] == 'app-token'
        assert step['with'] == {
            'client-id': '${{ vars.RELEASE_APP_CLIENT_ID }}',
            'private-key': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}',
            'permission-contents': 'write',
        }


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, False),
        ({'vcs_platform': 'github', 'release_auth': 'github_app'}, True),
        ({'vcs_platform': 'github', 'release_auth': 'pat'}, True),
        (
            {
                'vcs_platform': 'github',
                'release_auth': 'github_token',
                'release_approval': True,
            },
            True,
        ),
        (
            {
                'vcs_platform': 'github',
                'release_auth': 'pat',
                'release_approval': True,
            },
            True,
        ),
    ],
    indirect=['sub_project'],
)
def test_release_auth_environment(sub_project: Path, expected: bool) -> None:
    """Release credentials live in the `release` environment, shared with approval."""
    job = _release_job(sub_project)
    assert (job.get('environment') == 'release') == expected


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, None),
        ({'vcs_platform': 'github', 'release_auth': 'github_app'}, False),
        ({'vcs_platform': 'github', 'release_auth': 'pat'}, False),
    ],
    indirect=['sub_project'],
)
def test_release_auth_checkout_credentials(
    sub_project: Path, expected: bool | None
) -> None:
    """With a bypass token, checkout persists no credentials and gets no token.

    A persisted token would be readable by every later step, and a persisted
    GITHUB_TOKEN would be sent in place of the token in PSR's push URL.
    """
    checkout = _step(_release_job(sub_project), 'Checkout')
    assert checkout is not None
    assert checkout['with'].get('persist-credentials') == expected
    assert 'token' not in checkout['with']


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, 'release_auth=github_app'),
        (
            {'vcs_platform': 'github', 'release_auth': 'github_app'},
            'RELEASE_APP_PRIVATE_KEY',
        ),
        ({'vcs_platform': 'github', 'release_auth': 'pat'}, 'RELEASE_TOKEN'),
    ],
    indirect=['sub_project'],
)
def test_release_auth_contributing(sub_project: Path, expected: str) -> None:
    """CONTRIBUTING.md explains the setup for the chosen token."""
    contributing = (sub_project / 'CONTRIBUTING.md').read_text()
    assert expected in contributing
    # The old advice named a secret the workflow never read
    assert 'named `GH_TOKEN`' not in contributing


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, True),
        ({'vcs_platform': 'github', 'include_semantic_release': False}, False),
        ({'vcs_platform': 'gitlab'}, False),
        ({'vcs_platform': ''}, False),
    ],
    indirect=['sub_project'],
)
def test_release_auth_asked_only_for_github_releases(
    sub_project: Path, expected: bool
) -> None:
    """Only asked (and recorded) when there's a GitHub release workflow."""
    answers = yaml.safe_load(
        (sub_project / '.copier-answers.copier-template.yml').read_text()
    )
    assert ('release_auth' in answers) == expected


@pytest.mark.parametrize(
    ('sub_project', 'expected'),
    [
        ({'vcs_platform': 'github'}, False),
        ({'vcs_platform': 'github', 'release_auth': 'github_app'}, True),
        ({'vcs_platform': 'github', 'release_auth': 'pat'}, True),
        (
            {
                'vcs_platform': 'github',
                'release_auth': 'pat',
                'release_approval': True,
            },
            True,
        ),
    ],
    indirect=['sub_project'],
)
def test_release_auth_skips_release_commit(sub_project: Path, expected: bool) -> None:
    """Release commits pushed with a non-GITHUB_TOKEN token don't release again."""
    condition = _release_job(sub_project)['if']
    assert '!github.event.repository.fork' in condition

    prefix_re = r"startsWith\(github\.event\.head_commit\.message, '([^']+)'\)"
    match = re.search(prefix_re, condition)
    assert (match is not None) == expected
    if match:
        pyproject = tomllib.loads((sub_project / 'pyproject.toml').read_text())
        commit_message = pyproject['tool']['semantic_release']['commit_message']
        assert commit_message.startswith(match[1])
