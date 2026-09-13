"""POSIX durable task checkpoints; no Hermes imports or implicit global paths.

Layout: root/<uuid4-hex>/TASK.md is authoritative fenced JSON;
root/TODO.md holds active references and conversation pointers together;
root/ARCHIVE.md indexes terminal tasks without moving their records.
Existing tasks require read()
before mutation. Conflicts require an explicit new read/reconciliation. Reads
return the actual persisted session_id; resumption is an explicit control flag.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import uuid

try:
    import fcntl
except ImportError:
    fcntl = None

MAX_RECORD_BYTES = 1_048_576
MAX_POINTER_BYTES = MAX_RECORD_BYTES
MAX_ITEMS = 256
MAX_ARCHIVED_ITEMS = 4096  # Separate history; overflow rejects, never truncates.
_STATUSES = {"pending", "in_progress", "completed", "cancelled"}
_TERMINAL = {"completed", "cancelled"}
_ACTIVE_JOBS = {"pending", "in_progress", "blocked", "paused"}
_CLOSED_JOBS = {"completed", "discarded"}
_LIST_FIELDS = {"exclusions", "completed_evidence", "open_ends", "running_handles"}
_TEXT_FIELDS = {"accepted_goal", "owner", "next_action", "permission", "status", "close_reason"}
_FIELDS = _LIST_FIELDS | _TEXT_FIELDS
_UNREAD = object()


class CheckpointError(ValueError):
    """Invalid checkpoint or unsafe storage; filesystem errors may also propagate."""


class StaleCheckpointError(CheckpointError):
    """The pointer or record changed since the last accepted read/write."""


class ReconcileRequiredError(CheckpointError):
    """Explicitly read, inspect, and reconcile before attempting another write."""


class SessionMismatchError(CheckpointError):
    """A different session owns the task; resumption must be explicit."""


def _json(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
        raise CheckpointError("Checkpoint must contain bounded JSON data") from exc


def _parse(raw):
    def pairs(entries):
        result = {}
        for key, value in entries:
            if key in result:
                raise CheckpointError("Duplicate JSON key")
            result[key] = value
        return result

    def constant(value):
        raise CheckpointError("Non-finite JSON value")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise CheckpointError("Invalid checkpoint JSON") from exc


def _task_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
        raise CheckpointError("task_id must be a lowercase UUID4 hex string")
    parsed = uuid.UUID(hex=value)
    if parsed.version != 4 or parsed.variant != uuid.RFC_4122:
        raise CheckpointError("task_id must be a UUID4 hex string")
    return value


def _items(items, limit=MAX_ITEMS + MAX_ARCHIVED_ITEMS):
    if not isinstance(items, list) or len(items) > limit:
        raise CheckpointError("items must be a bounded list")
    result, seen = [], set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"id", "content", "status"}:
            raise CheckpointError("Each item requires exactly id, content, status")
        if any(not isinstance(item[k], str) for k in item):
            raise CheckpointError("Item fields must be strings")
        if (not item["id"].strip() or item["id"] != item["id"].strip()
                or len(item["id"]) > 128 or item["id"] in seen):
            raise CheckpointError("Item IDs must be canonical (no outer whitespace), nonempty, unique, and <=128 characters")
        if not item["content"].strip() or len(item["content"]) > 4000:
            raise CheckpointError("Item content must be nonempty and <=4000 characters")
        if item["status"] not in _STATUSES:
            raise CheckpointError("Invalid item status")
        seen.add(item["id"])
        result.append(dict(item))
    if sum(i["status"] == "in_progress" for i in result) > 1:
        raise CheckpointError("Only one item may be in_progress")
    return result


def _fields(values):
    for key, value in values.items():
        if key in _TEXT_FIELDS and not isinstance(value, str):
            raise CheckpointError(f"{key} must be a string")
        if key in _LIST_FIELDS and not isinstance(value, list):
            raise CheckpointError(f"{key} must be a list of JSON values")
    if "accepted_goal" in values and not values["accepted_goal"].strip():
        raise CheckpointError("An explicit nonempty accepted_goal is required")
    if "status" in values and values["status"] not in _ACTIVE_JOBS | _CLOSED_JOBS:
        raise CheckpointError("Invalid job status")
    if len(_json(values)) > MAX_RECORD_BYTES:
        raise CheckpointError("Checkpoint is too large")


def _time(value):
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() != timedelta(0):
            raise ValueError("UTC required")
        return parsed
    except (ValueError, TypeError, AttributeError) as exc:
        raise CheckpointError("Checkpoint timestamps must be ISO UTC") from exc


class CheckpointStore:
    def __init__(self, root: Path, conversation_key: str, session_id: str):
        if fcntl is None or not hasattr(os, "O_NOFOLLOW"):
            raise CheckpointError("Task checkpoints require POSIX flock/O_NOFOLLOW")
        root = Path(root)
        if not root.is_absolute() or ".." in root.parts or root == Path(root.anchor):
            raise CheckpointError("root must be an explicit absolute non-root path without '..'")
        if not isinstance(conversation_key, str) or not conversation_key.strip():
            raise CheckpointError("conversation_key is required")
        if not isinstance(session_id, str) or not session_id.strip():
            raise CheckpointError("session_id is required")
        self.root, self.session_id = root, session_id
        self.conversation_hash = hashlib.sha256(conversation_key.encode("utf-8")).hexdigest()
        self._pointer = "TODO.md"
        self._expected, self._record = _UNREAD, None
        self._mutex = threading.RLock()

    @staticmethod
    def _private(fd, directory=False):
        info = os.fstat(fd)
        correct_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
        mode = 0o700 if directory else 0o600
        if (not correct_type or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != mode
                or (not directory and info.st_nlink != 1)):
            raise CheckpointError("Storage must be owned, private, and not hard-linked")
        return info

    def _root_fd(self, *, create=False):
        # Check ancestor metadata without opening each parent for data reading.
        # Opening /Users/<user> itself is neither needed nor allowed in the
        # test sandbox. The actual storage root remains O_NOFOLLOW-bound.
        cursor = Path(self.root.anchor)
        identities = []
        for part in self.root.parts[1:-1]:
            cursor = cursor / part
            info = cursor.lstat()
            if not stat.S_ISDIR(info.st_mode):
                raise CheckpointError("Storage ancestry contains a symlink/non-directory")
            identities.append((cursor, info.st_dev, info.st_ino))
        if create:
            try:
                self.root.mkdir(mode=0o700)
            except FileExistsError:
                pass
        info = self.root.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise CheckpointError("Storage root must not be a symlink")
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            opened = self._private(fd, directory=True)
            if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                raise CheckpointError("Storage root changed while opening")
            for path, dev, ino in identities:
                after = path.lstat()
                if not stat.S_ISDIR(after.st_mode) or (after.st_dev, after.st_ino) != (dev, ino):
                    raise CheckpointError("Storage ancestry changed while opening")
            return fd
        except BaseException:
            os.close(fd)
            raise

    @contextmanager
    def _locked(self, *, create=False):
        with self._mutex:
            try:
                root_fd = self._root_fd(create=create)
            except FileNotFoundError:
                if create:
                    raise
                yield None
                return
            lock_fd = None
            try:
                flags = os.O_RDWR | os.O_CREAT if create else os.O_RDONLY
                lock_fd = os.open(".checkpoint.lock", flags | os.O_NOFOLLOW | os.O_NONBLOCK,
                                  0o600, dir_fd=root_fd)
                self._private(lock_fd)
                fcntl.flock(lock_fd, fcntl.LOCK_EX)
                yield root_fd
            finally:
                if lock_fd is not None:
                    os.close(lock_fd)
                os.close(root_fd)

    @staticmethod
    def _read_file(directory, name, limit):
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return None, None
        with os.fdopen(fd, "rb") as stream:
            info = CheckpointStore._private(stream.fileno())
            if info.st_size > limit:
                raise CheckpointError("Checkpoint file exceeds read limit")
            raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise CheckpointError("Checkpoint file exceeds read limit")
        return raw, (info.st_dev, info.st_ino, hashlib.sha256(raw).hexdigest())

    @staticmethod
    def _task_fd(root_fd, task_id):
        fd = os.open(_task_id(task_id), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                     dir_fd=root_fd)
        try:
            CheckpointStore._private(fd, directory=True)
            return fd
        except BaseException:
            os.close(fd)
            raise

    @staticmethod
    def _document(title, value):
        data = (f"# {title}\n\nEvidence is not permission or proof of process liveness.\n\n```json\n".encode()
                + _json(value) + b"\n```\n")
        if len(data) > MAX_RECORD_BYTES:
            raise CheckpointError("Checkpoint exceeds storage limit; no data dropped")
        return data

    @staticmethod
    def _decode(raw, title):
        prefix = f"# {title}\n\nEvidence is not permission or proof of process liveness.\n\n```json\n".encode()
        if not raw.startswith(prefix) or not raw.endswith(b"\n```\n"):
            raise CheckpointError("Canonical heading and JSON fence required")
        return _parse(raw[len(prefix):-5])

    def _index(self, fd, archive=False):
        name, title = ("ARCHIVE.md", "Archived tasks") if archive else ("TODO.md", "Active tasks")
        empty = {"schema_version": 2, "tasks": {}} if archive else {
            "schema_version": 2, "active_tasks": {}, "conversations": {}}
        raw, identity = (None, None) if fd is None else self._read_file(fd, name, MAX_RECORD_BYTES)
        value = empty if raw is None else self._decode(raw, title)
        if (not isinstance(value, dict) or set(value) != set(empty)
                or type(value["schema_version"]) is not int or value["schema_version"] != 2):
            raise CheckpointError("Invalid schema-2 task index")
        entries = value["tasks" if archive else "active_tasks"]
        if not isinstance(entries, dict):
            raise CheckpointError("Invalid task references")
        for task_id, entry in entries.items():
            _task_id(task_id)
            keys = {"conversation_hash", "record"}
            if archive:
                keys |= {"task_id", "outcome", "closed_at", "close_reason", "completed_evidence"}
            if (not isinstance(entry, dict) or set(entry) != keys
                    or entry["record"] != task_id + "/TASK.md"
                    or not isinstance(entry["conversation_hash"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", entry["conversation_hash"])):
                raise CheckpointError("Invalid task reference")
            if archive:
                if (entry["task_id"] != task_id or entry["outcome"] not in _CLOSED_JOBS
                        or not isinstance(entry["close_reason"], str)
                        or not entry["close_reason"].strip()
                        or not isinstance(entry["completed_evidence"], list)):
                    raise CheckpointError("Invalid archive entry")
                _time(entry["closed_at"])
        if not archive:
            pointers = value["conversations"]
            if not isinstance(pointers, dict):
                raise CheckpointError("Invalid conversation pointers")
            for conversation, task_id in pointers.items():
                _task_id(task_id)
                if task_id not in entries or entries[task_id]["conversation_hash"] != conversation:
                    raise CheckpointError("Pointer must reference active membership")
        return value, identity

    def _load_task(self, root_fd, task_id):
        try:
            fd = self._task_fd(root_fd, task_id)
        except FileNotFoundError as exc:
            raise CheckpointError("Missing canonical task directory") from exc
        try:
            raw, record_identity = self._read_file(fd, "TASK.md", MAX_RECORD_BYTES)
        finally:
            os.close(fd)
        if raw is None:
            raise CheckpointError("Pointer refers to a missing TASK.md")
        record = self._decode(raw, "Task " + task_id)
        keys = _FIELDS | {"schema_version", "task_id", "conversation_hash", "session_id",
                          "revision", "created_at", "updated_at", "items", "archived_items",
                          "closed_at", "reopens_task_id"}
        if not isinstance(record, dict) or set(record) != keys:
            raise CheckpointError("Invalid task record fields")
        if (type(record["schema_version"]) is not int or record["schema_version"] != 2
                or record["task_id"] != task_id
                or record["conversation_hash"] != self.conversation_hash
                or type(record["revision"]) is not int or record["revision"] < 1
                or not isinstance(record["session_id"], str) or not record["session_id"].strip()):
            raise CheckpointError("Pointer/record identity or revision mismatch")
        _fields({k: record[k] for k in _FIELDS})
        active = _items(record["items"], MAX_ITEMS)
        archived = _items(record["archived_items"], MAX_ARCHIVED_ITEMS)
        if (any(i["status"] in _TERMINAL for i in active)
                or any(i["status"] not in _TERMINAL for i in archived)
                or {i["id"] for i in active} & {i["id"] for i in archived}):
            raise CheckpointError("Active and archived items must be separate")
        if record["reopens_task_id"]:
            _task_id(record["reopens_task_id"])
        elif record["reopens_task_id"] != "":
            raise CheckpointError("Invalid reopening link")
        if _time(record["updated_at"]) < _time(record["created_at"]):
            raise CheckpointError("updated_at predates created_at")
        if record["status"] in _CLOSED_JOBS:
            if (active or not record["close_reason"].strip()
                    or _time(record["closed_at"]) != _time(record["updated_at"])):
                raise CheckpointError("Invalid terminal task record")
        elif record["closed_at"] != "" or record["close_reason"]:
            raise CheckpointError("Active task cannot have closure metadata")
        return record, record_identity

    def _state(self, fd):
        todo, identity = self._index(fd)
        records, versions = {}, []
        for task_id, ref in sorted(todo["active_tasks"].items()):
            if ref["conversation_hash"] == self.conversation_hash:
                record, version = self._load_task(fd, task_id)
                records[task_id] = record
                versions.append((task_id, version, record["revision"]))
        return todo, records, None if identity is None else (identity, tuple(versions))

    def _load(self, fd):
        todo, records, identity = self._state(fd)
        return records.get(todo["conversations"].get(self.conversation_hash)), identity

    @staticmethod
    def _active(record):
        return record if record and record["status"] in _ACTIVE_JOBS else None

    def read(self) -> dict | None:
        """Load authoritative state and explicitly reset the CAS expectation.

        Persisted session_id may differ; caller must not silently hydrate it.
        A missing-record read also establishes an expectation against creation.
        """
        with self._locked() as fd:
            self._expected = _UNREAD
            record, identity = self._load(fd)
            self._record, self._expected = record, identity
            # Terminal canonical state wins over an interrupted TODO removal.
            return deepcopy(self._active(record))

    def _current(self, fd):
        current, identity = self._load(fd)
        if self._expected is _UNREAD:
            if current is not None or self._record is not None:
                raise ReconcileRequiredError("Explicit read/reconciliation required before write")
            self._expected = None  # Only a genuinely empty first write may skip read.
        if self._expected != identity:
            self._expected = _UNREAD
            if self._record is None:
                self._record = {}  # Poison even a previously absent pointer.
            raise StaleCheckpointError("Checkpoint changed; explicitly read and reconcile before retry")
        return current

    @staticmethod
    def _atomic(directory, name, data):
        CheckpointStore._read_file(directory, name, MAX_RECORD_BYTES)
        temp = "." + name + "." + uuid.uuid4().hex + ".tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            try:
                os.unlink(temp, dir_fd=directory)
            except FileNotFoundError:
                pass

    def write(self, items: list, checkpoint: dict | None = None,
              new_task: bool = False) -> dict:
        """Update active work; explicit completed/discarded status closes a job.

        Items are a full active snapshot plus terminal updates. Omitted active
        IDs reject, except discard cancels unresolved IDs with close_reason.
        resume_task_id selects only an ACTIVE job in this conversation.
        new_task preserves older work; optional reopens_task_id links a NEW ID
        to an archived record. No session/turn event closes a job.
        """
        incoming = _items(items)
        if sum(i["status"] not in _TERMINAL for i in incoming) > MAX_ITEMS:
            raise CheckpointError("Active items exceed limit; no data dropped")
        if checkpoint is None:
            checkpoint = {}
        if not isinstance(checkpoint, dict) or set(checkpoint) - (_FIELDS | {"resume_task_id", "reopens_task_id"}):
            raise CheckpointError("Unknown checkpoint field")
        if type(new_task) is not bool:
            raise CheckpointError("new_task must be boolean")
        checkpoint = deepcopy(checkpoint)
        resume = checkpoint.pop("resume_task_id", None)
        reopens = checkpoint.pop("reopens_task_id", None)
        if resume is not None:
            _task_id(resume)
        if reopens is not None:
            _task_id(reopens)
            if not new_task:
                raise CheckpointError("reopens_task_id requires explicit new_task")
        if resume is not None and new_task:
            raise SessionMismatchError("resume_task_id cannot create a new task")
        _fields(checkpoint)
        with self._locked(create=True) as fd:
            current = self._current(fd)
            todo, records, _ = self._state(fd)
            if resume is not None:
                current = records.get(resume)
                if self._active(current) is None:
                    raise SessionMismatchError("resume_task_id must select an ACTIVE task in this conversation")
            if reopens is not None:
                archived, _ = self._index(fd, archive=True)
                old, _ = self._load_task(fd, reopens)
                if reopens not in archived["tasks"] or old["status"] not in _CLOSED_JOBS:
                    raise CheckpointError("reopens_task_id must reference an archived task")
            if current and current["status"] in _CLOSED_JOBS and not new_task:
                # Exact close retries repair indexes, never terminal content.
                if current["session_id"] != self.session_id:
                    raise SessionMismatchError("Different session cannot retry a terminal write")
                if (incoming or checkpoint.get("status") != current["status"]
                        or any(current[k] != v for k, v in checkpoint.items())):
                    raise CheckpointError("Terminal task cannot resume; use explicit new_task")
                self._publish_indexes(fd, todo, records)
                self._record, self._expected = self._load(fd)
                return deepcopy(current)
            fresh = current is None or new_task
            if fresh:
                if not checkpoint.get("accepted_goal", "").strip():
                    raise CheckpointError("First/new task requires explicit nonempty accepted_goal")
                record = {key: [] for key in _LIST_FIELDS}
                record.update({key: "" for key in _TEXT_FIELDS})
                record.update(schema_version=2, task_id=uuid.uuid4().hex,
                              conversation_hash=self.conversation_hash, session_id=self.session_id,
                              owner=self.session_id, status="pending", permission="not granted by checkpoint",
                              revision=0, items=[], archived_items=[], closed_at="",
                              reopens_task_id=reopens or "")
            else:
                if current["session_id"] != self.session_id and resume != current["task_id"]:
                    raise SessionMismatchError("Different session: explicit resume_task_id or new_task required")
                if ("accepted_goal" in checkpoint
                        and checkpoint["accepted_goal"] != current["accepted_goal"]):
                    raise CheckpointError("accepted_goal is immutable; explicitly start a new task")
                record = deepcopy(current)
                by_id = {item["id"]: item for item in incoming}
                for old in current["archived_items"]:
                    replacement = by_id.get(old["id"])
                    if replacement is not None and replacement != old:
                        raise CheckpointError("Terminal items are immutable; use a new item ID")
                for old in current["items"]:
                    if old["id"] not in by_id and checkpoint.get("status") == "discarded":
                        incoming.append({**old, "status": "cancelled"})
                    elif old["id"] not in by_id:
                        raise CheckpointError(f"Unfinished item {old['id']!r} omitted; explicitly complete/cancel it")
            if "completed_evidence" in checkpoint and not fresh:
                evidence = deepcopy(record["completed_evidence"])
                for entry in checkpoint["completed_evidence"]:
                    if entry not in evidence:
                        evidence.append(entry)
                checkpoint["completed_evidence"] = evidence
            record.update(checkpoint)
            record["session_id"] = self.session_id
            if record["status"] == "discarded":
                if not record["close_reason"].strip():
                    raise CheckpointError("Discard requires close_reason")
                incoming = [{**i, "status": "cancelled"} if i["status"] not in _TERMINAL else i
                            for i in incoming]
            record["items"] = _items([i for i in incoming if i["status"] not in _TERMINAL], MAX_ITEMS)
            history = {i["id"]: i for i in record["archived_items"]}
            history.update({i["id"]: i for i in incoming if i["status"] in _TERMINAL})
            record["archived_items"] = _items(list(history.values()), MAX_ARCHIVED_ITEMS)
            closing = record["status"] in _CLOSED_JOBS
            if closing and record["items"]:
                raise CheckpointError("Completion requires no unresolved active items")
            if record["status"] == "completed" and (record["open_ends"] or record["running_handles"]):
                raise CheckpointError("Completion requires resolved open ends and cleared running handles")
            if not closing and record["close_reason"]:
                raise CheckpointError("close_reason requires a terminal job status")
            if closing and not record["close_reason"].strip():
                record["close_reason"] = "Completed"
            if record == current:
                todo["conversations"][self.conversation_hash] = record["task_id"]
                self._publish_indexes(fd, todo, records)
                self._record, self._expected = self._load(fd)
                return deepcopy(record)
            now = datetime.now(timezone.utc)
            if not fresh:
                now = max(now, _time(current["updated_at"]) + timedelta(microseconds=1))
            record["updated_at"] = now.isoformat()
            if fresh:
                record["created_at"] = record["updated_at"]
            record["revision"] += 1
            if closing:
                record["closed_at"] = record["updated_at"]
            data = self._document("Task " + record["task_id"], record)
            todo["active_tasks"][record["task_id"]] = {
                "conversation_hash": self.conversation_hash, "record": record["task_id"] + "/TASK.md"}
            todo["conversations"][self.conversation_hash] = record["task_id"]
            records[record["task_id"]] = record
            index_data = self._closing_documents(fd, todo, records)
            try:
                if fresh:
                    os.mkdir(record["task_id"], 0o700, dir_fd=fd)
                task_fd = self._task_fd(fd, record["task_id"])
                try:
                    self._atomic(task_fd, "TASK.md", data)
                finally:
                    os.close(task_fd)
                os.fsync(fd)
                # Terminal TASK first, idempotent ARCHIVE second, TODO last.
                self._publish_indexes(fd, todo, records, index_data)
                self._record, self._expected = self._load(fd)
            except BaseException:
                self._expected, self._record = _UNREAD, {}
                raise
            return deepcopy(record)

    def _closing_documents(self, fd, todo, records):
        todo = deepcopy(todo)
        closed = [r for r in records.values() if r["status"] in _CLOSED_JOBS]
        archive_data = None
        if closed:
            archive, _ = self._index(fd, archive=True)
            for record in closed:
                task_id = record["task_id"]
                entry = {k: deepcopy(record[k]) for k in (
                    "task_id", "conversation_hash", "closed_at", "close_reason", "completed_evidence")}
                entry.update(record=task_id + "/TASK.md", outcome=record["status"])
                previous = archive["tasks"].get(task_id)
                if previous is not None and previous != entry:
                    raise CheckpointError("Archive conflicts with canonical terminal record")
                archive["tasks"][task_id] = entry
                todo["active_tasks"].pop(task_id, None)
                todo["conversations"] = {k: v for k, v in todo["conversations"].items() if v != task_id}
            archive_data = self._document("Archived tasks", archive)
        return archive_data, self._document("Active tasks", todo)

    def _publish_indexes(self, fd, todo, records, data=None):
        archive_data, todo_data = data or self._closing_documents(fd, todo, records)
        try:
            for name, raw in (("ARCHIVE.md", archive_data), ("TODO.md", todo_data)):
                if raw is not None and self._read_file(fd, name, MAX_RECORD_BYTES)[0] != raw:
                    self._atomic(fd, name, raw)
        except BaseException:
            self._expected, self._record = _UNREAD, {}
            raise

    def checkpoint_turn(self) -> dict | None:
        """Verify binding/CAS; synchronous writes leave no dirty state to flush.

        Never changes revision, timestamp, or status merely for a turn/handle.
        Does not automatically reconcile a changed pointer.
        """
        with self._locked() as fd:
            record = self._current(fd)
            record = self._active(record)
            if record is not None and record["session_id"] != self.session_id:
                raise SessionMismatchError("Turn belongs to another session; explicit reconciliation required")
            return deepcopy(record)

    def render(self) -> str:
        """Render cached state, without silently refreshing the CAS expectation."""
        with self._mutex:
            record = deepcopy(self._record)
            needs_read = self._expected is _UNREAD
        if needs_read:
            return "Task checkpoint requires explicit read/reconciliation; no continuation authorized."
        if not record:
            return "No durable task checkpoint. An explicit accepted goal is required."
        if record["status"] in _CLOSED_JOBS:
            return "Terminal task; no continuation authorized. Explicit new_task is required."

        def short(value, limit=240):
            text = " ".join(str(value).split())
            return text if len(text) <= limit else text[:limit] + "…"

        lines = [f"Task {record['task_id']} | {short(record['status'], 60)} | revision {record['revision']}",
                 f"Session: {short(record['session_id'], 100)} | updated {record['updated_at']}"]
        if record["session_id"] != self.session_id:
            lines.append("SESSION MISMATCH: do not inherit; explicit resume or new task required.")
        lines.extend([f"Goal: {short(record['accepted_goal'], 400)}",
                      f"Next: {short(record['next_action']) or '(unspecified)'}"])
        for entry in record["open_ends"][:5]:
            lines.append("Open: " + short(entry))
        if len(record["open_ends"]) > 5:
            lines.append("Additional open ends remain in TASK.md.")
        lines.extend([f"Record: {self.root / record['task_id'] / 'TASK.md'}",
                      "Checkpoint evidence is not permission or proof that handles are still running."])
        return "\n".join(lines)
