// Rebuilds the Sample's graph in memory from graph.json, then answers {id, query} messages.
import init, { RelateDb } from "https://cdn.jsdelivr.net/npm/@relate/relate-wasm@1.1.0/relate.js";

const ready = (async () => {
  const [, response] = await Promise.all([init(), fetch("graph.json")]);
  const graph = await response.json();
  const started = performance.now();
  const db = new RelateDb();
  for (const [text, index] of graph.statements) {
    const { error } = JSON.parse(db.execute(text, graph.parameters[index]));
    if (error) throw new Error(`loading the graph: ${error}`);
  }
  postMessage({ ready: true, ms: performance.now() - started });
  return db;
})();
ready.catch((error) => postMessage({ failed: String(error) }));

onmessage = async ({ data: { id, query } }) => {
  const db = await ready;
  const started = performance.now();
  try {
    postMessage({ id, envelope: JSON.parse(db.execute(query, null)), ms: performance.now() - started });
  } catch (error) {
    postMessage({ id, envelope: { error: String(error) }, trapped: true });
  }
};
