# Repository language chart

The profile's donut chart is generated from GitHub language byte statistics.

## Data scope and privacy

- Includes every **public repository owned by this account**, including forks.
- Does **not** query, clone, or otherwise access private repositories.
- Private-repository language totals can be included only if you manually add aggregate byte counts to `private-language-totals.json`. Do not add source code, tokens, or credentials.
- No repository source files are downloaded. The chart is a locally generated SVG.

Because private repositories are intentionally excluded from automatic collection, the chart will not represent private-project language usage unless you supply those aggregate numbers yourself.

## Generate locally

Requirements: Python 3.9+ and [GitHub CLI](https://cli.github.com/).

```bash
gh auth login
python scripts/update-language-stats.py
```

The script calls the GitHub language-metadata endpoint for public repositories and writes `language-stats.svg`. Commit the updated SVG to refresh the profile chart.

The percentages are based on GitHub's reported language byte totals, not repository counts or skill level.
