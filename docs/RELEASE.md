# Release and repository protection

## Initial publishing

Complete the local integration drill first. The archive does not contain `.git`,
credentials or CI attestations. The publisher uses the already authenticated GitHub
CLI, verifies the expected owner `Mishkaaass`, stages source paths only and never
force-pushes or modifies an existing repository. Dry run:

```bash
python scripts/publish.py
```

Create privately after reviewing:

```bash
python scripts/publish.py --apply
```

Or explicitly choose a public portfolio repository **only when you have checked
there are no secrets or private company data**:

```bash
python scripts/publish.py --apply --public
```

The initial push necessarily precedes creation of the branch ruleset. The script
installs/verifies an active ruleset for main with no bypass, PR required, deletion
and force push blocked, strict required checks from GitHub Actions. For a solo
portfolio, zero independent approving reviews are required (not a team production
policy). Some private repository plans do not support rulesets; if protection
fails, do not enable CD. Check GitHub settings and rerun only protection:

```bash
python scripts/publish.py --apply --protect
```

If publishing stops after the initial Git commit or after repository creation,
inspect `git status`, `git remote -v`, `gh repo view` and use the appropriate
non-destructive recovery. Do not rerun initial creation in an existing checkout.

## Quality gates (seven)

- Code quality (Ruff, Bandit, syntax)
- Python tests (unit/API/policy fixtures)
- Dependency security (pip-audit for runtime and development requirements)
- Secret security (Gitleaks full history)
- Container security (resolved Compose policy, Trivy for all runtime images)
- Kafka integration (actual runtime, two producers, lag/alerts, replay, DLQ,
  crash-window and process recovery, real Grafana query and browser learner path)
- API and browser security (authorization, host, schema, CSP, actual UI fixture)

Review the GitHub Actions jobs on the exact main commit. Required CI is separate
from publishing. After main is protected and all seven checks are green, explicitly
enable candidate publication:

```bash
gh variable set PUBLISH_IMAGE --body true --repo Mishkaaass/event-driven-platform
gh workflow run ci.yml --ref main --repo Mishkaaass/event-driven-platform
```

Publication on a trusted main run builds an unapproved GHCR candidate with SBOM
and provenance, scans the exact digest and actual resolved dependencies, starts
that candidate, verifies its behavior, stops the isolated lab, and only then
promotes `sha-<full commit>`. A candidate tag or green unit test alone is not a
release. No real deployment target is contacted. A GHCR package may have its own
visibility setting; never publish it publicly without checking the contents.

## Completion criteria

- [ ] Fresh local launch and browser UI verified.
- [ ] Real Kafka integration, one-shot commit-gap crash with actual Docker restart
  evidence, backlog alert and container outage drill pass.
- [ ] Actual browser learner path passes on the live stack.
- [ ] All seven CI gates green on current main.
- [ ] Active ruleset readback verifies required checks, no bypass and PR policy.
- [ ] Verified CD image digest promoted after exact-digest integration.
- [ ] README, MIT, security boundaries, three OS guides and guided exercises reviewed.
- [ ] No open unintended PRs/issues or secrets.
- [ ] Any remaining high/unfixed vulnerabilities reviewed and documented.

The checklist is release-specific; a successful earlier PR is not evidence that a later main revision or candidate has passed. If a security gate fails, fix the cause; never turn it off to make
CI green.

See [dependency update policy](DEPENDENCY_POLICY.md) for supported runtime series and migration review. See [verification](VERIFICATION.md) for historical hosted evidence and its exact scope.
