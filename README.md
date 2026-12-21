# Hermes Harness Lab

Start a **new project with ready-to-use agent instructions**, or try a single practice. The portable starter uses short Markdown files for [Hermes Agent](https://github.com/NousResearch/hermes-agent) and other tools that read `AGENTS.md`. No account, active profile or model is needed to assemble it. It does not install Hermes or change your configuration.

## Download a package

ZIPs are [release snapshots](https://github.com/SaikaAco/hermes-harness-lab/releases/latest). For newer component changes, see [Unreleased](CHANGELOG.md#unreleased) and [use the source checkout](#start-a-new-project-from-source). Need only the rules? [Open the exact rulebook used by this checkout](https://raw.githubusercontent.com/SaikaAco/agent-building-rules/8f7eb7a2e0a6a5fba6ca63afe576ae9e90cefebc/BUILDING_RULES.md).

**New here?** [Download Core](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/hermes-harness-core.zip), unzip it into a new folder and read `AGENTS.md` before opening the folder with your agent. No Git or Python required. Don't unzip over an existing project or profile.

| Download | What's inside |
|---|---|
| [Full ZIP](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/hermes-harness-full.zip) | Core plus all 11 optional skills |
| [All skills ZIP](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/hermes-skills-all.zip) | Just the 11 skills, with their support files and notices |
| [Building rules ZIP](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/agent-building-rules.zip) | Just the development rulebook, examples and maintainer check |

Core contains all nine guidance modules, including the rulebook. **No package includes Hermes Desktop or installs anything.** For an existing project, read the guidance first and adopt only what you need.

### Download one skill

| Purpose | Individual ZIPs |
|---|---|
| Clarify a decision | [WF](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/wf.zip) · [Wayfinder](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/wayfinder.zip) · [Bounded Grilling](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/bounded-grilling.zip) |
| Show an idea | [Visual Briefs](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/burnable-visual-briefs.zip) · [Prototype](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/prototype.zip) |
| Plan work | [To Spec](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/to-spec.zip) · [To Tickets](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/to-tickets.zip) · [Kanban Workflows](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/kanban-workflows.zip) |
| Manage the setup | [Context Budget](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/context-budget-orchestration.zip) · [Skill Lifecycle](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/skill-lifecycle-management.zip) · [Backup & Recovery](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/hermes-backup-recovery.zip) |

Read `skills/<name>/SKILL.md` and keep the whole skill folder together. **Prototype requires Wayfinder.** WF uses Wayfinder for its optional evidence workflow. See [how to inspect and install one skill](https://github.com/SaikaAco/saika-hermes-skills#inspect-and-install-one-skill).

[Release notes and versions](https://github.com/SaikaAco/hermes-harness-lab/releases/latest) · [SHA-256 checksums](https://github.com/SaikaAco/hermes-harness-lab/releases/latest/download/SHA256SUMS). Choose a named ZIP, not GitHub's automatic source archive.

## Start a new project from source

From a private directory containing a reviewed checkout named `hermes-harness-lab`, use Python 3.11+ on a POSIX filesystem. Choose a **new** directory outside any live profile or existing project.

```sh
python3 -I -S -B hermes-harness-lab/projects/starter/export.py --project --only principles permissions roles research wiki delegation testing workspace --out my-project
```

This creates `my-project/AGENTS.md` and `my-project/guidance/`. Read the short routing file before opening the project with an agent. The files apply only where your client loads them; they are not access controls. For one practice, replace the list with `permissions`. For all nine, add `--project` to the `--all` example below. **Omit `--project` for a passive review copy.**

## Try one practice

Open [permissions](projects/starter/permissions.md). Read it alongside this request: **“Draft a reply to the customer.”** A draft is the endpoint. Sending it requires separate authority. You can use that distinction without changing a single setting.

Each row stands alone. Choose by the decision you need to make. The last column describes what you supply **when applying** the guidance, not extra packages to install.

| Component | Use it for | Local input or boundary |
|---|---|---|
| [principles](projects/starter/principles.md) | Decide whether to keep, repair or do without an approach | Desired outcome, last working result and constraints |
| [permissions](projects/starter/permissions.md) | Reuse current guidance without reusing an approval | Actual actor, target and authority |
| [roles](projects/starter/roles.md) | Give a specialist a bounded assignment | Fill in the role, data limits and allowed effects |
| [research](projects/starter/research.md) | Check a claim against dated sources and contrary evidence | Permitted sources; no search service required |
| [wiki](projects/starter/wiki.md) | Keep conclusions linked to evidence and prior findings | Authorized collection for edits; no memory integration |
| [development](https://github.com/SaikaAco/agent-building-rules) | Plan, implement, debug, verify and hand off software | Matching public rulebook file below; use existing project records |
| [delegation](projects/starter/delegation.md) | Scope independent work and reconcile returns | Named owner; actual delegation needs separate authority |
| [testing](projects/starter/testing.md) | Assess isolation before startup | Real containment and permission before running anything |
| [workspace](projects/starter/workspace.md) | Keep durable inputs with their owner | Local storage and retention policy; no cleanup authority |

## Export a review copy offline

Use a trusted **Python 3.11+** interpreter, standard library only, on a POSIX filesystem. The Markdown itself is platform independent. Start in an existing private, non-live directory you control, with no concurrent writers. Keep the reviewed Lab source at `hermes-harness-lab/` beneath it. Save the exact source revision you chose, not just a branch name. Use original bytes, including LF line endings.

**One component** (or give `--only` several names separated by spaces):

```sh
python3 -I -S -B hermes-harness-lab/projects/starter/export.py --only permissions --out review-one
```

**All nine**, including development: separately obtain the [matching public rulebook](https://github.com/SaikaAco/agent-building-rules/blob/8f7eb7a2e0a6a5fba6ca63afe576ae9e90cefebc/BUILDING_RULES.md) if you have permission to use it. Place its checkout alongside the Lab or point `--rules` at the standalone `BUILDING_RULES.md`. The required file SHA-256 is `bcc344b22515943d420d076cd482073c8a2bd5ed7bcd945fe3eaa2a2dd098fb5`. A different revision is not silently substituted. The Lab source checkout does not contain the rulebook. The Core and Full ZIPs include it as a separate work, not covered by the Lab license.

```sh
python3 -I -S -B hermes-harness-lab/projects/starter/export.py --all --rules agent-building-rules/BUILDING_RULES.md --out review-all
```

For development alone, replace `--all` with `--only development` and choose a fresh output name. For **all Lab guidance without the rulebook**, use:

```sh
python3 -I -S -B hermes-harness-lab/projects/starter/export.py --only principles permissions roles research wiki delegation testing workspace --out review-lab
```

**What the exporter checks:** selection, required input, exact source hashes and a new output directory outside the Lab. Use ordinary paths without symbolic links or `..`, an existing parent and a non-hidden final name. It refuses `.hermes` paths and the directory identified by `HERMES_HOME` or its descendants. It cannot identify every live location or enforce isolation. Keep both inputs and output away from profiles, active worktrees, watched folders and services. It never downloads, merges, overwrites or cleans up. If a write is interrupted, treat the directory as incomplete. Resolve the cause and choose another new path.

## Use, check and remove

1. After a successful exit, open `README.md` (`guidance/README.md` in project mode). Check that its links name exactly your selection. Each points to a byte-for-byte copy; the index lists the SHA-256 values. Every export also includes the Lab `LICENSE` and `NOTICE.md`. Only project mode writes `AGENTS.md`. No skills, runtime patches or profile files are installed.
2. Review the relevant file. Supply it directly with a task or, with permission, add a narrow reference in your existing project instructions. For example: “For research tasks, read `review-lab/research.md` before assessing claims. Use only the supplied public reports.” Adjust the path to a durable, accessible location. Preserve existing instructions. Do not paste the entire set into every role.
3. In a fresh session rooted at your new project, ask which project instructions are available and which file governs a draft-only request. With `permissions` selected, expect `guidance/permissions.md` and no delivery action. If your client does not load `AGENTS.md`, supply the reviewed instructions explicitly. A correct answer does not prove access control. These texts cannot grant access, constrain tools, isolate tests or authorize a release.
4. To remove **any component**, stop supplying that file and withdraw only your own reference with authority. To update, export to another new directory, compare the relevant files and change only approved references. Restore the previous reference to roll back. Retain dependent records and apply your own retention policy to unreferenced copies. There is no service or uninstall command.

**Optional skills** live in [Saika Hermes Skills](https://github.com/SaikaAco/saika-hermes-skills), a separately maintained tap. Review each package’s compatibility, permissions and notices independently. The source exporter does not select or install skills.

## Historical reference · Task Continuity 0.1.0

[Task Continuity](projects/task-continuity/) preserves a POSIX checkpoint core, its tests and a version-bound gateway/session patch. The patch requires specific preimages from a customized environment. It is **not** a starter step or a general upgrade path.

## Safety and compatibility

- These are community projects, not official Nous Research releases or endorsements.
- A preserved patch is **not** an instruction to overwrite upgraded Hermes files.
- Read each project's compatibility notes before integration.
- No credentials, real task records, conversation histories, profile data or operational backups are included.
- No automatic installer modifies your Hermes checkout or starts services.

## Repository validation for maintainers

Use a clean, reviewed source tree with no extra files. The second command is only for the historical core, not a prerequisite for the starter.

```sh
python3 scripts/validate_repository.py
python3 -m unittest discover -s projects/task-continuity/tests/tools -p 'test_task_checkpoint.py' -v
```

The repository validator checks the exact inventory, historical patch identities and privacy patterns without importing Hermes. It does not exercise the exporter. For starter changes, review the pins in [export.py](projects/starter/export.py), exercise the examples above and compare exported files against the intended sources. Verify that wrong inputs and reused destinations fail without changing existing files. The core tests use disposable fixture data; use Python 3.11 on a POSIX platform. Full gateway integration requires a compatible Hermes source tree and separate isolation/verification.

## License and provenance

Lab material: MIT. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). The upstream copyright and permission notice are retained. External projects have separate terms; see the [rulebook acknowledgments](https://github.com/SaikaAco/agent-building-rules#acknowledgments).
