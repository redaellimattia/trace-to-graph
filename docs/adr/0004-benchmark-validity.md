# Benchmark answers come from the Oracle, and Trials are sandboxed

Benchmark answers are computed from the generator's Oracle, never by running Cypher on the graph, so a wrong mapping can't confirm itself. Answers are structured and compared exactly, with no LLM judge. Each Trial is a headless `claude -p` started in an empty folder, with only one System's MCP server and tools, so it can't read the Oracle, the repository or the `.rl` file directly. These rules make the Sample synthetic and the Benchmark slower to build; without them the results would not show anything.
