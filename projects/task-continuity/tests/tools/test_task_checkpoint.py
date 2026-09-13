"""Source-only tests; parent must admit an isolated unittest launch.

Direct file import avoids tools/__init__, registry, and repository pytest hooks.
Set TMPDIR to an admitted private disposable directory before interpreter start.
No network, subprocess, Hermes imports, or profile discovery is performed here.
"""
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

_MODULE = Path(__file__).resolve().parents[2] / "tools" / "task_checkpoint.py"
_SPEC = importlib.util.spec_from_file_location("candidate_task_checkpoint", _MODULE)
checkpoint = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(checkpoint)
CheckpointStore = checkpoint.CheckpointStore


def item(identifier="a", status="pending"):
    return {"id": identifier, "content": "Work " + identifier, "status": status}


@unittest.skipUnless(os.name == "posix", "Requires POSIX flock and private modes")
class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="checkpoint-unit-")
        self.addCleanup(self.tmp.cleanup)
        # macOS default /var is a symlink; canonicalize only the test fixture base.
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / "tasks"
        self.store = CheckpointStore(self.root, "synthetic-conversation", "session-a")

    def create(self, items=None, **fields):
        return self.store.write([item()] if items is None else items,
                                {"accepted_goal": "Finish the approved candidate", **fields})

    def record_path(self, record):
        return self.root / record["task_id"] / "TASK.md"

    def pointer_path(self):
        return self.root / "TODO.md"

    def document(self, name="TODO.md"):
        text = (self.root / name).read_text()
        return json.loads(text.split("```json\n", 1)[1].rsplit("\n```", 1)[0])

    def selected_id(self):
        return self.document()["conversations"].get(self.store.conversation_hash)

    def test_new_read_pointer_consistency_and_private_modes(self):
        self.assertIsNone(self.store.read())
        record = self.create(open_ends=["review"], next_action="Review candidate")
        self.assertEqual(record["revision"], 1)
        self.assertRegex(record["task_id"], r"^[0-9a-f]{32}$")
        pointer = self.document()
        self.assertEqual(pointer["schema_version"], 2)
        self.assertEqual(record["schema_version"], 2)
        self.assertEqual(self.selected_id(), record["task_id"])
        self.assertEqual(set(pointer), {"schema_version", "active_tasks", "conversations"})
        self.assertEqual(pointer["active_tasks"][record["task_id"]], {
            "conversation_hash": self.store.conversation_hash, "record": record["task_id"] + "/TASK.md"})
        self.assertFalse((self.root / (self.store.conversation_hash + ".json")).exists())
        self.assertEqual(CheckpointStore(self.root, "synthetic-conversation", "session-a").read(), record)
        text = self.record_path(record).read_text()
        self.assertTrue(text.startswith("# Task " + record["task_id"]))
        self.assertEqual(json.loads(text.split("```json\n", 1)[1].rsplit("\n```", 1)[0]), record)
        for path, mode in ((self.root, 0o700), (self.record_path(record).parent, 0o700),
                           (self.record_path(record), 0o600), (self.pointer_path(), 0o600)):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)

    def test_read_without_task_has_no_filesystem_side_effect(self):
        self.assertFalse(self.root.exists())
        self.assertIsNone(self.store.read())
        self.assertIsNone(self.store.checkpoint_turn())
        self.assertFalse(self.root.exists())

    def test_missing_goal_rejected(self):
        for fields in (None, {}, {"accepted_goal": "   "}, {"next_action": "continue"}):
            with self.subTest(fields=fields), self.assertRaises(checkpoint.CheckpointError):
                self.store.write([item()], fields)
        self.assertFalse(self.pointer_path().exists())

    def test_preserve_completed_evidence_and_omitted_fields(self):
        self.create([item("done", "completed"), item()], open_ends=["review"],
                    completed_evidence=["saved report"], exclusions=["no live changes"])
        record = self.store.write([item()], {"completed_evidence": ["new report"]})
        self.assertEqual(record["items"], [item()])
        self.assertIn(item("done", "completed"), record["archived_items"])
        self.assertEqual(record["completed_evidence"], ["saved report", "new report"])
        self.assertEqual(record["open_ends"], ["review"])
        self.assertEqual(record["exclusions"], ["no live changes"])
        self.assertEqual(self.store.write([item()], {"completed_evidence": []}), record)

    def test_unfinished_omission_rejected_explicit_terminal_update_allowed(self):
        record = self.create()
        before = self.record_path(record).read_bytes()
        with self.assertRaisesRegex(checkpoint.CheckpointError, "Unfinished"):
            self.store.write([])
        self.assertEqual(self.record_path(record).read_bytes(), before)
        terminal = self.store.write([item(status="cancelled")])
        self.assertEqual(self.store.write([]), terminal)
        with self.assertRaisesRegex(checkpoint.CheckpointError, "Terminal"):
            self.store.write([item()])

    def test_unchanged_turn_and_write_do_not_churn_timestamp_or_inode(self):
        record = self.create(running_handles=[{"handle": "saved-only-not-live"}])
        path = self.record_path(record)
        before = (path.stat().st_ino, path.stat().st_mtime_ns, path.read_bytes())
        self.assertEqual(self.store.checkpoint_turn(), record)
        self.assertEqual(self.store.write([item()]), record)
        self.assertEqual((path.stat().st_ino, path.stat().st_mtime_ns, path.read_bytes()), before)
        self.assertEqual(record["status"], "pending")
        self.assertIn("not permission", self.store.render())
        updated = self.store.write([item()], {"next_action": "Review"})
        self.assertEqual(updated["revision"], record["revision"] + 1)
        self.assertGreater(updated["updated_at"], record["updated_at"])
        self.assertEqual(updated["created_at"], record["created_at"])

    def test_stale_revision_poisoned_until_explicit_read(self):
        self.create()
        other = CheckpointStore(self.root, "synthetic-conversation", "session-a")
        other.read()
        self.store.write([item()], {"next_action": "new evidence"})
        with self.assertRaises(checkpoint.StaleCheckpointError):
            other.write([item()], {"next_action": "stale"})
        with self.assertRaises(checkpoint.ReconcileRequiredError):
            other.write([item()], {"next_action": "retry without reconciliation"})
        with self.assertRaises(checkpoint.ReconcileRequiredError):
            other.checkpoint_turn()
        self.assertIn("reconciliation", other.render())
        other.read()
        self.assertEqual(other.write([item()], {"next_action": "reconciled"})["next_action"], "reconciled")

    def test_read_required_for_existing_record_and_missing_read_cas(self):
        other = CheckpointStore(self.root, "synthetic-conversation", "session-a")
        self.assertIsNone(other.read())
        self.create()
        with self.assertRaises(checkpoint.StaleCheckpointError):
            other.write([item()], {"accepted_goal": "Different"}, new_task=True)
        unread = CheckpointStore(self.root, "synthetic-conversation", "session-a")
        with self.assertRaises(checkpoint.ReconcileRequiredError):
            unread.write([item()])

    def test_session_mismatch_and_exact_explicit_resume(self):
        old = self.create()
        other = CheckpointStore(self.root, "synthetic-conversation", "session-b")
        self.assertEqual(other.read()["session_id"], "session-a")
        self.assertIn("SESSION MISMATCH", other.render())
        with self.assertRaises(checkpoint.SessionMismatchError):
            other.write([item()])
        with self.assertRaises(checkpoint.SessionMismatchError):
            other.checkpoint_turn()
        with self.assertRaises(checkpoint.CheckpointError):
            other.write([item()], {"resume_task_id": "../other"})
        resumed = other.write([item()], {"resume_task_id": old["task_id"]})
        self.assertEqual(resumed["session_id"], "session-b")
        self.assertEqual(resumed["task_id"], old["task_id"])
        self.assertNotIn("resume_task_id", resumed)
        with self.assertRaises(checkpoint.StaleCheckpointError):
            self.store.write([item()])

    def test_new_task_preserves_old_and_stale_pointer_is_rejected(self):
        old = self.create(completed_evidence=["retain"])
        before = self.record_path(old).read_bytes()
        other = CheckpointStore(self.root, "synthetic-conversation", "session-b")
        other.read()
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([item()], {"accepted_goal": "Changed"})
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([], new_task=True)
        new = other.write([], {"accepted_goal": "A separate approved task"}, new_task=True)
        self.assertNotEqual(new["task_id"], old["task_id"])
        self.assertEqual(new["revision"], 1)
        self.assertEqual(self.record_path(old).read_bytes(), before)
        self.assertEqual(self.selected_id(), new["task_id"])
        self.assertEqual(set(self.document()["active_tasks"]), {old["task_id"], new["task_id"]})
        with self.assertRaises(checkpoint.StaleCheckpointError):
            self.store.write([item()], {"resume_task_id": old["task_id"]})

    def test_symlink_rejection_root_ancestor_record_pointer_and_lock(self):
        target = self.base / "real"
        target.mkdir(mode=0o700)
        alias = self.base / "alias"
        alias.symlink_to(target, target_is_directory=True)
        for path in (alias, alias / "nested"):
            with self.subTest(path=path), self.assertRaises((OSError, checkpoint.CheckpointError)):
                CheckpointStore(path, "synthetic", "session").read()
        record = self.create()
        for path in (self.record_path(record), self.pointer_path(), self.root / ".checkpoint.lock"):
            saved = path.with_name(path.name + ".saved")
            path.rename(saved)
            path.symlink_to(saved)
            try:
                with self.subTest(path=path), self.assertRaises((OSError, checkpoint.CheckpointError)):
                    self.store.read()
            finally:
                path.unlink()
                saved.rename(path)
        directory = self.record_path(record).parent
        saved = directory.with_name(directory.name + "-saved")
        directory.rename(saved)
        directory.symlink_to(saved, target_is_directory=True)
        with self.assertRaises((OSError, checkpoint.CheckpointError)):
            self.store.read()

    def test_invalid_pointer_id_and_bounded_read(self):
        self.create()
        path = self.pointer_path()
        pointer = self.document()
        pointer["conversations"][self.store.conversation_hash] = "../escape"
        path.write_bytes(self.store._document("Active tasks", pointer))
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.read()
        path.write_bytes(b" " * (checkpoint.MAX_POINTER_BYTES + 1))
        with self.assertRaisesRegex(checkpoint.CheckpointError, "read limit"):
            self.store.read()

    def test_returned_records_are_detached_and_unknown_fields_rejected(self):
        record = self.create(open_ends=[{"detail": "keep"}])
        record["open_ends"][0]["detail"] = "caller mutation"
        self.assertEqual(self.store.checkpoint_turn()["open_ends"], [{"detail": "keep"}])
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([item()], {"arbitrary_path": "/not/allowed"})

    def test_close_archives_job_and_preserves_canonical_record_and_evidence(self):
        old = self.create(completed_evidence=["saved artifact"])
        late = CheckpointStore(self.root, "synthetic-conversation", "session-a")
        late.read()
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([item()], {"status": "completed"})
        done = self.store.write([item(status="completed")], {
            "status": "completed", "close_reason": "Accepted verification", "completed_evidence": ["pass"]})
        self.assertEqual(done["task_id"], old["task_id"])
        self.assertEqual(done["items"], [])
        self.assertEqual(done["archived_items"], [item(status="completed")])
        self.assertEqual(done["closed_at"], done["updated_at"])
        self.assertTrue(self.record_path(done).exists())
        self.assertEqual(self.document()["active_tasks"], {})
        self.assertEqual(self.document()["conversations"], {})
        archive = self.document("ARCHIVE.md")["tasks"][done["task_id"]]
        self.assertEqual(archive["outcome"], "completed")
        self.assertEqual(archive["close_reason"], "Accepted verification")
        self.assertEqual(archive["closed_at"], done["closed_at"])
        self.assertEqual(archive["completed_evidence"], ["saved artifact", "pass"])
        self.assertEqual(archive["record"], done["task_id"] + "/TASK.md")
        before = self.record_path(done).read_bytes()
        self.assertIsNone(self.store.read())
        self.assertIsNone(self.store.checkpoint_turn())
        self.assertEqual(self.record_path(done).read_bytes(), before)
        with self.assertRaises(checkpoint.StaleCheckpointError):
            late.write([item()], {"next_action": "late result"})

    def test_discard_requires_reason_and_cancels_remaining_not_passes(self):
        self.create([item(), item("b", "in_progress"), item("done", "completed")])
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([], {"status": "discarded"})
        closed = self.store.write([item("b", "in_progress")], {
            "status": "discarded", "close_reason": "User cancelled"})
        self.assertEqual(closed["items"], [])
        statuses = {i["id"]: i["status"] for i in closed["archived_items"]}
        self.assertEqual(statuses, {"a": "cancelled", "b": "cancelled", "done": "completed"})
        self.assertEqual(self.document("ARCHIVE.md")["tasks"][closed["task_id"]]["outcome"], "discarded")

    def test_partial_close_never_hydrates_and_write_repairs_idempotently(self):
        for failure in ("ARCHIVE.md", "TODO.md"):
            with self.subTest(failure=failure):
                root = self.base / ("partial-" + failure)
                store = CheckpointStore(root, "synthetic-conversation", "session-a")
                old = store.write([item()], {"accepted_goal": "Close safely"})
                late = CheckpointStore(root, "synthetic-conversation", "session-a")
                late.read()
                atomic = store._atomic
                def interrupt(directory, name, data):
                    if name == failure:
                        raise OSError("simulated interrupted close")
                    return atomic(directory, name, data)
                with patch.object(store, "_atomic", side_effect=interrupt):
                    with self.assertRaises(OSError):
                        store.write([item(status="completed")], {"status": "completed"})
                before = {p: p.read_bytes() for p in (root / "TODO.md", root / old["task_id"] / "TASK.md")}
                reader = CheckpointStore(root, "synthetic-conversation", "session-a")
                self.assertIsNone(reader.read())
                self.assertIsNone(reader.checkpoint_turn())
                self.assertIn("no continuation", reader.render())
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertEqual((root / "ARCHIVE.md").exists(), failure == "TODO.md")
                with self.assertRaises(checkpoint.StaleCheckpointError):
                    late.write([item()])
                with self.assertRaises(checkpoint.CheckpointError):
                    reader.write([item()], {"resume_task_id": old["task_id"]})
                with self.assertRaises(checkpoint.CheckpointError):
                    reader.write([item()])
                repaired = reader.write([], {"status": "completed"})
                self.assertEqual(repaired["task_id"], old["task_id"])
                self.assertEqual((root / old["task_id"] / "TASK.md").read_bytes(), before[root / old["task_id"] / "TASK.md"])
                archive = reader._decode((root / "ARCHIVE.md").read_bytes(), "Archived tasks")
                self.assertEqual(set(archive["tasks"]), {old["task_id"]})
                self.assertIsNone(reader.read())
                self.assertIsNone(reader.checkpoint_turn())

    def test_archived_resume_rejected_explicit_linked_reopening_uses_new_id(self):
        old = self.create()
        self.store.write([], {"status": "discarded", "close_reason": "Stop"})
        before = self.record_path(old).read_bytes()
        self.assertIsNone(self.store.read())
        with self.assertRaises(checkpoint.SessionMismatchError):
            self.store.write([item()], {"resume_task_id": old["task_id"]})
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write([item()], {"reopens_task_id": old["task_id"]})
        reopened = self.store.write([item("new")], {
            "accepted_goal": "Newly authorized follow-up", "reopens_task_id": old["task_id"]}, new_task=True)
        self.assertNotEqual(reopened["task_id"], old["task_id"])
        self.assertEqual(reopened["reopens_task_id"], old["task_id"])
        self.assertEqual(self.record_path(old).read_bytes(), before)
        self.assertIn(old["task_id"], self.document("ARCHIVE.md")["tasks"])
        self.assertNotIn(old["task_id"], self.document()["active_tasks"])

    def test_resume_another_active_job_and_preserve_other_conversations(self):
        old = self.create()
        newer = self.store.write([item("new")], {"accepted_goal": "Another job"}, new_task=True)
        resumed = self.store.write([item()], {"resume_task_id": old["task_id"]})
        self.assertEqual(resumed, old)
        self.assertEqual(self.selected_id(), old["task_id"])
        self.assertIn(newer["task_id"], self.document()["active_tasks"])
        other = CheckpointStore(self.root, "other-conversation", "session-b")
        other.read()
        unrelated = other.write([item("elsewhere")], {"accepted_goal": "Independent"})
        self.store.read()
        with self.assertRaises(checkpoint.SessionMismatchError):
            self.store.write([], {"resume_task_id": unrelated["task_id"]})
        self.store.write([], {"status": "discarded", "close_reason": "Stop selected job"})
        self.assertEqual(self.document()["conversations"][other.conversation_hash], unrelated["task_id"])
        self.assertIn(newer["task_id"], self.document()["active_tasks"])

    def test_many_archived_items_do_not_fill_active_capacity_and_overflow_rejects(self):
        history = [item("done-" + str(i), "completed") for i in range(300)]
        self.create(history)
        active = [item("pending-" + str(i)) for i in range(checkpoint.MAX_ITEMS)]
        record = self.store.write(active)
        self.assertEqual(record["items"], active)
        self.assertEqual(record["archived_items"], history)
        before = self.record_path(record).read_bytes()
        with self.assertRaises(checkpoint.CheckpointError):
            self.store.write(active + [item("overflow")])
        self.assertEqual(self.record_path(record).read_bytes(), before)
        with patch.object(checkpoint, "MAX_ARCHIVED_ITEMS", len(history)):
            with self.assertRaises(checkpoint.CheckpointError):
                self.store.write(active + [item("history-overflow", "completed")])
        self.assertEqual(self.record_path(record).read_bytes(), before)

    def test_paused_blocked_and_empty_active_items_are_not_job_completion(self):
        self.create()
        for status in ("in_progress", "blocked", "paused", "pending"):
            record = self.store.write([item()], {"status": status})
            self.assertEqual(self.store.checkpoint_turn(), record)
            self.assertEqual(self.store.read(), record)
            self.assertFalse((self.root / "ARCHIVE.md").exists())
        record = self.store.write([item(status="completed")])
        self.assertEqual(record["items"], [])
        self.assertEqual(record["status"], "pending")
        self.assertEqual(self.store.checkpoint_turn(), record)
        self.assertIn(record["task_id"], self.document()["active_tasks"])
        self.assertFalse((self.root / "ARCHIVE.md").exists())


if __name__ == "__main__":
    unittest.main()
