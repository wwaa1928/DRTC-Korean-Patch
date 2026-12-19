// Only patch verified English bytes. Never modify the original DeathForth tree.
function drtcBuild(root, patches) {
    const target = root + "mods/DRTC_KO/assets/dr2c/";
    const hash = data => Checksum.compute("sha256", data);
    for (const [name, [before, after, size, edits]] of Object.entries(patches)) {
        if (!/^(deathforth|data)\/[a-z0-9_ .()\/-]+\.(df|txt)$/i.test(name) || name.includes(".."))
            throw Error("Invalid resource path: " + name);
        const src = File.readAllBytes(root + name);
        if (hash(src) !== before) throw Error("Unsupported game file: " + name);
        try {
            if (hash(File.readAllBytes(target + name)) === after) continue;
        } catch (_) {}
        const input = new Uint8Array(src), output = new Uint8Array(size);
        let cursor = 0, offset = 0;
        for (const [start, end, text] of edits) {
            output.set(input.subarray(cursor, start), offset);
            offset += start - cursor;
            const bytes = unescape(encodeURIComponent(text));
            for (let i = 0; i < bytes.length; ++i) output[offset++] = bytes.charCodeAt(i);
            cursor = end;
        }
        output.set(input.subarray(cursor), offset);
        if (hash(output.buffer) !== after) throw Error("Translation mismatch: " + name);
        File.writeAllBytes(target + name, output.buffer);
    }
}

rpc.exports.init = function () {
    const root = Process.mainModule.path.replace(/[^\\/]+$/, "");
    const log = root + "drtc-ko-startup.log";
    let status = "지원하지 않는 게임 버전";
    try {
        const [id, patches] = JSON.parse(File.readAllText(root + "mods/dr2c-mod-loader/assets/ko.json"));
        if (!drtcKoAllowOverlay(id, ORIGINAL, STARTUP)) { status = File.readAllText(log); return; }
        drtcBuild(root, patches);
        require_index();
        drtcKoWindowsUi();
        status = "한국어 준비 완료 " + id + " / " + Object.keys(patches).length;
    } catch (error) {
        status = String(error.stack || error);
    } finally {
        const stream = new File(log, "w");
        stream.write("DRTC " + Process.id + " " + status + "\n");
        stream.close();
    }
};
