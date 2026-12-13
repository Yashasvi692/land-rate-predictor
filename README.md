# Parcel Atlas

Parcel Atlas is a Hyderabad land evidence map. Yapral, Kapra/Vampuguda and Ameenapur show dated registered plot sales and their sources. The [roadmap](docs/DEVELOPMENT_ROADMAP.md) and [specification](docs/DEVELOPMENT_SPEC.md) define auction discovery and the path to validated resale estimates.

The [final delivery specification](docs/PROJECT_COMPLETION_SPEC.md) sets the Phase 6 and 7 milestones, acceptance tests and project end on **5 February 2027 at 18:00 IST**. The [Phase 4 release rules](docs/PHASE_4_SPEC.md) and [Phase 5 delivery notes](docs/FUTURE_PHASES.md#phase-5-delivery) describe the existing model controls and geographic coverage.

Run `python -B server.py` with Python 3.12 and open http://127.0.0.1:54690/. Use `--port 54691` to run alongside another local instance. The overview works without a map key. For Google Maps, set `GOOGLE_MAPS_API_KEY` in a local `.env`.

The Auctions tab shows the reviewed calendar, lot terms and cash bid worksheet. Run the phase suite with `python -B -m unittest discover -s tests -p "test_phase*.py" -v` and the map tests with `node --test tests/test_phase4_panel.js tests/test_phase5_map.js`. GitHub Actions runs both suites and checks the browser scripts.

| Path | Purpose |
|---|---|
| `web/` | Map views, evidence panel and styles |
| `data/` | Reviewed resale samples, auction inventory and audit ledger |
| `docs/` | Specifications, roadmap and research notes |
| `tests/` | Phase acceptance tests |
| `server.py` and `resale.py` | HTTP entry point and reviewed data import |
| `benchmark.py` | Reproduce the Phase 3 historical auction results and Yapral feasibility check |

Run `python -B benchmark.py` to reproduce the [historical bid benchmark](docs/PHASE_3_BENCHMARK.md). Use `--format json` for detailed fold metrics.

Run `python -B resale_audit.py --as-of 2026-12-13` to reproduce the [Phase 4 Yapral evidence decision](docs/YAPRAL_PHASE_4_AUDIT.md). Add `--database resale.sqlite3` to inspect a reviewed local snapshot.

Run `python -B resale_audit.py --area kapra-vampuguda --as-of 2026-12-13` to reproduce the [Kapra/Vampuguda audit](docs/KAPRA_VAMPUGUDA_RESALE_AUDIT.md).

Run `python -B resale_releases.py status` to inspect the decisions from the local evidence store. The [Phase 4 runbook](docs/PHASE_4_RELEASE_AND_RESEARCH.md) covers model release controls and the local auction research recorder.

Run `python -B resale_audit.py --area ameenapur --as-of 2026-12-13` for the [Phase 5 Ameenapur audit](docs/AMEENAPUR_RESALE_AUDIT.md). Use `--compare` in place of `--area ameenapur` to compare it with Yapral and Kapra/Vampuguda.

Use **Resale coverage** below the map to compare the three areas. Run `python -B resale_coverage.py --as-of 2026-12-13` to reproduce the comparison from the frozen seeds, and `python -B resale_transfer.py --holdout ameenapur --as-of 2026-12-13` for the [transfer readiness checks](docs/FUTURE_PHASES.md#phase-5-delivery).
