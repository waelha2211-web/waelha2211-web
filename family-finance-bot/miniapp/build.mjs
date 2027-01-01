// يبني worker.js من worker.src.js مع تضمين page.html كنص واحد،
// حتى يُنشر الـWorker كملف واحد عبر Cloudflare API.
import { readFileSync, writeFileSync } from "node:fs";
const page = readFileSync(new URL("./page.html", import.meta.url), "utf8");
const src = readFileSync(new URL("./worker.src.js", import.meta.url), "utf8");
if (!src.includes("__PAGE_JSON__")) throw new Error("placeholder missing");
writeFileSync(new URL("./worker.js", import.meta.url),
  src.replace("__PAGE_JSON__", () => JSON.stringify(page)));
console.log("worker.js built", page.length, "page bytes");
