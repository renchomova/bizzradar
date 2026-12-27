#!/bin/bash
# Letenky – prvé publikovanie na GitHub + zapnutie GitHub Pages (web/)
set -e
cd "$(dirname "$0")"

if ! gh auth status >/dev/null 2>&1; then
  echo "Najprv sa prihlás do GitHubu:  gh auth login"
  exit 1
fi

OWNER=$(gh api user -q .login)
REPO="letenky"

if [ ! -d .git ]; then
  git init -q -b main
fi

if ! git remote get-url origin >/dev/null 2>&1; then
  gh repo create "$REPO" --public --source=. --remote=origin --push
else
  git push -u origin main
fi

# zapni GitHub Pages cez Actions (build_type=workflow) – deploy rieši .github/workflows/refresh.yml
if ! gh api "repos/$OWNER/$REPO/pages" >/dev/null 2>&1; then
  gh api --method POST "repos/$OWNER/$REPO/pages" \
    -f build_type=workflow >/dev/null || true
fi

# Actions potrebuje povolenie zapisovať (GITHUB_TOKEN)
gh api --method PUT "repos/$OWNER/$REPO/actions/permissions/workflow" \
  -f default_workflow_permissions=write >/dev/null 2>&1 || true

echo "Hotovo: https://$OWNER.github.io/$REPO/"
