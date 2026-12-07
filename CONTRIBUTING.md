# Contributing to copier-template-copier-template

## Dev setup

Prerequisites: [uv](https://docs.astral.sh/uv/) and [Task](https://taskfile.dev/).

```bash
task dev-setup
```

Run `task --list` to see all available commands.

### Optional dependencies

- [asciinema](https://docs.asciinema.org/manual/cli/quick-start/) for demo video with copiable text

## Running tests

There are two test suites:

- **`tests/`** — tests the template itself: verifies that `copier copy` and `copier update` produce the expected output.
- **`tests/sub_project/`** — tests a project generated *from* your template: verifies that the generated template works end-to-end.

Run both with:

```bash
task test
```

## Releases

Releases are automated via [python-semantic-release](https://python-semantic-release.readthedocs.io/). Preview what the next release would look like with:

```bash
task release
```

### CI setup

The release workflow pushes the release commit and tag with a token from a GitHub App. Unlike `GITHUB_TOKEN`, the app can bypass [rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) that would block the push (e.g. requiring pull requests, status checks or signed commits on the default branch, or restricting `v*` tags), and its pushes start other workflows, such as one triggered by the new tag. Creating the GitHub release still uses `GITHUB_TOKEN`.

1. [Create a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) used only for releases. Give it the repository permission **Contents: Read and write**, turn off its webhook, and only allow it to be installed on your account.
2. Install it on this repository only.
3. If rules on the default branch or on `v*` tags would block the release push, add the app as a bypass actor on them.
4. Under **Settings › Environments**, create a `release` environment and limit its deployment branches to the default branch. Add:
   - a variable `RELEASE_APP_CLIENT_ID`: the app's Client ID
   - a secret `RELEASE_APP_PRIVATE_KEY`: a private key generated in the app's settings

Limiting the environment keeps the private key, which can push to the default branch, from workflows on other branches.

## GitHub Actions lockfile

Workflow dependencies are pinned in [`.github/workflows/actions.lock`](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles), which the `Verify lockfile` workflow checks on every push and pull request. Renovate (44.184.0 or later) regenerates it whenever it updates an action.

The lockfile is generated with the [`gh actions-lock`](https://github.com/github/gh-actions-lock) extension, which is not part of the template. Generate it once after creating the project, and again after adding a workflow or changing any `uses:` by hand:

```bash
gh extension install github/gh-actions-lock
gh actions-lock
git add .github/workflows/
```

`gh actions-lock` keeps tag refs in `uses:` and records each tag's commit in `actions.lock`. It rewrites digest-pinned refs to tags (e.g. `@<sha> # v7.0.1` to `@v7.0.1`), so commit the workflow changes along with it.

The template ships the same tag refs, so `copier update` applies its action updates without conflicts. Rerun `gh actions-lock` after an update that changes a `uses:` line, or the `Verify lockfile` workflow fails.

CI pins the extension with `GH_ACTIONS_LOCK_VERSION` in `verify-lockfile.yml`, which Renovate keeps up to date via the `customManagers:githubActionsVersions` preset.

## Making changes

Template files live under `meta_template/`. After making changes, run `task test` to verify everything works.

To pull in upstream improvements from the meta-template:

```bash
copier update --answers-file .copier-answers.copier-template.yml
# or
task copier-template:template:update
```
