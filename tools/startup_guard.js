function drtcKoAllowOverlay(gameBuild, executableHash, sources) {
    const executable = Process.mainModule.path;
    const directory = executable.replace(/[^\\/]+$/, "");
    const originals = [[executable, executableHash], ...Object.entries(sources).map(
        ([relative, hash]) => [directory + relative, hash]
    )];

    let installedBuild = null;
    try {
        const appManifest = File.readAllText(directory + "../../appmanifest_252610.acf");
        installedBuild = appManifest.match(/^\s*"buildid"\s+"(\d+)"/m)?.[1] ?? null;
    } catch (_) {
        // A copied game folder can still be checked using its own files.
    }
    let failure = installedBuild !== null && installedBuild !== gameBuild
        ? `Steam 빌드 ${installedBuild} 감지`
        : null;
    for (const [path, expected] of originals) {
        if (failure !== null) break;
        try {
            if (Checksum.compute("sha256", File.readAllBytes(path)) === expected) {
                continue;
            }
            failure = `해시 불일치 (${path.slice(directory.length)})`;
        } catch (_) {
            failure = `파일 읽기 실패 (${path.slice(directory.length)})`;
        }
    }

    const status = failure === null
        ? `지원 빌드 ${gameBuild} 검증 완료. 한글패치를 불러옵니다.`
        : `지원 빌드 ${gameBuild} 검증 실패. ${failure}. 한글패치를 건너뜁니다.`;
    try {
        File.writeAllText(directory + "drtc-ko-startup.log", `${new Date().toISOString()} ${status}\n`);
    } catch (_) {
        console.warn(status);
    }
    return failure === null;
}
