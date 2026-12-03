// Lore for Anna's engine (bundle/lore.js) with a real model behind complete(), on a complete load of the fixture.
//   node realrun.mjs <lore.js> <label> <out.md>
// The model is NVIDIA's nemotron-3.5-lightning (OpenAI-compatible), standing in for Anna's model: Gemini is
// blocked in this environment. complete() gets exactly what Anna's llm.complete would: systemPrompt + messages.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [lorePath, label, out] = process.argv.slice(2);
const L = await import(pathToFileURL(path.resolve(lorePath)).href);
const fixture = JSON.parse(fs.readFileSync(process.env.FIXTURE || "../anna-lore/tests/fixtures/falkordb-py.json"));
const MODEL = process.env.NV_MODEL || "nvidia/nemotron-3.5-lightning-30b-a3b";
// The same checks judge both versions: v0.1.2's.
const J = await import(pathToFileURL(path.resolve(path.dirname(lorePath), "lore-v0.1.2.js")).href);

// As in tests/review-0.1.2.test.mjs: the whole fixture, read in full.
const prs = fixture.prs.filter(p => p.state !== "merged" || p.files.length);
const merged = prs.filter(p => p.state === "merged").length;
const g = L.buildGraph({ ...fixture, prs, files_for: merged, merged_total: merged, files_read: merged, partial: false }, fixture.fetched_at);

let calls = 0;
const GEMINI = process.env.GEMINI_API_KEY ? (process.env.GEMINI_MODEL || "gemini-3.8-flash") : null;
async function geminiComplete({ systemPrompt, messages }) {
  // Agent steps are JSON ({"tool": ...} or {"answer": ...}). Without a JSON response type, Gemini reads the tool list in
  // the prompt as native tools and stops with MALFORMED_FUNCTION_CALL and no text. Anna's own API isn't affected.
  const json = /You work in steps/.test(systemPrompt || "");
  const body = { systemInstruction: { parts: [{ text: systemPrompt }] },
    generationConfig: { temperature: 0.2, ...(json ? { responseMimeType: "application/json" } : {}) },
    contents: messages.map(m => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] })) };
  for (let attempt = 0; attempt < 4; attempt++) {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${GEMINI}:generateContent`, {
      method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": process.env.GEMINI_API_KEY }, body: JSON.stringify(body) });
    if (r.ok) {
      const parts = (await r.json()).candidates?.[0]?.content?.parts || [];
      return parts.filter(p => !p.thought).map(p => p.text || "").join("").trim();
    }
    console.error("gemini", r.status, (await r.text()).slice(0, 160));
    await new Promise(res => setTimeout(res, 15000 * (attempt + 1)));
  }
  throw new Error("model call failed");
}
async function complete({ systemPrompt, messages }) {
  calls++;
  if (GEMINI) return geminiComplete({ systemPrompt, messages });
  const body = { model: MODEL, temperature: 0.2, max_tokens: 12000,
    messages: [{ role: "system", content: systemPrompt }, ...messages.map(m => ({ role: m.role, content: m.content }))] };
  for (let attempt = 0; attempt < 4; attempt++) {
    const r = await fetch("https://integrate.api.nvidia.com/v1/chat/completions", {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer dummy" }, body: JSON.stringify(body) });
    if (r.ok) return ((await r.json()).choices[0].message.content || "").replace(/<think>[\s\S]*?<\/think>/g, "").trim();
    await new Promise(res => setTimeout(res, 5000 * (attempt + 1)));
  }
  throw new Error("model call failed");
}

const lines = [`# ${label}`, "", `Engine: ${lorePath.split("/").pop()}. Model: ${GEMINI || MODEL + " (NVIDIA; stand-in for Gemini)"}. Load: FalkorDB/falkordb-py fixture, complete (partial: ${L.coverage(g).partial}).`, ""];
const judge = text => [J.overclaims(text), J.commitments(text)];
function report(title, text, res) {
  const [o, c] = judge(text);
  lines.push(`## ${title}`, "", "> " + String(text).replace(/\n/g, "\n> "), "",
    `- Overclaims in the final text: ${o.length}` + o.map(s => `\n  - "${s}"`).join(""),
    `- Commitments in the final text: ${c.length}` + c.map(s => `\n  - "${s}"`).join(""),
    `- Citations [owner/repo#n]: ${new Set(String(text).match(/\[[\w.-]+\/[\w.-]+#\d+\]/g) || []).size}`,
    `- Notes shown with it: ${(res.caveats || []).length} "Read with care"${res.commitments ? `, ${res.commitments.length} "Before you post"` : ""}${"rewritten" in res ? `; rewrite asked: ${res.rewritten ? "yes" : "no"}` : ""}`, "");
  console.log(title.slice(0, 60), "| over", o.length, "| promise", c.length);
}

for (const q of ["Who knows the most about this project overall?", "Who has been most active in this repo's history?",
                 "Which areas does only one active person know?"]) {
  calls = 0;
  try {
    const res = await L.runAgent(g, q, { complete });
    if (!res) { lines.push(`## Ask: ${q}`, "", "No answer.", ""); continue; }
    report(`Ask: ${q} (${calls} model calls)`, res.text, res);
  } catch (e) { lines.push(`## Ask: ${q}`, "", `Failed: ${e.message}`, ""); }
}
for (const ref of ["#299", "#306"]) {
  calls = 0;
  try {
    const res = await L.triage(g, ref, { complete });
    report(`Triage draft for ${ref} (${calls} model calls)`, res.draft, res);
  } catch (e) { lines.push(`## Triage ${ref}`, "", `Failed: ${e.message}`, ""); }
}
const risk = L.knowledgeRisk(g);
lines.push("## Knowledge risk (no model)", "");
for (const r of risk) lines.push(`- \`${r.area}\`: ${L.riskText ? L.riskText(r) : `${r.recent_prs} merged PRs; knowers: ${r.knowers.join(", ") || "none"}`}`);
fs.writeFileSync(out, lines.join("\n"));
