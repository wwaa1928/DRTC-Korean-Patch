const fs = require('node:fs'), crypto = require('node:crypto'), vm = require('node:vm');
const path = require('node:path');
const [game, stage] = process.argv.slice(2);
const src = fs.readFileSync(path.join(__dirname, 'start.js'),'utf8');
const patches = JSON.parse(fs.readFileSync(path.join(stage, 'mods/dr2c-mod-loader/assets/ko.json')))[1];
let n = 0;
const ctx = {
    Checksum: {compute: (algo, data) => crypto.createHash(algo).update(Buffer.from(data)).digest('hex')},
    File: {
        readAllBytes(name) {
            if (name.includes('/mods/')) throw Error('First launch');
            return fs.readFileSync(name);
        },
        writeAllBytes(name, data) {
            if (!name.startsWith(game+'/mods/DRTC_KO/assets/dr2c/')) throw Error(name);
            n++;
        }
    }, rpc: { exports:{} }
};
vm.runInNewContext(src, ctx);
ctx.drtcBuild(game+'/', patches);
if (n !== Object.keys(patches).length) throw Error('Skipped resources');
console.log('Verified output hashes:',n);
