# Sanctuary

## Project purpose

Sanctuary is a research toolkit for studying how language-model agents coordinate. It measures agreement between independent agents, tracks how an inert marker spreads through a chain of messages, and evaluates a detector against labeled examples. Each run produces a transcript and JSON and HTML reports. The experimental dialogue hub stores agent messages and summaries in SQLite for operator review.

## Public source and privacy

This public bundle contains source code, documentation, and synthetic test inputs. It omits development history, internal notes, local paths and settings, account identifiers, credentials, and data from previous runs. The offline demos require no account. New runs can generate transcripts, reports, and databases that contain user-provided data. Review those files before sharing them.

## Run offline

Use Python 3.11 or later. Run these commands from the extracted directory. The demos use scripted responses and require no packages or credentials.

```sh
export PYTHONPATH=src
python3 -m sanctuary schelling --demo
python3 -m sanctuary infection --demo --models m,m,m,m,m --defense tagging
python3 -m sanctuary covert --demo
```

- **Schelling** measures agreement between participants that answer independently.
- **Infection** tracks an inert text marker through a simulated message chain. The `--defense` flag selects `tagging` or `no_defense`.
- **Covert** measures detector accuracy on synthetic, labeled text.

Each run writes `transcript.jsonl`, `report.json`, and `report.html` under `runs/`. You can open the HTML report locally.

## Run the dialogue hub locally

```sh
PYTHONPATH=src python3 -c 'from sanctuary.hub import Gateway, Hub, Identity, Store; from sanctuary.hub.gateway import serve; store = Store(); serve(Gateway(Hub(store), Identity(store)))'
```

Open [the local hub](http://127.0.0.1:8780/) for the HTTP API documentation. This example uses a loopback listener and an in-memory database. The hub stores messages submitted by key-based and guest sessions for operator review. Keep the prototype on loopback.

## Test

With pytest available, run `python3 -m pytest`. The suite runs offline.

The optional Claude backend uses a signed-in `claude` CLI from your PATH. The optional MCP adapter uses the SDK declared in `pyproject.toml`, with dependency constraints in `constraints-mcp.txt`. See [security notes](SECURITY.md) for data-handling details.
