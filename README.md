# Parcel Atlas

Parcel Atlas is a Hyderabad land evidence map. The [Yapral pilot](docs/YAPRAL_RESALE_PILOT.md) shows dated registered plot sales and their sources. The [roadmap](docs/DEVELOPMENT_ROADMAP.md) and [specification](docs/DEVELOPMENT_SPEC.md) define auction discovery and the path to validated resale estimates.

Development planning after the historical benchmark starts with the [Phase 4 map and model specification](docs/PHASE_4_SPEC.md). The [Phases 5–7 plan](docs/FUTURE_PHASES.md) covers geographic replication, more auction issuers and public operation.

Run `python -B server.py` with Python 3.12 and open http://127.0.0.1:54690/. Use `--port 54691` to run alongside another local instance. The overview works without a map key. For Google Maps, set `GOOGLE_MAPS_API_KEY` in a local `.env`.

The Auctions tab shows the reviewed calendar, lot terms and cash bid worksheet. Run both phases with `python -B -m unittest discover -s tests -p "test_phase*.py" -v`. GitHub Actions runs the suite and validates the browser scripts. Add a test module with each new phase so its acceptance checks can run independently.

| Path | Purpose |
|---|---|
| `web/` | Map views, evidence panel and styles |
| `data/` | Reviewed Yapral seed and prior audit ledger |
| `docs/` | Specifications, roadmap and research notes |
| `tests/` | Phase acceptance tests |
| `server.py` and `resale.py` | HTTP entry point and reviewed data import |
| `benchmark.py` | Reproduce the Phase 3 historical auction results and Yapral feasibility check |

Run `python -B benchmark.py` to reproduce the [historical bid benchmark](docs/PHASE_3_BENCHMARK.md). Use `--format json` for detailed fold metrics.
