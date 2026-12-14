# Contributing to mcpvigil

Thank you for your interest in contributing to **mcpvigil**!

## Principles
- Keep runtime dependencies at **zero** (Python 3.10+ standard library only).
- Never print raw secret values in findings, logs, or diff output.
- Every new rule or CLI option must include unit tests in `tests/`.

## Local Development
```bash
git clone https://github.com/bidarx/mcpvigil.git
cd mcpvigil
python -m unittest discover -s tests -v
```

## Pull Requests
1. Fork the repository and create a focused branch.
2. Add or update unit tests covering your change.
3. Ensure `python -m unittest discover -s tests -v` passes cleanly.
4. Open a pull request describing the problem solved and any new rule codes.
