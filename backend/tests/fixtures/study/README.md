# Verification study fixtures

Copied on 2026-12-08 from TALA's public, read-only endpoints and from Horizon
Testnet, so the reconstruction tests run against records and a transaction
that really exist. The project is a synthetic demonstration record.

| File | Source |
|---|---|
| `pkg-2026-002.package.json` | `GET https://talaapp.ph/api/packages` (the PKG-2026-002 entry, without the joined project name) |
| `pkg-2026-002.project.json` | `GET https://talaapp.ph/api/projects/9b1b6a1a-…` |
| `pkg-2026-002.horizon-tx.json` | `GET https://horizon-testnet.stellar.org/transactions/3c2c89ee…` (selected fields) |
