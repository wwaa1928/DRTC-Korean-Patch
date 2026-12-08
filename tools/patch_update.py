"""Update a verified installation without uninstalling it first."""
from contextlib import contextmanager
import datetime
import errno
import os
import uuid
from pathlib import Path

from . import installer_common as common

JOURNAL = 'update_transaction.json'
UPDATE_LOCK_PREFIX = 'drtc-ko-update:'


def parent_dirs(paths):
    return {
        parent.as_posix()
        for rel in paths
        for parent in Path(rel).parents
        if parent != Path('.')
    }


@contextmanager
def hold_update_guard(root, *, create):
    # Opening the same file every time keeps the lock valid across retries.
    # The OS releases it even if the updater exits without running finally.
    path = common.target(root, common.UPDATE_GUARD_FILE)
    try:
        guard = path.open('a+b' if create else 'r+b')
    except FileNotFoundError:
        if create:
            raise
        yield False
        return
    with guard:
        try:
            if os.name == 'nt':
                import msvcrt
                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN):
                raise FileExistsError('An operation lock already exists.') from error
            raise
        yield True


def current_hash(path):
    if path.is_file():
        return common.file_sha(path)
    if path.exists():
        raise ValueError(f'Target is not a regular file: {path}')
    return None


def update_plan(root, payload_root, backup_root):
    state, previous, record = common.installation_record(root, {'installed'})
    payload, definition = common.payload_for_game(root, payload_root)

    snapshot, dirs = common.game_inventory(root)
    if common.read_json(common.target(root, common.STATE_FILE)) != state:
        raise ValueError('Installation state changed during update preflight; retry.')
    baseline = snapshot.copy()
    del baseline[common.STATE_FILE]
    old_paths = {}
    for change in record['changes']:
        rel = common.safe_relative(change['path'])
        if rel.casefold() in old_paths or rel.casefold() in {
            common.STATE_FILE, common.LOCK_FILE, common.UPDATE_FILE, common.UPDATE_GUARD_FILE,
        }:
            raise ValueError(f'Invalid installed target: {rel}')
        old_paths[rel.casefold()] = rel
        common.validate_hash(change['installed_sha256'])
        if snapshot.get(rel, {}).get('sha256') != change['installed_sha256']:
            raise ValueError(f'Installed file was modified or removed; update refused: {rel}')
        original = record['original_files'].get(rel)
        if (original or {}).get('sha256') != change['original_sha256']:
            raise ValueError(f'Restoration file hash mismatch: {rel}')
        if original is None:
            del baseline[rel]
        else:
            baseline[rel] = original

    exe = 'prog.exe' if (root/'prog.exe').is_file() else common.LINUX_EXE
    if exe == 'prog.exe' and (
        old_paths.get(exe) != exe or snapshot[exe]['sha256'] != common.PATCHED_EXE
    ):
        raise ValueError('Update requires the verified patched prog.exe from the existing installation.')
    if exe == common.LINUX_EXE and (
        exe in old_paths or snapshot.get(exe, {}).get('sha256') != common.LINUX_EXE_SHA256
    ):
        raise ValueError('Unsupported prog-linux SHA-256.')
    common.validate_sources(snapshot, definition, baseline[exe]['sha256'])
    if record['game_build'] != definition['game_build']:
        raise ValueError('Game build changed since installation; update refused.')
    common.validate_steam_build(root, definition['game_build'])

    # Reconstruct the new uninstall baseline from old originals and live,
    # untouched files. Keep any directories that now contain user files.
    kept_dirs = set(dirs) - set(record['created_directories'])
    original_dirs = kept_dirs | parent_dirs(kept_dirs | baseline.keys())
    existing = {rel.casefold(): rel for rel in snapshot.keys() | set(dirs)}
    changes = {}
    for entry in definition['files']:
        rel = common.safe_relative(entry['target'])
        if existing.get(rel.casefold(), rel) != rel:
            raise ValueError(f'Target casing differs from an existing file or directory: {rel}')
        current_hash(common.target(root, rel))
        original = baseline.get(rel, {}).get('sha256')
        if original != entry['sha256']:
            changes[rel] = {
                'path': rel, 'original_sha256': original,
                'installed_sha256': entry['sha256'], 'payload_source': entry['source'],
            }
    if exe == 'prog.exe':
        changes[exe] = next(change for change in record['changes'] if change['path'] == exe)

    actions = []
    for rel in sorted(set(old_paths.values()) | changes.keys()):
        before = snapshot.get(rel, {}).get('sha256')
        change = changes.get(rel)
        after = change['installed_sha256'] if change else baseline.get(rel, {}).get('sha256')
        if before != after:
            actions.append({'path': rel, 'before': before, 'after': after})
    new_dirs = parent_dirs(changes)
    if new_dirs & changes.keys():
        raise ValueError('Update payload contains conflicting file and directory targets.')
    if not actions:
        return previous, None, payload, snapshot, dirs, old_paths, record, changes, actions
    backup = common.backup_location(root, payload, backup_root, update=True)
    backup_history = [str(previous), *record.get('previous_backup_roots', [])]
    if any(common.paths_overlap(backup, Path(path).resolve()) for path in backup_history):
        raise ValueError('New and previous backup folders must not overlap.')
    manifest = {
        'schema': 1, 'status': 'installed', 'installation_id': uuid.uuid4().hex,
        'created_at': datetime.datetime.now().astimezone().isoformat(),
        'game_root': str(root), 'backup_root': str(backup), 'game_build': definition['game_build'],
        'previous_backup_roots': backup_history,
        'original_files': dict(sorted(baseline.items())), 'original_directories': sorted(original_dirs),
        'changes': list(changes.values()),
        'created_directories': sorted((set(dirs) | new_dirs) - original_dirs),
        'payload_manifest_sha256': common.file_sha(payload/'manifest.json'),
    }
    return previous, backup, payload, snapshot, dirs, old_paths, manifest, changes, actions


def replace_file(root, action, source, *, reverse=False):
    path = common.target(root, action['path'])
    before, after = action['before'], action['after']
    if reverse:
        before, after = after, before
    current = current_hash(path)
    if current == after and reverse:
        return
    if current != before:
        raise ValueError(f'Concurrent modification: {action["path"]}')
    if after is None:
        path.unlink()
    else:
        data = source.read_bytes()
        if common.sha(data) != after:
            raise ValueError(f'Replacement file SHA-256 mismatch: {action["path"]}')
        path.parent.mkdir(parents=True, exist_ok=True)
        common.atomic_write(path, data, metadata=source)
    if current_hash(path) != after:
        raise ValueError(f'File verification failed: {action["path"]}')


def rollback(root, backup, journal, apply=True):
    saved = common.target(backup, 'before_update')
    if not saved.is_dir() or common.tree(saved) != (journal['files'], journal['directories']):
        raise ValueError('Update rollback backup verification failed.')
    if not apply:
        return
    failures = []
    for action in reversed(journal['actions']):
        try:
            replace_file(root, action, common.target(saved, action['path']), reverse=True)
        except (Exception, KeyboardInterrupt) as error:
            failures.append(f'{action["path"]}: {error}')
    if failures:
        raise ValueError(' / '.join(failures))
    common.remove_empty_dirs(root, journal['new_directories'])
    common.target(root, common.UPDATE_FILE).unlink()


def recover(root, apply):
    marker = common.read_json(common.target(root, common.UPDATE_FILE))
    backup = Path(marker['backup_root']).resolve(strict=True)
    if common.paths_overlap(root, backup):
        raise ValueError('Unsafe update recovery backup root.')
    path = common.target(backup, JOURNAL)
    if common.file_sha(path) != marker['journal_sha256']:
        raise ValueError('Update recovery journal changed.')
    journal = common.read_json(path)
    if journal['game_root'] != str(root):
        raise ValueError('Update recovery journal belongs to another game folder.')
    common.assert_not_running(root)
    rollback(root, backup, journal, apply)
    return {'mode': 'update', 'apply': apply, 'backup_root': str(backup),
            'status': 'rolled-back' if apply else 'recovery-pending'}


def update(game, payload_root, backup_root=None, apply=False):
    root = common.game_root(game)
    common.assert_not_running(root)
    with hold_update_guard(root, create=apply) as held:
        lock = common.target(root, common.LOCK_FILE)
        try:
            existing = lock.read_bytes()
        except FileNotFoundError:
            existing = None
        if existing is not None:
            if not held or not existing.startswith(UPDATE_LOCK_PREFIX.encode('ascii')):
                raise FileExistsError('An operation lock already exists.')
            if apply:
                lock.unlink()
        if not apply:
            return run_update(root, payload_root, backup_root, apply)

        token = UPDATE_LOCK_PREFIX + uuid.uuid4().hex
        common.acquire_lock(root, token)
        try:
            return run_update(root, payload_root, backup_root, apply)
        finally:
            common.release_lock(root, token)


def run_update(root, payload_root, backup_root, apply):
    marker = common.target(root, common.UPDATE_FILE)
    if marker.exists():
        return recover(root, apply)
    if payload_root is None:
        raise ValueError('Update recovery already finished; rerun the update command.')

    previous, backup, payload, snapshot, dirs, old_paths, manifest, changes, actions = update_plan(
        root, payload_root, backup_root,
    )
    result = {
        'mode': 'update', 'apply': apply, 'game_root': str(root), 'game_build': manifest['game_build'],
        'previous_backup_root': str(previous), 'backup_root': str(backup) if backup is not None else None,
        'changed_files': sum(a['before'] is not None and a['after'] is not None for a in actions),
        'added_files': sum(a['before'] is None for a in actions),
        'removed_files': sum(a['after'] is None for a in actions),
    }
    if not actions:
        return {**result, 'status': 'already-up-to-date'}
    if not apply:
        return result

    backup.mkdir(parents=True, exist_ok=False)
    originals = backup/'original'
    old_originals = common.target(previous, 'original')
    common.copy_backup(
        originals, manifest['original_files'], manifest['original_directories'],
        lambda rel: common.target(old_originals if rel.casefold() in old_paths else root, rel),
    )
    record_path = backup/common.BACKUP_MANIFEST
    common.atomic_write(record_path, common.json_bytes(manifest))
    state_data = common.installation_state(root, record_path, manifest)
    state_action = {'path': common.STATE_FILE, 'before': snapshot[common.STATE_FILE]['sha256'],
                    'after': common.sha(state_data)}
    saved_files = {
        action['path']: snapshot[action['path']]
        for action in [state_action, *actions] if action['before'] is not None
    }
    saved_dirs = sorted(parent_dirs(saved_files))
    common.copy_backup(backup/'before_update', saved_files, saved_dirs, lambda rel: common.target(root, rel))
    journal = {'game_root': str(root), 'actions': [state_action, *actions],
               'files': saved_files, 'directories': saved_dirs,
               'new_directories': sorted(parent_dirs(changes) - set(dirs))}
    journal_path = backup/JOURNAL
    common.atomic_write(journal_path, common.json_bytes(journal))
    if common.game_inventory(root) != (snapshot, dirs):
        raise ValueError(f'Game changed while copying update backup. Backup: {backup}')
    common.validate_steam_build(root, manifest['game_build'])
    common.assert_not_running(root)

    try:
        common.atomic_write(marker, common.json_bytes({
            'backup_root': str(backup), 'journal_sha256': common.file_sha(journal_path),
        }))
        for action in actions:
            rel = action['path']
            source = common.target(payload, changes[rel]['payload_source']) if rel in changes else common.target(originals, rel)
            replace_file(root, action, source)
        if current_hash(common.target(root, common.STATE_FILE)) != state_action['before']:
            raise ValueError('Installation state changed during update.')
        common.atomic_write(common.target(root, common.STATE_FILE), state_data)
        marker.unlink()
    except (Exception, KeyboardInterrupt) as error:
        if marker.exists():
            try:
                rollback(root, backup, journal)
            except (Exception, KeyboardInterrupt) as recovery_error:
                raise ValueError(
                    f'Update failed: {error}. Rollback incomplete: {recovery_error}. '
                    f'Backup: {backup}. Rerun the update command after resolving the error.'
                ) from error
            raise ValueError(f'Update failed: {error}. Rolled back. Backup: {backup}') from error
        # An interrupt can arrive just after unlinking the committed marker.
        if common.file_sha(common.target(root, common.STATE_FILE)) != state_action['after']:
            raise

    result.update(status='updated', backup_verified=True, manifest=str(record_path))
    return result
