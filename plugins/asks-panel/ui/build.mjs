import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.join(__dirname, "dist");
fs.mkdirSync(outDir, { recursive: true });

const built = await esbuild.build({
  entryPoints: [path.join(__dirname, "panel.js")],
  bundle: true,
  minify: true,
  format: "esm",
  write: false,
  target: ["es2022"],
});

const js = built.outputFiles[0].text;

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Asks</title>
<style>
  :root {
    color-scheme: light dark;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--color-background-primary, #ffffff);
    color: var(--color-text-primary, #1f1f24);
    font-family: var(--font-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
    font-size: 13px;
    line-height: 1.45;
  }
  #root { padding: 12px; display: flex; flex-direction: column; gap: 12px; }
  .header {
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--color-border-primary, rgba(128,128,128,0.22));
  }
  .title-wrap { display: flex; align-items: center; gap: 6px; }
  .title { font-weight: 650; font-size: 14px; }
  .count {
    font-size: 11px; font-weight: 600; padding: 1px 6px; border-radius: 999px;
    background: var(--color-background-secondary, rgba(124,58,237,0.12));
    color: var(--color-text-secondary, #6d28d9);
  }
  .hdr-actions { display: flex; align-items: center; gap: 6px; }
  .send-all {
    border: none; border-radius: 6px; padding: 5px 10px;
    background: #6d28d9; color: #ffffff;
    font-weight: 600; font-size: 12px; cursor: pointer;
  }
  .send-all:hover { background: #5b21b6; }
  .section { display: flex; flex-direction: column; gap: 6px; }
  .section-label, .section-toggle {
    font-size: 11px; font-weight: 650; text-transform: uppercase; letter-spacing: 0.05em;
    color: var(--color-text-tertiary, #71717a);
  }
  .section-toggle {
    background: none; border: none; padding: 2px 0; text-align: left; cursor: pointer;
  }
  .card {
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
    padding: 9px 10px; border-radius: 8px; cursor: pointer;
    background: var(--color-background-secondary, rgba(128,128,128,0.08));
    border: 1px solid var(--color-border-primary, rgba(128,128,128,0.2));
    transition: border-color 0.12s ease, background 0.12s ease;
  }
  .card:hover {
    border-color: #7c3aed;
    background: var(--color-background-tertiary, rgba(124,58,237,0.08));
  }
  .card.routed {
    border-style: dashed;
  }
  .card-main { flex: 1; min-width: 0; }
  .phrase-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .dot { color: #7c3aed; font-size: 11px; flex-shrink: 0; }
  .routed-dot { color: #d97706; font-weight: 700; }
  .phrase { font-weight: 600; word-break: break-word; }
  .badge {
    font-size: 10px; font-weight: 600; padding: 1px 6px; border-radius: 999px;
    background: rgba(217,119,6,0.14); color: #b45309;
  }
  .context {
    margin-top: 3px; font-size: 12px;
    color: var(--color-text-secondary, #52525b);
    word-break: break-word;
  }
  .actions { display: flex; align-items: center; gap: 2px; flex-shrink: 0; }
  .icon-btn {
    border: none; background: transparent; cursor: pointer;
    color: var(--color-text-tertiary, #71717a);
    width: 24px; height: 24px; border-radius: 5px;
    display: inline-flex; align-items: center; justify-content: center; font-size: 13px;
  }
  .icon-btn:hover {
    background: var(--color-background-tertiary, rgba(128,128,128,0.16));
    color: var(--color-text-primary, #1f1f24);
  }
  .icon-btn.dismiss:hover { color: #dc2626; }
  .empty {
    text-align: center; padding: 28px 14px;
    color: var(--color-text-secondary, #71717a);
  }
  .empty-title { font-weight: 600; font-size: 14px; color: var(--color-text-primary, inherit); margin-bottom: 6px; }
  .empty-sub { font-size: 12px; line-height: 1.55; }
  .empty-sub code {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px;
    background: var(--color-background-secondary, rgba(128,128,128,0.12));
    padding: 1px 4px; border-radius: 4px;
  }
  .toast {
    position: fixed; left: 12px; right: 12px; bottom: 12px;
    padding: 8px 10px; border-radius: 7px; font-size: 12px; font-weight: 500;
    background: #18181b; color: #fafafa;
    opacity: 0; pointer-events: none; transform: translateY(6px);
    transition: opacity 0.15s ease, transform 0.15s ease;
  }
  .toast.warn { background: #92400e; color: #fffbeb; }
  .toast.show { opacity: 1; transform: translateY(0); }
</style>
</head>
<body>
  <div id="root"></div>
  <div id="toast" class="toast" role="status" aria-live="polite"></div>
  <script type="module">${js}</script>
</body>
</html>
`;

const outFile = path.join(outDir, "panel.html");
fs.writeFileSync(outFile, html, "utf8");
console.log(`Built ${outFile} (${Buffer.byteLength(html, "utf8")} bytes)`);
