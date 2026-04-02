# amplifier-module-grove

Amplifier modules for Grove IDE integration. Provides a hook for lifecycle event relay and a tool for UI action triggering.

## Installation

Register as an Amplifier app bundle (automatically composes with every session):

```bash
amplifier bundle add \
  git+https://github.com/manojp99/amplifier-module-grove@main#subdirectory=behaviors/grove.yaml \
  --app
```

## Modules

### hooks-host-relay

Generic hook module that relays Amplifier lifecycle events to the host app over HTTP. Reads `AMPLIFIER_GROVE_URL` from environment — inactive when not set.

### tool-grove-actions

Grove-specific tool that exposes a `grove_actions` tool for triggering UI actions (e.g., opening files). Reads `AMPLIFIER_GROVE_URL` from environment — invisible when not set.

## Development

```bash
# Install dependencies for testing
cd modules/hooks-host-relay && pip install -e ".[dev]" && pip install pytest pytest-asyncio httpx
cd modules/tool-grove-actions && pip install -e ".[dev]" && pip install pytest pytest-asyncio httpx

# Run tests
cd modules/hooks-host-relay && python -m pytest tests/ -v
cd modules/tool-grove-actions && python -m pytest tests/ -v
```
