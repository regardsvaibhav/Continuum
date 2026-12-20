# Synthetic India release

All facilities, inventory, demand, shipment lines and notices are fictional. The site coordinates are for display only. No patient information or actual supply operations were used. Results exercise software behavior under specific assumptions.

## Scope

| Profile | Sites | Products at each site | Default days |
| --- | --- | --- | --- |
| sample | Two sites in each of two coastal districts | 8 | 35 |
| coverage | One hospital per district | 1 | 7 |
| compact | Two hospitals and one clinic per district | AMX500, PCM500, ORS, INSR, PCV, MRVAC | 90 |
| full | All 30,000 service sites | 60, 160 or 360 of the 500-product catalogue | 1,095 |

The full network is virtual until shards are materialized. Its count of 3,942,000,000 daily observation slots is a workload size. The compact profile materializes 1,279,800 observations across 2,370 service sites. The national topology remains available for simulation. Use the output manifest's `coverage` and `tables` for actual materialized counts. `network` reports what the full topology validator checked.

## Generate and verify

Run these commands from the repository root. JSON Lines requires Python 3.11 or newer. Parquet also requires PyArrow. Every destination directory must be new.

```powershell
python -B backend/scripts/generate_india.py --profile coverage
python -B backend/scripts/generate_india.py --profile compact --format parquet --output infra/build/india-compact
python -B backend/scripts/generate_india.py --verify infra/build/india-compact
python -B backend/scripts/generate_india.py --profile full --shard-count 790 --shard-index 0 --format parquet --output infra/build/district-0000
```

Omitting `--output` streams the same validation and hashing in memory. A full run is large. Assign a separate output prefix to each district worker. A shard owns all events for its assigned facilities. The first full shard also exports the shared supply backbone. Combine all shards from one dataset version when traversing interstate routes. Add `--telemetry` to include simulated cold-store readings. The optional `--truth-output` holds latent demand, actual issues, internal balances and rolling-origin evaluation windows. Give only an independent evaluator access to a separate location. Never stage truth with app inputs.

Compact releases include one `history/<LGD district code>.json.gz` archive per district. The keys are `<facilityId>|<productId>` and the values are daily rows in ascending date order. A missing report has null issues and a null stockout flag. A stockout-censored row records the fulfilled quantity. A true zero has a reported quantity of zero without a stockout. A product outside an assortment has no series.

For an AWS Batch array worker, put `backend` on the Python module path, supply a current boto3 and PyArrow, set the array size to the district count and use the following command with the intended bucket and a new release identifier.

```sh
python -B -m continuum.synthetic.batch --bucket "$BUCKET" --run-id "$RELEASE"
```

The worker takes its shard index from `AWS_BATCH_JOB_ARRAY_INDEX` or `--shard-index`. It stages one Parquet shard locally and uploads public files to `synthetic/<datasetId>/<run-id>/shard-<index>-of-<count>/`. Conditional writes prevent overwrites. Identical retries can resume from previous files. Grant upload and read permissions for the assigned prefix. A completed shard has a manifest written last. Do not promote a partial set of shards as a complete release.

## Provenance and limitations

The [Government of India Local Government Directory](https://data.gov.in/resource/local-government-directory-lgd-districts) supplies public codes and English names. `geography.json` pins a [district release](https://github.com/ramSeraph/opendata/releases/tag/lgd-parquet-latest) observed on 8 December 2026, the [district geometry](https://github.com/ramSeraph/indian_admin_boundaries/releases/tag/districts) used for display anchors, source hashes and attribution. Twenty districts without matching geometry use explicitly synthetic anchors. Every date in this release uses the same geography. A changed boundary release requires a new version and a checked district crosswalk.

The scenario pack was authored by a dedicated sub-agent. Deterministic arithmetic expands the approved definitions. Site demand incorporates a seasonal curve, reporting gaps and selected regional shocks. The simulation uses twice-weekly replenishment schedules, a four-week lot rotation with explicit returns and separate held stock. Supplier availability beyond the service layer is modeled through a connected supply graph and synthetic district-store capacities. Each service-site series has an independent replayable ledger. The wider network does not simulate simultaneous upstream procurement competition across every site.

The Odisha trace is an independent, fixed batch exercise with seven connected legs and a complete recall branch. The other scenario cards define evidence and scoped tests. They do not all run as separate event-driven simulations. Text eligibility requires publication and ingestion by the decision cutoff. When backtesting, filter observations by ingestion time at every historical cutoff. These simulations do not establish clinical accuracy or validate a thermal model.
