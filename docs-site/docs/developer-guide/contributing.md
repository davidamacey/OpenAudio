---
sidebar_position: 5
---

# Contributing

1. Open an [issue](https://github.com/davidamacey/OpenAudio/issues) for a bug or an idea.
2. Work on a branch.
3. Use conventional commit messages: `type(scope): summary`, for example `fix(api): refuse an empty file`.
4. Add a test that fails without your change.
5. Run the [hooks and tests](./testing.md). Do not skip a hook.
6. Open a pull request.

## Rules of the code

- SQL only in `backend/app/repositories/`.
- Routes stay thin; logic goes in `services/`; long work goes to a job.
- Model code only in `backend/app/ml/runners/`.
- A schema change is a migration.
- Do not edit generated files, such as the frontend API types.

By contributing you agree that your work is licensed AGPL-3.0.

Report security problems privately, through GitHub security advisories.
