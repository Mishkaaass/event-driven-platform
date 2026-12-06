#!/usr/bin/env python3
"""Publish a fresh repository explicitly, never overwrite an existing one."""
import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWNER = "Mishkaaass"
REPO = OWNER + "/event-driven-platform"
CHECKS = ["Code quality", "Python tests", "Dependency security", "Secret security",
          "Container security", "Kafka integration", "API and browser security"]
SOURCE = [".github", ".gitignore", ".dockerignore", "Dockerfile", "Dockerfile.postgres", "Dockerfile.kafka", "compose.yaml",
          "requirements.txt", "requirements-dev.txt", "pyproject.toml", "eventlab", "scripts", "tests", "deploy",
          "docs", "README.md", "LICENSE", "SECURITY.md", "Makefile"]


def run(*args, capture=False, data=None):
    proc = subprocess.run(list(args), cwd=ROOT, check=True, text=True, input=data,
                          stdout=subprocess.PIPE if capture else None)
    return proc.stdout.strip() if capture else None


def check_owner():
    actual = run("gh", "api", "user", "--jq", ".login", capture=True)
    if actual.lower() != OWNER.lower():
        raise RuntimeError("Authenticated GitHub user does not match the expected repository owner")


def protect():
    check_owner()
    meta = json.loads(run("gh", "api", "repos/" + REPO, capture=True))
    if meta.get("default_branch") != "main" or not meta.get("permissions", {}).get("admin"):
        raise RuntimeError("Repository must have main and administrator access")
    rulesets = json.loads(run("gh", "api", f"repos/{REPO}/rulesets", capture=True))
    existing = [r for r in rulesets if r.get("name") == "eventlab-main-quality-gates"]
    rules = {"name": "eventlab-main-quality-gates", "target": "branch", "enforcement": "active",
             "bypass_actors": [], "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
             "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
                       {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
                         "dismiss_stale_reviews_on_push": True, "require_code_owner_review": False,
                         "require_last_push_approval": False, "required_review_thread_resolution": True,
                         "allowed_merge_methods": ["squash", "merge", "rebase"]}},
                       {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": True,
                         "do_not_enforce_on_create": False, "required_status_checks": [
                             {"context": name, "integration_id": 15368} for name in CHECKS]}}]}
    if not existing:
        result = json.loads(run("gh", "api", "--method", "POST", f"repos/{REPO}/rulesets", "--input", "-",
                                capture=True, data=json.dumps(rules)))
    elif len(existing) == 1:
        result = json.loads(run("gh", "api", f"repos/{REPO}/rulesets/{existing[0]['id']}", capture=True))
    else:
        raise RuntimeError("Multiple rulesets with expected name; manual review required")
    kinds = {r["type"]: r.get("parameters", {}) for r in result["rules"]}
    required = kinds.get("required_status_checks", {})
    pr = kinds.get("pull_request", {})
    if (result.get("enforcement") != "active" or result.get("bypass_actors") != [] or
            result.get("conditions", {}).get("ref_name") != rules["conditions"]["ref_name"] or
            not {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}.issubset(kinds) or
            required.get("strict_required_status_checks_policy") is not True or
            not pr.get("required_review_thread_resolution") or
            {(s["context"], s.get("integration_id")) for s in required.get("required_status_checks", [])} !=
            {(name, 15368) for name in CHECKS}):
        raise RuntimeError("Ruleset differs from expected protection. Do not enable publishing.")
    branch = json.loads(run("gh", "api", f"repos/{REPO}/branches/main", capture=True))
    if not branch.get("protected"):
        raise RuntimeError("main is not protected; do not enable publishing")
    print("PASS: required checks, pull request protection, no bypass, no force push or deletion")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--public", action="store_true", help="explicitly create a PUBLIC portfolio repository")
    p.add_argument("--protect", action="store_true", help="only verify/create protection on the existing repository")
    args = p.parse_args()
    if not args.apply:
        print(f"Dry run: {'protect' if args.protect else 'create ' + ('PUBLIC' if args.public else 'PRIVATE')} {REPO}")
        print("No changes performed. Add --apply after reviewing.")
        return
    if args.protect:
        protect()
        return
    check_owner()
    if (ROOT / ".git").exists() or (ROOT / ".git").is_symlink():
        raise RuntimeError("Refusing to initialize an existing Git checkout")
    for item in SOURCE:
        target = ROOT / item
        if not target.exists() or target.is_symlink() or (target.is_dir() and any(p.is_symlink() for p in target.rglob("*"))):
            raise RuntimeError("Missing or symlinked source path: " + item)
    run("git", "init", "-b", "main")
    run("git", "add", "--", *SOURCE)
    staged = run("git", "ls-files", capture=True).splitlines()
    if any(name.startswith((".lab/", ".venv/")) or name.endswith((".pem", ".key")) for name in staged):
        raise RuntimeError("Sensitive path staged. Review before committing.")
    run("git", "diff", "--cached", "--check")
    run("git", "commit", "-m", "feat: bootstrap deployment event engineering lab")
    # gh repo create refuses an existing remote repository; never force push.
    run("gh", "repo", "create", REPO, "--public" if args.public else "--private", "--source=.", "--remote=origin", "--push")
    print("Created repository. Installing main protection; if the plan disallows private rulesets, resolve explicitly.")
    protect()
    print("Run and inspect all seven CI gates. CD publication stays disabled until explicitly enabled.")


if __name__ == "__main__":
    main()
