// Erzeugt die PWA-Symbole (PNG) ohne Zusatzpakete: grüner Hintergrund, weißer Ring.
// Aufruf: npm run icons
import { writeFileSync } from 'node:fs';
import { deflateSync } from 'node:zlib';

const GRUEN = [0x2f, 0x7d, 0x4f];
const WEISS = [0xff, 0xff, 0xff];

const crcTabelle = new Uint32Array(256).map((_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
function crc32(buf) {
  let c = 0xffffffff;
  for (const b of buf) c = crcTabelle[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function block(typ, daten) {
  const laenge = Buffer.alloc(4);
  laenge.writeUInt32BE(daten.length);
  const typUndDaten = Buffer.concat([Buffer.from(typ, 'ascii'), daten]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(typUndDaten));
  return Buffer.concat([laenge, typUndDaten, crc]);
}

function png(groesse) {
  const zeilen = [];
  const mitte = groesse / 2;
  const aussen = groesse * 0.3;
  const innen = groesse * 0.19;
  for (let y = 0; y < groesse; y++) {
    const zeile = Buffer.alloc(1 + groesse * 3);
    for (let x = 0; x < groesse; x++) {
      const d = Math.hypot(x + 0.5 - mitte, y + 0.5 - mitte);
      const farbe = d <= aussen && d >= innen ? WEISS : GRUEN;
      zeile.set(farbe, 1 + x * 3);
    }
    zeilen.push(zeile);
  }
  const kopf = Buffer.alloc(13);
  kopf.writeUInt32BE(groesse, 0);
  kopf.writeUInt32BE(groesse, 4);
  kopf[8] = 8; // Bittiefe
  kopf[9] = 2; // RGB
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    block('IHDR', kopf),
    block('IDAT', deflateSync(Buffer.concat(zeilen))),
    block('IEND', Buffer.alloc(0)),
  ]);
}

const ziel = new URL('../public/', import.meta.url);
writeFileSync(new URL('icon-192.png', ziel), png(192));
writeFileSync(new URL('icon-512.png', ziel), png(512));
writeFileSync(new URL('apple-touch-icon.png', ziel), png(180));
