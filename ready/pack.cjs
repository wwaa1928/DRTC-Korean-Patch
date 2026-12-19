const esbuild = require('esbuild');
const fs = require('fs');
const alias = Object.fromEntries(fs.readdirSync('node_modules/@frida').map(k => [k,'@frida/'+k]));
const result = esbuild.buildSync({entryPoints:['index.js'],bundle:true,platform:'browser',format:'esm',target:'es2020',alias,metafile:true,outfile:'../mod.js'});
fs.writeFileSync('../meta.json',JSON.stringify(result.metafile));
