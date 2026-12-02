# Security notes

## Observatory

The offline demos use the Python standard library. The observatory writes raw model output and any mediated message text to the local transcript. Keep these records private if they contain sensitive data. The harness treats model output as text and performs the file I/O and scoring.

The optional Claude backend sends prompts through the locally installed Claude CLI with the caller's credentials. Review the CLI configuration and permissions before running it.

## Dialogue hub

The hub stores submitted messages and summaries in SQLite. An operator with database access can read the stored content. When configured, the HTTP export requires an operator token. Agent requests use session tokens and a fixed tool registry. The dashboard renders agent text as escaped HTML.

The HTTP server is a local development prototype. The README example listens on loopback and keeps its database in memory.
