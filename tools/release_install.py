"""Build translated resources locally, then use the verified backup installer."""
import argparse,base64,json,lzma,shutil,sys,tempfile,urllib.request,zlib
from pathlib import Path
from . import installer_common as common
from .patch_update import recover as recover_update, update
from .startup_guard import guard_payload
from build_ko import build_local,verified_loader,RELEASE_ROOT

# The V204 loader needs Frida 17.0 or later, and Frida 17.20 breaks its file reads.
GADGET_URL='https://github.com/frida/frida/releases/download/17.19.0/frida-gadget-17.19.0-linux-x86_64.so.xz'
GADGET_XZ_SHA256='3d810b1faa47cd81bd7955c668389a9fa4d977f24545fda39025193f69498dfa'
GADGET_SHA256='750f3f455834d84afe787c433f1942c0ac7e8f50186dd31e25940e7dccdde234'


def linux_gadget(path=None, *, installed=None):
    """Use an explicit gadget, a verified installed copy, or a verified download."""
    if path is not None:
        data = Path(path).read_bytes()
    else:
        if installed is not None and installed.is_file():
            data = installed.read_bytes()
            if common.sha(data) == GADGET_SHA256:
                return data
        with urllib.request.urlopen(GADGET_URL, timeout=120) as response:
            data = response.read()
    if common.sha(data)==GADGET_XZ_SHA256:data=lzma.decompress(data)
    if common.sha(data)!=GADGET_SHA256:
        raise ValueError(f'Frida gadget SHA-256 mismatch; use {GADGET_URL}')
    return data


def prepare_payload(game,loader,payload,gadget=None):
    native=not (game/'prog.exe').exists()
    loader,files=verified_loader(loader)
    record=build_local(game,loader,payload/'DRTC_KO')
    entries=[]
    for path in sorted((payload/'DRTC_KO').rglob('*')):
        if path.is_file():
            rel=path.relative_to(payload).as_posix()
            entries.append({'source':rel,'target':'mods/'+rel,'sha256':common.file_sha(path)})
            # On Linux the loader skips resources-only mods and reads its own assets folder.
            if native and rel.startswith('DRTC_KO/assets/'):
                entries.append({**entries[-1],'target':'mods/dr2c-mod-loader/'+rel[len('DRTC_KO/'):]})
    replaced={entry['target'] for entry in entries}
    for rel,expected in files.items():
        if native and (rel=='dr2c-gadget.dll' or rel in replaced):continue
        dest=common.target(payload,'loader/'+rel)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(common.target(loader,rel),dest)
        if common.file_sha(dest)!=expected:raise ValueError('Loader changed during preparation.')
        entries.append({'source':'loader/'+rel,'target':rel,'sha256':expected})
    if native:
        installed = common.target(game, 'dr2c-gadget.so') if gadget is None else None
        common.target(payload,'loader/dr2c-gadget.so').write_bytes(linux_gadget(gadget, installed=installed))
        entries.append({'source':'loader/dr2c-gadget.so','target':'dr2c-gadget.so','sha256':GADGET_SHA256})
    game_build = record['game_build']
    manifest={'schema':1,'game_build':game_build,
        'original_exe_sha256':common.LINUX_EXE_SHA256 if native else common.ORIGINAL_EXE,
        'patched_exe_sha256':None if native else common.PATCHED_EXE,
        'source_sha256':common.source_builds()[game_build],
        'random_name_source_sha256':record.get('random_name_source_sha256',{}),'files':entries}
    guard_payload(payload, manifest)
    (payload/'manifest.json').write_bytes(common.json_bytes(manifest))
    return record


def install_local(game,loader,backup=None,apply=False,gadget=None,*,updating=False,existing_backup_root=None,
                  backup_parent=None):
    root=common.game_root(game)
    common.assert_not_running(root)
    if updating and common.target(root,common.UPDATE_FILE).exists():
        return update(root,None,apply=apply)
    if common.target(root,common.TRANSACTION_FILE).exists():
        if updating:
            raise ValueError('Install or removal recovery is pending; rerun the interrupted command.')
        return common.install(root,None,apply=apply)
    installed=common.target(root,common.STATE_FILE).is_file()
    if updating and not installed:
        raise ValueError('No Korean patch installation record in this game folder.')
    if not updating:
        if installed or common.target(root,common.UPDATE_FILE).exists():
            raise ValueError('An installation record already exists; use --update.')
        common.executable(root)
    if loader is None:
        raise ValueError('--loader-root is required when building the patch.')
    loader,_=verified_loader(loader)
    if root==loader or loader.is_relative_to(root) or root.is_relative_to(loader):
        raise ValueError('Download the loader into a separate folder outside the game.')
    if backup is not None or backup_parent is not None:
        location = Path(backup if backup is not None else backup_parent).resolve()
        for protected in (RELEASE_ROOT,loader):
            if location.is_relative_to(protected) or (backup is not None and protected.is_relative_to(location)):
                raise ValueError('Backup must not overlap the release or loader folder.')
        if backup is not None:
            backup = location
        else:
            backup_parent = location
    temp_base=Path(tempfile.gettempdir()).resolve()
    if any(temp_base==p or temp_base.is_relative_to(p) for p in (root,loader,RELEASE_ROOT)):
        raise ValueError('Temporary storage must be outside the game, loader, and release folder.')
    with tempfile.TemporaryDirectory(prefix='drtc-ko-install-') as folder:
        payload=Path(folder)/'payload'
        record=prepare_payload(root,loader,payload,gadget)
        if updating:
            result=update(root,payload,backup,apply,existing_backup_root=existing_backup_root,backup_parent=backup_parent)
        else:
            result=common.install(root,payload,backup,apply,backup_parent=backup_parent)
        result['build']={k:record[k] for k in ('source_df_hashes_verified','translated_script_entries',
            'replaced_literal_occurrences','generated_df_files','native_po_entries_applied','empty_sentinel_entries',
            'random_name_rows_applied','random_name_tables_skipped')}
        return result


def recover_local(game, apply=False):
    root = common.game_root(game)
    common.assert_not_running(root)
    update_marker = common.target(root, common.UPDATE_FILE)
    transaction = common.target(root, common.TRANSACTION_FILE)
    result = {'mode': 'recover', 'apply': apply, 'status': 'no-recovery-needed'}
    if not update_marker.exists() and not transaction.exists():
        return result
    with common.operation_lock(root, apply):
        if update_marker.exists():
            return recover_update(root, apply)
        if transaction.exists():
            return common.recover_installation(root, None, apply)
    return result


_ART=(
    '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'
    '/dsvbf86/Qs5LTwe')


class _Art(argparse.Action):
    def __call__(self,parser,*_):
        print(zlib.decompress(base64.b64decode(_ART)).decode('utf-8'));parser.exit()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root',type=Path,required=True)
    parser.add_argument('--loader-root',type=Path,help='Unmodified V204.2, V204.0, or V202.0 loader folder. Unneeded during recovery.')
    destination=parser.add_mutually_exclusive_group()
    destination.add_argument('--backup-root',type=Path,help='New backup path or the path of a verified unused backup.')
    destination.add_argument('--backup-parent',type=Path,help='Existing folder for automatically named backups.')
    parser.add_argument('--existing-backup-root',type=Path,help='With --update, locate the existing backup after moving it or the game.')
    parser.add_argument('--frida-gadget',type=Path,help='Native Linux only: local Frida Gadget; otherwise reuse a verified installed copy or download it.')
    operation=parser.add_mutually_exclusive_group()
    operation.add_argument('--update',action='store_true',help='Update a verified existing installation and keep its backup.')
    operation.add_argument('--recover',action='store_true',help='Find and recover an interrupted install, update, or removal from its journal.')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--apply',action='store_true',help='Apply the selected operation after verification.')
    mode.add_argument('--check','--dry-run',dest='check',action='store_true',help='Check the selected operation without changing the game (default).')
    parser.add_argument('--wait',action=_Art,nargs=0,help='???')
    args=parser.parse_args()
    if args.existing_backup_root is not None and not args.update:
        parser.error('--existing-backup-root requires --update.')
    if args.recover and any(path is not None for path in (args.loader_root, args.backup_root, args.backup_parent,
                                                         args.frida_gadget)):
        parser.error('--recover uses the paths stored in the recovery journal; supply only --game-root and --check or --apply.')
    try:
        if args.recover:
            result = recover_local(args.game_root, args.apply)
        else:
            result = install_local(args.game_root, args.loader_root, args.backup_root, args.apply, args.frida_gadget,
                                   updating=args.update, existing_backup_root=args.existing_backup_root,
                                   backup_parent=args.backup_parent)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as error:print('ERROR: '+str(error),file=sys.stderr);return 1
    return 0
