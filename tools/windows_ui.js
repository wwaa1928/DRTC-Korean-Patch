// Windows release executables have the same hash on both supported UVULA builds.
// The startup guard verifies that hash before these display hooks are installed.
function drtcKoWindowsUi() {
    if (Process.platform !== "windows" || Process.arch !== "ia32") return;
    const { base, path } = Process.mainModule;
    const directory = path.replace(/[^\\/]+$/, "");
    const labels = JSON.parse(File.readAllText(
        directory + "mods/DRTC_KO/assets/lang.json"
    )).string_literal.ko;
    const inKorean = () => globalThis.language === "ko";

    function localizeArgument(functionRva, returnRva, index, original) {
        const replacement = Memory.allocUtf8String(labels[original]);
        Interceptor.attach(base.add(functionRva), {
            onEnter(args) {
                if (this.returnAddress.equals(base.add(returnRva)) && inKorean() &&
                    args[index].readCString() === original) {
                    args[index] = replacement;
                }
            },
        });
    }

    // Splash text goes straight to glyphs_batch_plot. The loader already
    // translates UTF-8 glyphs in the glyphs_batch_plot_ex call it makes.
    localizeArgument(0x38b0, 0x7c77a, 1, "LOADING");
    // The co-op prompt constructs a timed label before it reaches plot_text.
    localizeArgument(0x4f810, 0x5d622, 0, "Press START to JOIN!");
    localizeArgument(0x74ee0, 0x75f4d, 0, "Controller connected");

    const joystickLabels = new Map([
        ["JOY OFF", labels["JOY OFF"]],
        ["NO JOY", labels["NO JOY"]],
    ]);
    for (let slot = 1; slot <= 4; slot++) {
        joystickLabels.set("JOY " + slot, labels["JOY %d"].replace("%d", String(slot)));
    }
    for (const [label, korean] of joystickLabels) {
        const plain = Memory.allocUtf8String(korean);
        // The selected controller has the game's two byte color prefix.
        const colored = Memory.alloc(korean.length * 3 + 3);
        colored.writeByteArray([0xf1, 0xf7]);
        colored.add(2).writeUtf8String(korean);
        joystickLabels.set(label, [plain, colored]);
    }
    // Some loader releases do not localize the empty swap button.
    const none = labels.NONE && Memory.allocUtf8String(labels.NONE);
    Interceptor.attach(base.add(0x7acf0), {
        onEnter(args) {
            if (!inKorean() || args[0].isNull()) return;
            const field = args[0].add(200);
            const original = field.readPointer();
            if (original.isNull()) return;
            if (none && original.readU8() === 78 && original.readCString() === "NONE") {
                this.field = field;
                this.original = original;
                field.writePointer(none);
                return;
            }
            if (!this.returnAddress.equals(base.add(0x8b6af))) return;
            const colored = original.readU8() === 0xf1 && original.add(1).readU8() === 0xf7;
            const label = original.add(colored ? 2 : 0).readCString();
            const translation = joystickLabels.get(label);
            if (translation) {
                this.field = field;
                this.original = original;
                field.writePointer(translation[colored ? 1 : 0]);
            }
        },
        onLeave() {
            if (this.field) this.field.writePointer(this.original);
        },
    });
}
