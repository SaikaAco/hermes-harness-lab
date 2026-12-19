#!/usr/bin/env python3
"""Read-only package validation. Does not import Hermes or execute its source."""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {
    '.gitignore', 'README.md', 'LICENSE', 'NOTICE.md', 'CHANGELOG.md',
    'scripts/validate_repository.py',
    'projects/starter/export.py',
    'projects/starter/principles.md',
    'projects/starter/permissions.md',
    'projects/starter/roles.md',
    'projects/starter/research.md',
    'projects/starter/wiki.md',
    'projects/starter/delegation.md',
    'projects/starter/testing.md',
    'projects/starter/workspace.md',
    'projects/task-continuity/README.md',
    'projects/task-continuity/manifest.json',
    'projects/task-continuity/patches/continuity-v0.1.0.patch',
    'projects/task-continuity/tools/task_checkpoint.py',
    'projects/task-continuity/tests/tools/test_task_checkpoint.py',
}


def main():
    files = set()
    for path in ROOT.rglob('*'):
        relative = path.relative_to(ROOT)
        if '.git' in relative.parts or '__pycache__' in relative.parts or path.suffix == '.pyc':
            continue
        if path.is_symlink():
            raise ValueError('symlink in package: ' + str(relative))
        if path.is_file():
            files.add(relative.as_posix())
    if files != ALLOWED:
        raise ValueError('package inventory mismatch: ' + repr(files ^ ALLOWED))
    project = ROOT / 'projects' / 'task-continuity'
    manifest = json.loads((project / 'manifest.json').read_text())
    patch = (project / 'patches' / 'continuity-v0.1.0.patch').read_bytes()
    if hashlib.sha256(patch).hexdigest() != manifest['patch_sha256']:
        raise ValueError('patch identity mismatch')
    entries = {entry['path']: entry for entry in manifest['files']}
    patch_paths = re.findall(r'^\+\+\+ b/(.+)$', patch.decode(), re.MULTILINE)
    if len(patch_paths) != len(entries) or set(patch_paths) != set(entries):
        raise ValueError('patch/manifest target mismatch')
    for relative, entry in entries.items():
        p = Path(relative)
        if p.is_absolute() or '..' in p.parts:
            raise ValueError('unsafe patch target')
        for key in ('before_sha256', 'after_sha256'):
            value = entry[key]
            if value is not None and not re.fullmatch(r'[0-9a-f]{64}', value):
                raise ValueError('invalid identity')
    for name in manifest['standalone_core_files']:
        data = (project / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != entries[name]['after_sha256']:
            raise ValueError('core/test does not match preserved installation: ' + name)
    patterns = [
        r'/Users/[A-Za-z0-9_.-]+/', r'/home/(?!user(?:/|\b)|example(?:/|\b))[A-Za-z0-9_.-]+/',
        r'(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{25,}',
        r'(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{25,}',
        r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',
        r'(?<!\d)\d{8,12}:AA[A-Za-z0-9_-]{25,}',
    ]
    for name in sorted(files):
        # Validator's pattern definitions are not payload examples.
        if name == 'scripts/validate_repository.py':
            continue
        text = (ROOT / name).read_text(encoding='utf-8')
        if any(re.search(pattern, text) for pattern in patterns):
            raise ValueError('private path or credential-shaped data: ' + name)
    print(json.dumps({'status': 'PASS', 'files': len(files), 'patch_targets': len(entries),
        'version': manifest['version'], 'core_bytes_match_reference': True,
        'note': 'Static inventory/hash/pattern checks, not universal integration or exhaustive secret proof.'}, sort_keys=True))


if __name__ == '__main__':
    main()
