import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";

mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" });

const $ = (selector) => document.querySelector(selector);
const MAX_TEXT = 160;
const EXAMPLES = {
  "Node counts": "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS nodes ORDER BY nodes DESC",
  "Full-text search":
    "MATCH (s:Span) SEARCH s IN (FULLTEXT INDEX span_text FOR 'refund' LIMIT 5) SCORE AS relevance\n" +
    "RETURN s.trace_id AS trace, s.name AS span, relevance",
  "Slowest Traces":
    "MATCH (t:Trace)-[:ROOT]->(r:Span)\nRETURN t.id AS trace, r.name AS root, r.duration_ms AS ms\n" +
    "ORDER BY ms DESC LIMIT 5",
};

let worker;
let pending = new Map();
let nextId = 0;
let loaded;

function startWorker() {
  worker = new Worker("worker.js", { type: "module" });
  status("Loading Relate (WebAssembly) and rebuilding the graph…");
  loaded = new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => {
      if (data.ready) {
        status(`Graph ready: rebuilt in this tab in ${seconds(data.ms)}.`);
        resolve();
      } else if (data.failed) {
        status(`Could not load the graph: ${data.failed}`, true);
        reject(new Error(data.failed));
      } else {
        pending.get(data.id)?.(data);
        pending.delete(data.id);
        if (data.trapped) restart("The engine stopped and the graph is being rebuilt.");
      }
    };
    worker.onerror = (event) => {
      status(`The worker failed: ${event.message}`, true);
      reject(new Error(event.message));
    };
  });
}

function run(query) {
  const id = nextId++;
  return new Promise((resolve) => {
    pending.set(id, resolve);
    worker.postMessage({ id, query });
  });
}

function restart(reason) {
  worker.terminate();
  for (const resolve of pending.values()) resolve({ envelope: { error: reason } });
  pending = new Map();
  startWorker();
}

function status(text, failed = false) {
  const element = $("#status");
  element.textContent = text;
  element.classList.toggle("failed", failed);
}

const seconds = (ms) => `${(ms / 1000).toFixed(2)} s`;

function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function showResult(container, { envelope, ms }) {
  container.replaceChildren();
  if (envelope.error) {
    container.append(element("p", { className: "error", textContent: envelope.error }));
    return;
  }
  const columns = envelope.columns ?? [];
  const rows = envelope.rows ?? [];
  const head = element("tr", {}, ...columns.map((c) => element("th", { textContent: c })));
  const body = rows.map(
    (row) => element("tr", {}, ...columns.map((c) => cell(row[c]))),
  );
  container.append(
    element("table", {}, element("thead", {}, head), element("tbody", {}, ...body)),
    element("p", {
      className: "meta",
      textContent: `${rows.length} row${rows.length === 1 ? "" : "s"}` +
        (ms === undefined ? "" : ` in ${ms.toFixed(1)} ms`),
    }),
  );
}

function cell(value) {
  const text = format(value);
  const td = element("td", { textContent: text.length > MAX_TEXT ? `${text.slice(0, MAX_TEXT)}…` : text });
  if (text.length > MAX_TEXT) td.title = text;
  if (value === null || value === undefined) td.className = "null";
  return td;
}

function format(value) {
  if (value === null || value === undefined) return "null";
  if (Array.isArray(value)) {
    return value.every(isElement) ? value.map(format).join("") : value.map(format).join(", ");
  }
  if (value.kind === "node") return `(:${value.labels.join(":")} ${key(value.properties)})`;
  if (value.kind === "relationship") return `-[:${value.type}]-`;
  if (typeof value === "object") return JSON.stringify(value);
  if (typeof value === "number" && !Number.isInteger(value)) return String(+value.toFixed(4));
  return String(value);
}

const isElement = (value) => value?.kind === "node" || value?.kind === "relationship";

function key(properties) {
  if (properties.span_id) return `${properties.name ?? ""} ${properties.span_id}`.trim();
  if (properties.version) return `${properties.prompt} ${properties.version}`;
  return String(properties.id ?? properties.name ?? "");
}

function useQuery(query) {
  $("#query").value = query;
  $("#playground").scrollIntoView({ behavior: "smooth" });
  $("#query").focus();
}

async function runPlayground() {
  const output = $("#playground-result");
  $("#run").disabled = true;
  $("#stop").disabled = false;
  output.replaceChildren(element("p", { className: "meta", textContent: "Running…" }));
  try {
    await loaded;
    showResult(output, await run($("#query").value));
  } finally {
    $("#run").disabled = false;
    $("#stop").disabled = true;
  }
}

function bugCard(bug) {
  const result = element("div", { className: "result" },
    element("p", { className: "meta", textContent: "Waiting for the graph…" }));
  const diagram = element("pre", { className: "mermaid", textContent: bug.mermaid });
  const card = element("article", { className: "bug" },
    element("h3", { textContent: bug.question }),
    element("p", { className: "label" }, "Cookbook query ", element("code", { textContent: bug.cookbook }),
      ", run live in this tab:"),
    result,
    element("div", { className: "diagram" }, diagram),
    details("The Cookbook query", bug.cypher),
    details("The path query behind the diagram (drawn by render_mermaid.py)", bug.diagram_cypher),
    element("button", { className: "link", textContent: "Edit in the query box", onclick: () => useQuery(bug.cypher) }),
  );
  return { card, result, cypher: bug.cypher };
}

function details(summary, code) {
  return element("details", {}, element("summary", { textContent: summary }),
    element("pre", {}, element("code", { textContent: code })));
}

async function main() {
  for (const [name, query] of Object.entries(EXAMPLES)) {
    $("#examples").append(element("button", { className: "link", textContent: name, onclick: () => useQuery(query) }));
  }
  $("#query").value = EXAMPLES["Node counts"];
  $("#run").onclick = runPlayground;
  $("#stop").onclick = () => restart("Stopped. The graph is being rebuilt.");
  $("#query").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) runPlayground();
  });
  startWorker();
  const bugs = await (await fetch("bugs.json")).json();
  const cards = bugs.map(bugCard);
  $("#bugs").append(...cards.map((c) => c.card));
  await mermaid.run({ nodes: [...document.querySelectorAll("pre.mermaid")] });
  await loaded;
  for (const { result, cypher } of cards) showResult(result, await run(cypher));
}

main();
