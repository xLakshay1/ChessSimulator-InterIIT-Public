// Build a browser bundle from the upstream GPL-3.0-or-later source package.
import { build } from "esbuild";
import { mkdir, copyFile } from "node:fs/promises";
const source = "node_modules/@lichess-org/chessground";
const output = "vendor/chessground";
await mkdir(output, { recursive: true });
await build({
  entryPoints: [source + "/dist/chessground.js"],
  bundle: true,
  format: "iife",
  globalName: "LichessBoard",
  outfile: output + "/chessground.js",
  sourcemap: true,
  legalComments: "inline",
});
for (const name of [
  "chessground.base.css",
  "chessground.brown.css",
  "chessground.cburnett.css",
]) {
  await copyFile(source + "/assets/" + name, output + "/" + name);
}
await copyFile(source + "/LICENSE", output + "/LICENSE");
console.log("Built Chessground from its upstream source package.");
