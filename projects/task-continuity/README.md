# Task Continuity

**Version 0.1.0 · Python 3.11 · POSIX-oriented**

A durable task-checkpoint core and a preserved Hermes integration patch. This is code—not a skill, a background worker, or a universal installer.

## What it does

- Stores each job in `<root>/<task-id>/TASK.md` as a human-readable Markdown document containing authoritative structured JSON.
- Keeps unfinished-job references and conversation pointers in `<root>/TODO.md`.
- Indexes completed/discarded jobs in `<root>/ARCHIVE.md`; retains their original task records.
- Separates unfinished checklist items from `archived_items` inside each job.
- Enforces explicit goals, session ownership, read-before-write reconciliation and terminal-state handling.
- Preserves atomic-write and interrupted-closure ordering: terminal TASK first, archive second, unfinished index last.

A paused job is still unfinished. A task record is not execution permission or proof that a worker is running.

## Two different deliverables

### 1. Reusable checkpoint core

- [`tools/task_checkpoint.py`](tools/task_checkpoint.py): standalone standard-library module, without implicit Hermes paths.
- [`tests/tools/test_task_checkpoint.py`](tests/tools/test_task_checkpoint.py): original focused regression suite.

The caller supplies the storage root, conversation key and session ID. The module can be studied or used independently of the gateway integration.

```python
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, "projects/task-continuity/tools")
from task_checkpoint import CheckpointStore

with tempfile.TemporaryDirectory() as temporary:
    store = CheckpointStore(Path(temporary).resolve() / "tasks", "demo-chat", "demo-session")
    store.read()
    record = store.write(
        [{"id": "review", "content": "Review the example", "status": "pending"}],
        {"accepted_goal": "Complete the example", "next_action": "Review it"},
    )
    print(record["task_id"])
```

Run the focused core tests from repository root:

```sh
python3 -m unittest discover -s projects/task-continuity/tests/tools -p 'test_task_checkpoint.py' -v
```

Fixtures are temporary and synthetic. This command does not install the integration, inspect your Hermes profile or start a gateway. For persistent use, select an owned, private, non-symlink storage location and retain your own backups.

### 2. Version-bound reference integration

[`patches/continuity-v0.1.0.patch`](patches/continuity-v0.1.0.patch) contains the exact 18-file continuity change set from the qualified customized installation. It includes the full new core/recovery/test files and the changes to existing agent/gateway/session files.

[`manifest.json`](manifest.json) records each target's required preimage and resulting postimage hash. `null` preimage means the file was absent before that installation. The patch and hashes preserve the feature for backup and future porting; they do not include the complete pre-existing customized Hermes checkout.

**Do not blindly apply it to stock Hermes or overwrite files after an update.** The original base was customized. If a preimage differs, integration requires review/porting rather than force, fuzzing away mismatches or replacing the entire upgraded file.

The existing reference wiring works as follows:

1. Gateway passes a stable conversation key to the agent.
2. Turn initialization binds `get_hermes_home() / "tasks"` to that key and the session.
3. The `todo` tool forwards explicit checkpoint updates to the durable store.
4. Subsequent turns receive the checkpoint as context; turn finalization checks consistency.
5. Session recovery and continuation code preserve task identity without turning old history or completion events into fresh authorization.

Data is profile-scoped; code can be shared. The reusable core does not automatically scan project folders, migrate old notes or create a complete cross-profile backlog.

## Verification boundary

The reference integration was independently reviewed and exercised in isolated tests before its original installation, then checked on its original Root gateway. Those results do not certify every future Hermes version or every other profile.

This publication separately validates package hashes/privacy and exercises the exported checkpoint core. Full gateway/session integration tests inside the patch require the matching Hermes environment; the standalone core tests are not a substitute for that integration qualification.

The post-update reconstruction/merge strategy is intentionally deferred. There is no automatic patch reapplication, updater hook or live installer in this release.

## Included and excluded

Included: feature patch, reusable core, focused tests, compatibility hashes and documentation.

Excluded: actual TASK/TODO/ARCHIVE records, conversation identifiers, credentials, profiles, logs, runtime databases, private recovery receipts, machine-specific installers and unrelated working-tree changes.

## Release history

- `task-continuity-v0.1.0`: initial version-pinned reference publication.
