#!/usr/bin/env bash
# Create public GitHub repo pedjaurosevic/rattlebolt, push main, and enable GitHub Pages.
# Requires: `gh auth login -h github.com` (now fixed at ~/.local/bin/gh -> /usr/bin/gh).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$ROOT"

gh auth status >/dev/null

if ! git remote get-url origin >/dev/null 2>&1; then
  gh repo create pedjaurosevic/rattlebolt \
    --public \
    --description "Proof-carrying completion gate for AI coding agents (Rattle/AnTT kernel + 380 MB local GGUF verifier + MCP & hard Stop hooks)" \
    --homepage "https://pedjaurosevic.github.io/rattlebolt/" \
    --source=. \
    --remote=origin \
    --push
else
  git push -u origin main
fi

# Enable GitHub Pages from GitHub Actions workflow (.github/workflows/pages.yml)
gh api --method POST repos/pedjaurosevic/rattlebolt/pages -f build_type=workflow 2>/dev/null \
  || gh api --method PUT repos/pedjaurosevic/rattlebolt/pages -f build_type=workflow 2>/dev/null \
  || true

echo "GitHub live: https://github.com/pedjaurosevic/rattlebolt"
echo "Website URL: https://pedjaurosevic.github.io/rattlebolt/"
