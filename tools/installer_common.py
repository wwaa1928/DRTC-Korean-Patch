"""Verified DRTC Korean loader installer; standard library + vendored pefile."""
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
import ctypes, datetime, errno, hashlib, json, os, re, shutil, stat, struct, sys, tempfile, uuid

sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'vendor'))
import pefile

ORIGINAL_EXE = 'aba4ff1b8ea669b8831d4085c8703c46bdb98e80ddaf35f02bad111637cea105'
PATCHED_EXE = '454833646ec28a7fffb46cb5bf8dcf16faf7a967915dc3404860141d11035f36'
LINUX_EXE = 'prog-linux'
LINUX_EXE_SHA256 = '4f0c2beee9ea9b617522642f79b814095a75a4e562279353b8760b3b0a93016f'
STATE_FILE = '.drtc_ko_install.json'
LOCK_FILE = '.drtc_ko_install.lock'
UPDATE_FILE = '.drtc_ko_update.json'
UPDATE_GUARD_FILE = '.drtc_ko_update.lock'
TRANSACTION_FILE = '.drtc_ko_transaction.json'
BACKUP_MANIFEST = 'installation_manifest.json'
BACKUP_READY = 'backup_ready.json'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_relative(value):
    p = PurePosixPath(value.replace('\\', '/'))
    if p.is_absolute() or not p.parts or '..' in p.parts:
        raise ValueError(f'Unsafe relative path: {value!r}')
    for part in p.parts:
        if re.search(r'[<>:"|?*\x00-\x1f]', part) or part.endswith((' ', '.')):
            raise ValueError(f'Unsafe Windows path: {value!r}')
        if part.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *('COM'+str(i) for i in range(1,10)), *('LPT'+str(i) for i in range(1,10))}:
            raise ValueError(f'Reserved Windows name: {value!r}')
    return p.as_posix()


def is_link(path):
    st = path.lstat()
    return path.is_symlink() or bool(getattr(st, 'st_file_attributes', 0) & 0x400)


def target(root, relative):
    """Resolve before every operation; refuse links/junctions and escaping paths."""
    relative = safe_relative(relative)
    raw = root / relative
    current = raw
    while current != root:
        if (current.exists() or current.is_symlink()) and is_link(current):
            raise ValueError(f'Reparse point/symlink is not supported: {current}')
        current = current.parent
    resolved = raw.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError(f'Target escapes its declared root: {raw}')
    return resolved


def game_root(path):
    root = Path(path).expanduser().resolve(strict=True)
    if root == Path(root.anchor) or not root.is_dir() or not any((root/name).is_file() for name in ('prog.exe', LINUX_EXE)):
        raise ValueError('Game root must be the folder containing prog.exe or prog-linux.')
    if is_link(root):
        raise ValueError('Game root must not be a reparse point/symlink.')
    return root


def tree(root, *, skip_root_files=()):
    """Full regular-file and directory inventory; never follows a junction."""
    files, directories = {}, []
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in dirnames:
            p = base/name
            if is_link(p):
                raise ValueError(f'Reparse point/symlink in tree: {p}')
            directories.append(p.relative_to(root).as_posix())
        for name in filenames:
            p = base/name
            if base == root and name in skip_root_files:
                continue
            if is_link(p) or not p.is_file():
                raise ValueError(f'Non-regular file in tree: {p}')
            relative = safe_relative(p.relative_to(root).as_posix())
            files[relative] = {'sha256': file_sha(p), 'size': p.stat().st_size}
    return dict(sorted(files.items())), sorted(directories)


def game_inventory(root):
    return tree(root, skip_root_files=(LOCK_FILE, UPDATE_GUARD_FILE))


def allowed_hashes(value):
    """Return the accepted SHA-256 values of a pinned entry (one hash or a list)."""
    return (value,) if isinstance(value, str) else tuple(value)


def validate_hash(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('Malformed SHA-256 in manifest.')


def assert_not_running(root):
    """Read running processes, without UI control or launching the game."""
    if os.name == 'nt':
        return _assert_not_running_windows(root)
    if sys.platform.startswith('linux'):
        return _assert_not_running_linux(root, Path('/proc'))
    raise ValueError('This installer requires Windows or Linux (Steam Deck + Proton).')


def _wine_argument_path(argument):
    """Map a Proton/Wine command-line path to a host path when it is unambiguous."""
    if argument.startswith('/'):
        return Path(argument)
    if re.match(r'[Zz]:[\\/]', argument):
        return Path('/'+argument[3:].replace('\\', '/'))
    return None


def _assert_not_running_linux(root, proc):
    """Find native prog-linux by the /proc/PID/exe file and Proton's prog.exe in /proc command lines."""
    expected, native = target(root, 'prog.exe'), target(root, LINUX_EXE)
    try:
        native = native.stat()
    except FileNotFoundError:
        native = None  # Proton folder: no prog-linux
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            # Compare files, not paths: Flatpak Steam shows its sandbox path in the exe link.
            running = native is not None and os.path.samestat(os.stat(entry/'exe'), native)
        except OSError:
            running = False  # kernel thread, or another user's process
        if running:
            raise ValueError(f'The target game is running (PID {entry.name}); close it first.')
        try:
            arguments = (entry/'cmdline').read_bytes().split(b'\0')
        except OSError:
            continue  # exited while scanning, or not ours to read
        for raw in arguments:
            argument = raw.decode('utf-8', 'surrogateescape')
            if re.split(r'[\\/]', argument)[-1].lower() != 'prog.exe':
                continue
            host = _wine_argument_path(argument)
            if host is None:
                raise ValueError(f'A prog.exe is running (PID {entry.name}) and its folder cannot be verified; close it first.')
            try:
                folder = host.parent.resolve()
            except OSError:
                continue
            if folder == expected.parent:  # Wine file names are case-insensitive
                raise ValueError(f'The target game is running (PID {entry.name}); close it first.')


def _assert_not_running_windows(root):
    from ctypes import wintypes as w
    class ProcessEntry(ctypes.Structure):
        _fields_ = [('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),
                    ('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',w.DWORD),
                    ('cntThreads',w.DWORD),('th32ParentProcessID',w.DWORD),
                    ('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),('szExeFile',w.WCHAR*260)]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];kernel.CreateToolhelp32Snapshot.restype=w.HANDLE
    kernel.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(ProcessEntry)];kernel.Process32FirstW.restype=w.BOOL
    kernel.Process32NextW.argtypes=[w.HANDLE,ctypes.POINTER(ProcessEntry)];kernel.Process32NextW.restype=w.BOOL
    kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];kernel.OpenProcess.restype=w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)];kernel.QueryFullProcessImageNameW.restype=w.BOOL
    kernel.CloseHandle.argtypes=[w.HANDLE];kernel.CloseHandle.restype=w.BOOL
    snapshot=kernel.CreateToolhelp32Snapshot(2,0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), 'Cannot enumerate running processes.')
    try:
        entry=ProcessEntry();entry.dwSize=ctypes.sizeof(entry)
        more=kernel.Process32FirstW(snapshot,ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == 'prog.exe':
                process=kernel.OpenProcess(0x1000,False,entry.th32ProcessID)
                if not process:
                    raise ValueError('Cannot inspect a running prog.exe; close it before installing/removing.')
                try:
                    size=w.DWORD(32768);buffer=ctypes.create_unicode_buffer(size.value)
                    if not kernel.QueryFullProcessImageNameW(process,0,buffer,ctypes.byref(size)):
                        raise ValueError('Cannot inspect a running prog.exe; close it first.')
                    if Path(buffer.value).resolve() == target(root,'prog.exe'):
                        raise ValueError(f'The target game is running (PID {entry.th32ProcessID}); close it first.')
                finally:
                    kernel.CloseHandle(process)
            more=kernel.Process32NextW(snapshot,ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)


def patch_bytes(before):
    """Identical PE transformation to the inspected and tested loader_patch.py."""
    if sha(before) != ORIGINAL_EXE:
        raise ValueError('Unsupported prog.exe SHA-256; no patch is applied.')
    pe=pefile.PE(data=before)
    if pe.FILE_HEADER.Machine != 0x14c or pe.OPTIONAL_HEADER.DllCharacteristics & 0x40:
        raise ValueError('Requires the verified non-ASLR x86 executable.')
    align=lambda n,a:(n+a-1)//a*a
    base=pe.OPTIONAL_HEADER.ImageBase
    iat={entry.name:entry.address for imp in pe.DIRECTORY_ENTRY_IMPORT for entry in imp.imports}
    old_entry=pe.OPTIONAL_HEADER.AddressOfEntryPoint
    rva=align(pe.OPTIONAL_HEADER.SizeOfImage,pe.OPTIONAL_HEADER.SectionAlignment)
    va=base+rva
    stub=(b'\x9c\x60\x68'+struct.pack('<I',va+31)+b'\xff\x15'+struct.pack('<I',iat[b'LoadLibraryA'])
          +b'\x68'+struct.pack('<I',350)+b'\xff\x15'+struct.pack('<I',iat[b'Sleep'])
          +b'\x61\x9d\xe9'+struct.pack('<i',base+old_entry-(va+31)))
    if len(stub)!=31:raise ValueError('Unexpected startup stub size.')
    payload=stub+b'dr2c-gadget.dll\0'
    raw_start=align(len(before),pe.OPTIONAL_HEADER.FileAlignment)
    raw_size=align(len(payload),pe.OPTIONAL_HEADER.FileAlignment)
    header=pe.sections[-1].get_file_offset()+40
    if header+40>pe.OPTIONAL_HEADER.SizeOfHeaders or any(before[header:header+40]):
        raise ValueError('No unused PE section header.')
    after=bytearray(before)
    after[header:header+40]=struct.pack('<8sIIIIIIHHI',b'.dr2c\0\0\0',len(payload),rva,raw_size,raw_start,0,0,0,0,0x60000020)
    struct.pack_into('<H',after,pe.FILE_HEADER.get_field_absolute_offset('NumberOfSections'),pe.FILE_HEADER.NumberOfSections+1)
    for key,value in [('AddressOfEntryPoint',rva),('SizeOfImage',align(rva+len(payload),pe.OPTIONAL_HEADER.SectionAlignment)),('SizeOfCode',pe.OPTIONAL_HEADER.SizeOfCode+raw_size)]:
        struct.pack_into('<I',after,pe.OPTIONAL_HEADER.get_field_absolute_offset(key),value)
    after.extend(b'\0'*(raw_start-len(after)));after.extend(payload+b'\0'*(raw_size-len(payload)))
    struct.pack_into('<I',after,pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),pefile.PE(data=bytes(after)).generate_checksum())
    if sha(after)!=PATCHED_EXE:
        raise ValueError('Generated executable differs from the tested patch; no write is allowed.')
    return bytes(after)


def executable(root):
    """Return the verified game executable and its patched bytes, or None for prog-linux, which needs no patch."""
    if not (root/'prog.exe').exists():
        data = target(root, LINUX_EXE).read_bytes()
        if sha(data) != LINUX_EXE_SHA256:
            raise ValueError('Unsupported prog-linux SHA-256.')
        return data, None
    data = target(root, 'prog.exe').read_bytes()
    return data, patch_bytes(data)


def read_json(path):
    return json.loads(path.read_text('utf-8'))


def json_bytes(value):
    return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def write_installation_record(root,record_path,record):
    """Keep a discoverable installation record, including incomplete rollbacks."""
    atomic_write(record_path,json_bytes(record))
    atomic_write(target(root,STATE_FILE),installation_state(root,record_path,record))


def installation_state(root,record_path,record,*,manifest_sha256=None):
    return json_bytes({'schema':1,'installation_id':record['installation_id'],
                       'game_root':str(root),'backup_root':str(record_path.parent),
                       'manifest_sha256':manifest_sha256 or file_sha(record_path)})


def atomic_write(path,data,*,metadata=None):
    temp=path.parent/('.drtc-ko-'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('xb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        if metadata is not None:
            os.chmod(temp, stat.S_IMODE(metadata.stat().st_mode))
        os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()


def make_parents(root,path,created):
    missing=[];current=path.parent
    while current!=root and not current.exists():
        missing.append(current);current=current.parent
    for directory in reversed(missing):
        target(root,directory.relative_to(root).as_posix()).mkdir()
        created.add(directory.relative_to(root).as_posix())


def remove_empty_dirs(root,directories):
    for rel in sorted(set(directories),key=lambda x:len(PurePosixPath(x).parts),reverse=True):
        p=target(root,rel)
        if p.exists():
            try:p.rmdir()
            except OSError:
                if any(p.iterdir()):continue
                raise


def acquire_lock(root,token):
    path=target(root,LOCK_FILE)
    with path.open('xb') as f:f.write(token.encode('ascii'))


def release_lock(root,token):
    path=target(root,LOCK_FILE)
    if path.exists() and path.read_text('ascii')==token:path.unlink()


@contextmanager
def hold_operation_guard(root, *, create):
    # Opening the same file every time keeps the lock valid across retries.
    # The OS releases it even if the installer exits without running finally.
    path = target(root, UPDATE_GUARD_FILE)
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


@contextmanager
def operation_lock(root, apply):
    with hold_operation_guard(root, create=apply) as held:
        lock = target(root, LOCK_FILE)
        try:
            existing = lock.read_bytes()
        except FileNotFoundError:
            existing = None
        if existing is not None:
            if not held or not existing.startswith((b'drtc-ko-operation:', b'drtc-ko-update:')):
                raise FileExistsError('An operation lock already exists.')
            if apply:
                lock.unlink()
        if not apply:
            yield
            return

        token = 'drtc-ko-operation:' + uuid.uuid4().hex
        acquire_lock(root, token)
        try:
            yield
        finally:
            if not any((root/name).exists() for name in (UPDATE_FILE, TRANSACTION_FILE)):
                release_lock(root, token)


def source_builds(summary=None):
    if summary is None:
        summary = Path(__file__).resolve().parent.parent/'data/expected_source.json'
    shipped = read_json(summary)
    baseline = shipped['source_sha256']
    builds = {shipped.get('game_build'): baseline}
    for build, overrides in shipped.get('build_overrides', {}).items():
        if build in builds or overrides.keys() - baseline.keys():
            raise ValueError('Invalid supported-build source overrides.')
        builds[build] = baseline | overrides
    return builds


def load_payload(payload_root):
    root=Path(payload_root).resolve(strict=True)
    manifest=read_json(root/'manifest.json')
    builds = source_builds()
    game_build = manifest.get('game_build')
    if (
        manifest.get('schema') != 1
        or game_build not in builds
        or manifest.get('original_exe_sha256') not in (ORIGINAL_EXE, LINUX_EXE_SHA256)
    ):
        raise ValueError('Unsupported/malformed payload manifest.')
    expected=manifest.get('source_sha256',{})
    if expected!=builds[game_build]:
        raise ValueError('Payload source hashes differ from the shipped supported-build inventory.')
    for rel,value in expected.items():
        if not safe_relative(rel).startswith('deathforth/') or not rel.endswith('.df'):
            raise ValueError('Unexpected source-script path.')
        for h in allowed_hashes(value):validate_hash(h)
    native=manifest['original_exe_sha256']==LINUX_EXE_SHA256
    name_paths = {'data/fnames.txt', 'data/mnames.txt'}
    name_sources = manifest.get('random_name_source_sha256', {})
    if not isinstance(name_sources, dict) or name_sources.keys() - name_paths:
        raise ValueError('Unexpected random-name source inventory.')
    for digest in name_sources.values():
        validate_hash(digest)
    entries=manifest.get('files',[]);names=set()
    for entry in entries:
        rel=safe_relative(entry['target']);src=safe_relative(entry['source'])
        if rel.casefold() in names:raise ValueError('Duplicate payload target.')
        names.add(rel.casefold());validate_hash(entry['sha256'])
        if rel.casefold() in {'prog.exe',LINUX_EXE,STATE_FILE,LOCK_FILE,UPDATE_FILE,UPDATE_GUARD_FILE,
                              TRANSACTION_FILE,'steam_appid.txt'} or rel.casefold().startswith('deathforth/'):
            raise ValueError(f'Forbidden payload target: {rel}')
        if not (src.startswith('loader/') or src.startswith('DRTC_KO/')):
            raise ValueError('Payload source must be loader/ or DRTC_KO/.')
        if src.startswith('loader/') and rel!=src[len('loader/'):]:
            raise ValueError('Loader file layout must preserve its relative paths.')
        overlay=native and src.startswith('DRTC_KO/assets/') and rel=='mods/dr2c-mod-loader/'+src[len('DRTC_KO/'):]
        if src.startswith('DRTC_KO/') and rel!='mods/'+src and not overlay:
            raise ValueError('Korean resources must install only into mods/DRTC_KO/, or the loader assets on native Linux.')
        p=target(root,src)
        if not p.is_file() or file_sha(p)!=entry['sha256']:
            raise ValueError(f'Payload file SHA-256 mismatch: {src}')
    packaged_names = {rel for rel in name_paths if 'mods/drtc_ko/assets/dr2c/'+rel in names}
    if packaged_names != name_sources.keys():
        raise ValueError('Random-name overlays differ from the verified source inventory.')
    if not {'dr2c-gadget.so' if native else 'dr2c-gadget.dll','dr2c-gadget.config','mods/dr2c-mod-loader/index.js','mods/drtc_ko/package.json'}<=names:
        raise ValueError('Required loader/Korean mod payload files are missing.')
    return root,manifest


def preflight(game,payload_root,backup_root=None,*,backup_parent=None):
    root=game_root(game);assert_not_running(root)
    if any(target(root,name).exists() for name in (STATE_FILE,UPDATE_FILE,TRANSACTION_FILE)):
        raise ValueError('An installation or recovery record already exists.')
    payload,definition=payload_for_game(root,payload_root)
    original,patched=executable(root)
    snapshot,dirs=game_inventory(root)
    validate_sources(snapshot,definition,sha(original))
    validate_steam_build(root,definition['game_build'])
    backup=backup_location(root,payload,backup_root,backup_parent=backup_parent,inventories={'original': (snapshot, dirs)})
    changes=[]
    for entry in definition['files']:
        rel=entry['target'];path=target(root,rel)
        if path.exists() and not path.is_file():raise ValueError(f'Target is not a regular file: {rel}')
        old=snapshot.get(rel,{}).get('sha256')
        if old!=entry['sha256']:
            changes.append({'path':rel,'original_sha256':old,'installed_sha256':entry['sha256'],'payload_source':entry['source']})
    if patched:changes.append({'path':'prog.exe','original_sha256':ORIGINAL_EXE,'installed_sha256':PATCHED_EXE,'payload_source':None})
    return root,payload,backup,definition,snapshot,dirs,changes,patched


def payload_for_game(root,payload_root):
    payload,definition=load_payload(payload_root)
    if paths_overlap(payload,root):
        raise ValueError('Payload and game folders must not overlap.')
    return payload,definition


def paths_overlap(first,second):
    return first.is_relative_to(second) or second.is_relative_to(first)


def validate_sources(snapshot,definition,original_hash):
    if original_hash!=definition['original_exe_sha256']:
        raise ValueError('Payload was prepared for another game executable.')
    for rel,expected in definition['source_sha256'].items():
        if snapshot.get(rel,{}).get('sha256') not in allowed_hashes(expected):
            raise ValueError(f'Unsupported/modified English script: {rel}')
    for rel, expected in definition.get('random_name_source_sha256', {}).items():
        if snapshot.get(rel, {}).get('sha256') != expected:
            raise ValueError(f'Random-name table changed during preparation: {rel}')


def validate_steam_build(root, expected):
    # A standalone copy can still be checked by its file hashes alone.
    path = root.parent.parent / 'appmanifest_252610.acf'
    try:
        contents = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return
    match = re.search(r'^\s*"buildid"\s+"([0-9]+)"', contents, re.MULTILINE)
    if match and match[1] != expected:
        raise ValueError(f'Steam build mismatch: installed {match[1]}, patch expects {expected}.')


def backup_location(root,payload,backup_root,update=False,*,backup_parent=None,inventories):
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f' if update else '%Y%m%d_%H%M%S')
    label='_KO_update_backup_' if update else '_KO_backup_'
    mode = 'update' if update else 'install'
    if backup_root is None:
        parent = Path(backup_parent).resolve(strict=True) if backup_parent is not None else root.parent
        if not parent.is_dir():
            raise ValueError('Backup parent must be an existing directory.')
        if parent.is_relative_to(root) or parent.is_relative_to(payload):
            raise ValueError('Backup parent must be outside the game and payload folders.')
        prefix = root.name + label
        for candidate in sorted(parent.iterdir(), reverse=True):
            if not candidate.name.startswith(prefix) or paths_overlap(candidate, payload):
                continue
            try:
                if is_prepared_backup(root, candidate, mode) and backup_matches(candidate, inventories):
                    return candidate
            except (OSError, ValueError):
                continue  # An unused backup with changed or unreadable files stays intact.
        backup = parent/(prefix+stamp)
        if backup.exists() or backup.is_symlink():
            backup = backup.with_name(f'{backup.name}_{uuid.uuid4().hex[:8]}')
    else:
        backup = Path(backup_root).resolve()
    if paths_overlap(backup,root):
        raise ValueError('Backup and game roots must not overlap.')
    if paths_overlap(backup,payload):
        raise ValueError('Backup and payload roots must not overlap.')
    if backup.exists():
        if not is_prepared_backup(root, backup, mode):
            raise ValueError('Backup root must be a new, nonexistent folder or a verified unused backup.')
        if not backup_matches(backup, inventories):
            raise ValueError('Prepared backup differs from the current game or recovery files; choose another --backup-root.')
    return backup


def backup_ready_data(root, backup, mode):
    return json_bytes({'game_root': os.path.normcase(root), 'backup_root': os.path.normcase(backup), 'mode': mode})


def is_prepared_backup(root, backup, mode):
    if not backup.is_dir() or is_link(backup):
        return False
    ready = backup/BACKUP_READY
    return ready.is_file() and not is_link(ready) and ready.read_bytes() == backup_ready_data(root, backup, mode)


def backup_matches(backup, inventories):
    for name, expected in inventories.items():
        folder = target(backup, name)
        if not folder.is_dir() or tree(folder) != expected:
            return False
    return True


def backup_workspace(root, backup):
    destination = os.path.normcase(backup)
    key = sha(os.fsencode(destination))[:24]
    workspace = backup.parent / f'.drtc-ko-backup-{key}'
    owner = json_bytes({'game_root': os.path.normcase(root), 'backup_root': destination})
    return workspace, owner


def abandoned_backup_workspaces(root, backup, *, automatic):
    expected_workspace, _ = backup_workspace(root, backup)
    candidates = backup.parent.glob('.drtc-ko-backup-*') if automatic else (expected_workspace,)
    for workspace in candidates:
        if not workspace.is_dir() or is_link(workspace):
            continue
        owner_path = workspace / 'owner.json'
        if not owner_path.is_file() or is_link(owner_path):
            continue
        try:
            owner_bytes = owner_path.read_bytes()
            owner = json.loads(owner_bytes)
        except (ValueError, OSError):
            continue
        if not isinstance(owner, dict) or not isinstance(owner.get('backup_root'), str):
            continue
        recorded_backup = Path(owner['backup_root'])
        if not recorded_backup.is_absolute() or recorded_backup.parent != backup.parent:
            continue
        if not automatic and recorded_backup != backup:
            continue
        recorded_workspace, expected_owner = backup_workspace(root, recorded_backup)
        if recorded_workspace == workspace and expected_owner == owner_bytes:
            yield workspace


def backup_space(root, backup, required, apply, *, automatic=False):
    abandoned = list(abandoned_backup_workspaces(root, backup, automatic=automatic))
    if apply:
        # The caller holds the game operation lock, so this copy has no owner process.
        for workspace in abandoned:
            shutil.rmtree(workspace)

    destination = next(parent for parent in backup.parents if parent.exists())
    if not destination.is_dir():
        raise ValueError(f'Backup parent is not a directory: {destination}')
    free = shutil.disk_usage(destination).free
    if apply and free < required:
        raise ValueError(f'Insufficient backup space: {required} bytes needed, {free} bytes free at {destination}.')
    result = {'backup_required_bytes': required, 'backup_free_bytes': free, 'backup_space_sufficient': free >= required}
    if abandoned and not apply:
        result['backup_cleanup_pending'] = True
    return result


@contextmanager
def stage_backup(root, backup, mode, reuse):
    if reuse:
        if not is_prepared_backup(root, backup, mode):
            raise ValueError('The prepared backup is no longer available.')
        yield backup
        return

    workspace, owner = backup_workspace(root, backup)
    backup.parent.mkdir(parents=True, exist_ok=True)
    # Publish the workspace only when its owner can be verified by the next run.
    with tempfile.TemporaryDirectory(prefix='.drtc-ko-owner-', dir=backup.parent) as directory:
        seed = Path(directory)/'workspace'
        seed.mkdir(mode=0o700)
        atomic_write(seed/'owner.json', owner)
        if workspace.exists() or workspace.is_symlink():
            raise ValueError(f'Backup staging folder is already in use: {workspace}')
        seed.rename(workspace)

    try:
        staged = workspace / 'backup'
        staged.mkdir()
        yield staged
        atomic_write(staged/BACKUP_READY, backup_ready_data(root, backup, mode))
        if backup.exists() or backup.is_symlink():
            raise ValueError('Backup root must be a new, nonexistent folder.')
        staged.rename(backup)
    finally:
        shutil.rmtree(workspace)


def copy_backup(destination,files,dirs,source_for):
    destination.mkdir()
    for rel in dirs:
        target(destination,rel).mkdir(parents=True,exist_ok=True)
    for rel in files:
        dest=target(destination,rel)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source_for(rel),dest)
    copied,copied_dirs=tree(destination)
    if copied!=files or copied_dirs!=dirs:
        raise ValueError(f'Backup verification failed; inspect {destination.parent}.')


def begin_recovery(root, backup, mode, record):
    journal = target(backup, f'{mode}_transaction.json')
    data = json_bytes({'game_root': str(root), 'record': record})
    atomic_write(journal, data)
    return mark_recovery(root, backup, mode, sha(data))


def mark_recovery(root, backup, mode, journal_sha256):
    marker = target(root, TRANSACTION_FILE)
    atomic_write(marker, json_bytes({'mode': mode, 'backup_root': str(backup), 'journal_sha256': journal_sha256}))
    return marker


def recover_installation(root, mode, apply):
    marker_path = target(root, TRANSACTION_FILE)
    marker = read_json(marker_path)
    pending_mode = marker['mode']
    if pending_mode not in ('install', 'uninstall'):
        raise ValueError('Unknown installation recovery mode.')
    if mode is not None and pending_mode != mode:
        other = 'installation' if pending_mode == 'install' else 'removal'
        raise ValueError(f'An interrupted {other} is pending; rerun its command.')
    mode = pending_mode
    backup = Path(marker['backup_root']).resolve(strict=True)
    if paths_overlap(root, backup):
        raise ValueError('Unsafe recovery backup root.')
    journal_data = target(backup, f'{mode}_transaction.json').read_bytes()
    if sha(journal_data) != marker['journal_sha256']:
        raise ValueError('Recovery journal changed.')
    journal = json.loads(journal_data)
    if journal['game_root'] != str(root):
        raise ValueError('Recovery journal belongs to another game folder.')
    record = journal['record']
    original_root = target(backup, 'original')
    if not original_root.is_dir() or tree(original_root) != (record['original_files'], record['original_directories']):
        raise ValueError('Full original backup hash/directory verification failed.')
    record_path = target(backup, BACKUP_MANIFEST)
    live_record = read_json(record_path)
    for key in ('installation_id', 'game_build', 'original_files', 'original_directories', 'changes'):
        if live_record.get(key) != record[key]:
            raise ValueError('Backup installation manifest differs from the recovery journal.')
    state_path = target(root, STATE_FILE)
    if state_path.exists() and read_json(state_path).get('installation_id') != record['installation_id']:
        raise ValueError('Installation state belongs to another installation.')

    pending = []
    for change in reversed(record['changes']):
        rel = change['path']
        path = target(root, rel)
        current = file_sha(path) if path.is_file() else None
        if current == change['original_sha256']:
            continue
        if current != change['installed_sha256']:
            raise ValueError(f'File changed externally; recovery refused: {rel}')
        pending.append(change)
    result = {'mode': mode, 'apply': apply, 'backup_root': str(backup), 'status': 'recovery-pending'}
    if not apply:
        return result

    assert_not_running(root)
    for change in pending:
        rel = change['path']
        path = target(root, rel)
        if not path.is_file() or file_sha(path) != change['installed_sha256']:
            raise ValueError(f'Concurrent modification: {rel}')
        if change['original_sha256'] is None:
            path.unlink()
        else:
            source = target(original_root, rel)
            data = source.read_bytes()
            if sha(data) != change['original_sha256']:
                raise ValueError(f'Restoration file hash mismatch: {rel}')
            atomic_write(path, data, metadata=source)
    remove_empty_dirs(root, record['created_directories'])
    record['status'] = 'rolled-back' if mode == 'install' else 'uninstalled'
    if mode == 'uninstall':
        record['removed_at'] = datetime.datetime.now().astimezone().isoformat()
    atomic_write(record_path, json_bytes(record))
    state_path.unlink(missing_ok=True)
    marker_path.unlink()
    return {**result, 'status': record['status']}


def install(game,payload_root,backup_root=None,apply=False,_fail_after=None,*,backup_parent=None):
    root = game_root(game)
    assert_not_running(root)
    with operation_lock(root, apply):
        if target(root, UPDATE_FILE).exists():
            raise ValueError('Update recovery is pending; rerun the update command.')
        if target(root, TRANSACTION_FILE).exists():
            return recover_installation(root, 'install', apply)
        if payload_root is None:
            raise ValueError('Installation recovery already finished; rerun the install command.')
        return apply_install(root,payload_root,backup_root,apply,_fail_after,backup_parent=backup_parent)


def apply_install(game,payload_root,backup_root,apply,_fail_after,*,backup_parent):
    root,payload,backup,definition,snapshot,dirs,changes,patched=preflight(
        game,payload_root,backup_root,backup_parent=backup_parent,
    )
    result={'mode':'install','apply':apply,'game_root':str(root),'backup_root':str(backup),'game_build':definition['game_build'],
            'original_files':len(snapshot),'original_bytes':sum(v['size'] for v in snapshot.values()),
            'changed_files':sum(c['original_sha256'] is not None for c in changes),'added_files':sum(c['original_sha256'] is None for c in changes),
            'patched_exe_sha256':PATCHED_EXE if patched else None}
    token=uuid.uuid4().hex;created=set();applied=[]
    record={'schema':1,'status':'prepared','installation_id':token,'created_at':datetime.datetime.now().astimezone().isoformat(),
            'game_root':str(root),'backup_root':str(backup),'game_build':definition['game_build'],'original_files':snapshot,
            'original_directories':dirs,'changes':changes,'created_directories':[],'payload_manifest_sha256':file_sha(payload/'manifest.json')}
    planned_dirs = {parent.as_posix() for change in changes for parent in PurePosixPath(change['path']).parents
                    if parent != PurePosixPath('.') and not target(root, parent.as_posix()).is_dir()}
    record_data = json_bytes(record)
    journal = {'game_root': str(root), 'record': {**record, 'created_directories': sorted(planned_dirs)}}
    journal_data = json_bytes(journal)
    reuse = backup.exists()
    required = len(record_data) + len(journal_data)
    if reuse:
        result['backup_reused'] = True
    else:
        required += result['original_bytes']
    result.update(backup_space(root, backup, required, apply, automatic=backup_root is None))
    if not apply:return result

    with stage_backup(root, backup, 'install', reuse) as staged:
        if not reuse:
            copy_backup(staged/'original', snapshot, dirs, lambda rel: target(root, rel))
        atomic_write(staged/BACKUP_MANIFEST, record_data)
        atomic_write(staged/'install_transaction.json', journal_data)
        if game_inventory(root)!=(snapshot,dirs):
            raise ValueError('Game changed while copying the backup; game unchanged by installer.')
        validate_steam_build(root, definition['game_build'])
        assert_not_running(root)

    original_root = backup/'original'
    record_path = backup/BACKUP_MANIFEST
    marker = mark_recovery(root, backup, 'install', sha(journal_data))
    try:
        target(backup, BACKUP_READY).unlink()
        for change in changes:
            path=target(root,change['path'])
            current=file_sha(path) if path.is_file() else None
            if current!=change['original_sha256']:raise ValueError(f'Concurrent modification: {change["path"]}')
            make_parents(root,path,created)
            data=patched if change['path']=='prog.exe' else target(payload,change['payload_source']).read_bytes()
            if sha(data)!=change['installed_sha256']:raise ValueError('Payload changed during installation.')
            if change['path']=='prog.exe':assert_not_running(root)
            # Register before replacing: Ctrl+C can arrive after os.replace
            # succeeds but before the caller receives its return value.
            applied.append(change);atomic_write(path,data)
            if file_sha(path)!=change['installed_sha256']:raise ValueError('Installed file verification failed.')
            if _fail_after is not None and len(applied)>=_fail_after:raise OSError('Injected test failure')
        record['status']='installed';record['created_directories']=sorted(created)
        write_installation_record(root,record_path,record)
        result.update({'status':'installed','backup_verified':True,'manifest':str(record_path)})
    except (Exception,KeyboardInterrupt) as error:
        failures=[]
        for change in reversed(applied):
            try:
                path=target(root,change['path'])
                current=file_sha(path) if path.is_file() else None
                if current==change['original_sha256']:continue
                if current!=change['installed_sha256']:
                    raise ValueError('Changed externally during rollback; preserved for manual review.')
                if change['original_sha256'] is None:path.unlink()
                else:atomic_write(path,target(original_root,change['path']).read_bytes())
            except (Exception,KeyboardInterrupt) as rollback_error:failures.append(f'{change["path"]}: {rollback_error}')
        try:remove_empty_dirs(root,created)
        except (Exception,KeyboardInterrupt) as directory_error:failures.append(str(directory_error))
        record.update({'status':'rollback-incomplete' if failures else 'rolled-back','created_directories':sorted(created),
                       'error':str(error),'rollback_errors':failures})
        if failures:
            write_installation_record(root,record_path,record)
        else:
            atomic_write(record_path,json_bytes(record))
            state_path=target(root,STATE_FILE)
            if state_path.exists():
                if read_json(state_path).get('installation_id')!=token:
                    raise ValueError('Installation state changed externally; preserved.') from error
                state_path.unlink()
        marker.unlink()
        raise ValueError(f'Installation failed: {error}. Rollback: {record["status"]}. Backup: {backup}. '+ '; '.join(failures)) from error
    marker.unlink()
    return result


def installation_record(root,statuses,existing_backup_root=None):
    state_path=target(root,STATE_FILE)
    if not state_path.is_file():raise ValueError('No Korean patch installation record in this game folder.')
    state=json.loads(state_path.read_bytes())
    if state.get('schema')!=1:raise ValueError('Unsupported installation record schema.')
    recorded_root = Path(state['game_root']).resolve()
    if recorded_root != root:
        if existing_backup_root is None:
            raise ValueError('Installation root does not match the record; specify --existing-backup-root.')
        old_state = target(recorded_root, STATE_FILE)
        if old_state.is_file() and read_json(old_state).get('installation_id') == state['installation_id']:
            raise ValueError('The same installation record is still present at the previous game folder.')
    try:
        backup=Path(existing_backup_root or state['backup_root']).resolve(strict=True)
    except FileNotFoundError as error:
        raise ValueError('Original backup folder not found; specify --existing-backup-root.') from error
    if backup==root or backup.is_relative_to(root) or root.is_relative_to(backup):raise ValueError('Unsafe backup root in record.')
    record_path=target(backup,BACKUP_MANIFEST)
    record_data = record_path.read_bytes()
    if sha(record_data)!=state['manifest_sha256']:raise ValueError('Backup installation manifest changed.')
    record=json.loads(record_data)
    if record.get('status') not in statuses or record.get('installation_id')!=state['installation_id']:
        raise ValueError('Invalid installation record state.')
    original_root=target(backup,'original')
    if not original_root.is_dir() or tree(original_root)!=(record['original_files'],record['original_directories']):
        raise ValueError('Full original backup hash/directory verification failed.')
    return state,backup,record


def uninstall(game,apply=False,_fail_after=None,*,existing_backup_root=None):
    root = game_root(game)
    assert_not_running(root)
    with operation_lock(root, apply):
        if target(root, UPDATE_FILE).exists():
            raise ValueError('Update recovery is pending; rerun the update command.')
        if target(root, TRANSACTION_FILE).exists():
            return recover_installation(root, 'uninstall', apply)
        return apply_uninstall(root,apply,_fail_after,existing_backup_root)


def apply_uninstall(root,apply,_fail_after,existing_backup_root):
    state,backup,record=installation_record(root,{'installed','rollback-incomplete'},existing_backup_root)
    prior_status=record['status']
    state_path=target(root,STATE_FILE)
    record_path=target(backup,BACKUP_MANIFEST)
    original_root=target(backup,'original')
    originals={};actions=[];already_restored={}
    for change in record['changes']:
        path=target(root,change['path']);validate_hash(change['installed_sha256'])
        current=file_sha(path) if path.is_file() else None
        # Steam may already have restored or removed a file. Preserve that state.
        if current==change['original_sha256']:
            already_restored[change['path']]=current
            continue
        if current!=change['installed_sha256']:
            raise ValueError(f'Installed file was modified or removed; removal refused: {change["path"]}')
        if change['original_sha256'] is not None:
            validate_hash(change['original_sha256'])
            if file_sha(target(original_root,change['path']))!=change['original_sha256']:
                raise ValueError('Restoration file hash mismatch.')
        originals[change['path']]=path.read_bytes();actions.append(change)
    result={'mode':'uninstall','apply':apply,'game_root':str(root),'backup_root':str(backup),
            'restore_files':sum(c['original_sha256'] is not None for c in actions),'remove_added_files':sum(c['original_sha256'] is None for c in actions)}
    if not apply:return result
    applied=[];created=set()
    assert_not_running(root)
    if not state_path.is_file() or read_json(state_path)!=state or file_sha(record_path)!=state['manifest_sha256']:
        raise ValueError('Installation state changed during removal preflight; retry.')
    for rel,expected in already_restored.items():
        path=target(root,rel)
        current=file_sha(path) if path.is_file() else None
        if current!=expected:raise ValueError(f'Concurrent modification: {rel}')
    marker = begin_recovery(root, backup, 'uninstall', record)
    try:
        for change in reversed(actions):
            path=target(root,change['path'])
            if not path.is_file() or file_sha(path)!=change['installed_sha256']:
                raise ValueError(f'Concurrent modification: {change["path"]}')
            applied.append(change)
            if change['original_sha256'] is None:path.unlink()
            else:atomic_write(path,target(original_root,change['path']).read_bytes())
            if _fail_after is not None and len(applied)>=_fail_after:raise OSError('Injected test failure')
        # Directory cleanup can fail too; keep the installed record until it
        # has succeeded so the exception handler can restore a retryable state.
        remove_empty_dirs(root,record['created_directories'])
        record['status']='uninstalled';record['removed_at']=datetime.datetime.now().astimezone().isoformat()
        atomic_write(record_path,json_bytes(record))
        state_path.unlink()
        result['status']='uninstalled'
    except (Exception,KeyboardInterrupt) as error:
        failures=[]
        for change in reversed(applied):
            try:
                path=target(root,change['path'])
                expected=change['original_sha256'];current=file_sha(path) if path.is_file() else None
                if current==change['installed_sha256']:continue
                if current!=expected:raise ValueError('Changed externally during rollback; preserved.')
                make_parents(root,path,created);atomic_write(path,originals[change['path']])
            except (Exception,KeyboardInterrupt) as rollback_error:failures.append(f'{change["path"]}: {rollback_error}')
        record['status']='rollback-incomplete' if failures else prior_status
        record.pop('removed_at',None)
        record['error']=str(error);record['rollback_errors']=failures
        write_installation_record(root,record_path,record)
        marker.unlink()
        raise ValueError(f'Removal failed: {error}; rollback errors: {failures}; backup: {backup}') from error
    marker.unlink()
    return result

