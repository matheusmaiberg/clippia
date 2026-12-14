<!-- Thanks for the pull request! Keep it focused; small PRs review faster. -->

## Summary

<!-- What does this change and why? Link the issue it closes, if any. -->

Closes #

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Documentation
- [ ] Refactor / internal
- [ ] CI / tooling
- [ ] Other: <!-- describe -->

## How was it tested?

<!-- Commands you ran and what you observed. -->

```
clippia test
py -3.12 -m ruff check .
```

## Checklist

- [ ] I based this branch on `main` and did not push to `main` directly.
- [ ] I added or updated tests for the change.
- [ ] `clippia test` passes locally.
- [ ] `ruff check .` passes locally.
- [ ] I updated the docs (README / app/README.md / app/ARCHITECTURE.md) if behavior changed.
- [ ] I did **not** commit secrets, `content/`, `bruto/`, `.clippia/`, or generated media.
- [ ] New code follows the architecture rules (`cli -> factories -> core`).

## Notes for reviewers

<!-- Anything tricky, out of scope, or that needs a decision. -->
