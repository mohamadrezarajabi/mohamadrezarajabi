# Repository language chart

The profile language chart is generated locally by `scripts/update-language-stats.py`.

## Requirements

- Python 3.9+
- [GitHub CLI](https://cli.github.com/)

## Generate or refresh the chart

1. Install GitHub CLI and sign in:
   ```bash
   gh auth login
   ```
2. From the repository root, run:
   ```bash
   python scripts/update-language-stats.py
   ```
3. Commit the updated `language-stats.svg` and `README.md`.

The script asks GitHub for each owned repository's language byte statistics. It includes public and private repositories and forks, but does not clone repositories or download source files. Private repository source code is not sent to any chart-hosting service. Your GitHub CLI authentication stays on your computer; never commit a token or add it to the repository.

GitHub's language endpoint reports byte totals by language. The donut shows each language as a percentage of the combined totals across all owned repositories.
