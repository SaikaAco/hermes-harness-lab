# Hermes Harness Lab

Practical, independently maintained harness improvements for [Hermes Agent](https://github.com/NousResearch/hermes-agent).

This repository is a collection of **code projects**, not a skills tap. Each project has a stable directory, explicit version, compatibility notes and its own evidence boundary. Future projects can be added without renaming existing ones.

## Projects

| Project | Version | Purpose | Status |
|---|---|---|---|
| [Task Continuity](projects/task-continuity/) | 0.1.0 | Durable task records, unfinished-task indexes and terminal archives; reference gateway/session integration | Reusable POSIX core + version-bound integration patch |

Workflow skills are maintained separately in [Saika Hermes Skills](https://github.com/SaikaAco/saika-hermes-skills).

## Safety and compatibility

- These are community projects, not official Nous Research releases or endorsements.
- A preserved patch is **not** an instruction to overwrite upgraded Hermes files.
- Read each project's compatibility notes before integration.
- No credentials, real task records, conversation histories, profile data or operational backups are included.
- No automatic installer modifies your Hermes checkout or starts services.

## Validation

```sh
python3 scripts/validate_repository.py
python3 -m unittest discover -s projects/task-continuity/tests/tools -p 'test_task_checkpoint.py' -v
```

The repository validator checks the declared package, patch identities and privacy boundaries without importing Hermes. The core tests use disposable fixture data; use Python 3.11 on a POSIX platform. Full gateway integration requires a compatible Hermes source tree and separate isolation/verification.

## License and provenance

MIT. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). The upstream copyright and permission notice are retained.
