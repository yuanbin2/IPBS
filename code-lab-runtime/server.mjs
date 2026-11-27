import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve, relative, extname } from "node:path";

const root = fileURLToPath(new URL("./dist/", import.meta.url));
const parents = (process.env.CODE_LAB_PARENT_ORIGINS || "http://127.0.0.1:5176,http://127.0.0.1:5174,http://127.0.0.1:8001").split(",").map(x => x.trim());
for (const value of parents) {
  const url = new URL(value);
  if (url.origin !== value || url.username || url.password || (url.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(url.hostname))) throw Error("Configure exact, trusted parent origins");
}
const mime = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".zip": "application/zip", ".json": "application/json", ".css": "text/css" };
const server = createServer(async (req, res) => {
  // Static-only server: no uploads, API proxy, credentials, query-string or source logs.
  res.setHeader("Content-Security-Policy", `default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; style-src 'none'; img-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors ${parents.join(" ")}`);
  res.setHeader("Referrer-Policy", "no-referrer");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()");
  if (!["GET", "HEAD"].includes(req.method)) { res.writeHead(405); res.end(); return; }
  try {
    const pathname = decodeURIComponent(new URL(req.url, "http://static.invalid").pathname);
    // Python's JS bridge must not spawn descendant workers outside the controller.
    const isWorker = /\/assets\/(python|javascript)\.worker-/.test(pathname);
    if (isWorker) {
      res.setHeader("Content-Security-Policy", `default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'none'; child-src 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'`);
    }
    if (pathname === "/config.json") {
      res.setHeader("Content-Type", "application/json"); res.setHeader("Cache-Control", "no-store");
      res.end(JSON.stringify({ parents })); return;
    }
    const file = resolve(root, "." + (pathname === "/" ? "/index.html" : pathname));
    const name = relative(root, file);
    if (name.startsWith("..") || !mime[extname(file)] || !(await stat(file)).isFile()) throw Error("missing");
    res.setHeader("Content-Type", mime[extname(file)]);
    res.setHeader("Cache-Control", extname(file) === ".html" || isWorker ? "no-store" : "public, max-age=3600");
    if (req.method === "HEAD") res.end(); else createReadStream(file).pipe(res);
  } catch { res.writeHead(404); res.end("Not found"); }
});
server.listen(Number(process.env.CODE_LAB_PORT || 5175), process.env.CODE_LAB_HOST || "127.0.0.1", () => console.log(`Code Lab static origin: http://127.0.0.1:${process.env.CODE_LAB_PORT || 5175}`));
