# HOLMES

HOLMES is an offline team-composition planner for Fate/Grand Order research. It compares declared parties against example enemy scenarios using expected damage per turn as its single objective.

## Status

The current calculator evaluates a frozen example roster and declared compositions. Results are model estimates with explicit limits. General-roster search and live game integration are not implemented. HOLMES does not control a game or access an account.

## Getting started

The test suite uses the Python standard library. From the repository root, run

```sh
python -m unittest discover
```

The example configuration is a template. To run the calculator, prepare a local configuration with the required frozen reference data following the [configuration guide](config/README.md). Keep local paths and account data out of the repository.

```sh
python -m holmes.cli run --config path/to/local-config.json
python -m holmes.cli gate --config path/to/local-config.json --out-dir path/to/output
```

The gate writes validation results to the output directory and exits with a nonzero code if validation fails. Its `inputs.csv` includes absolute local paths, so keep the generated output private.

Tests that require the local reference data may be skipped when it is unavailable. To require that data for verification, set `HOLMES_STRICT=1` and point `HOLMES_CONFIG` at your local configuration.

```sh
HOLMES_CONFIG=path/to/local-config.json HOLMES_STRICT=1 python -m unittest discover
```

## Documentation

- [Documentation index](docs/README.md)
- [Phase 1 calculator](docs/PHASE1-O1.md)
- [Specification corrections](docs/SPEC-CORRECTIONS.md)

## License

See [LICENSE](LICENSE) for the MIT license. Game names and related assets belong to their respective owners.

