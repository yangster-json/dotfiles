# drives.app (`drives.py`, starbase JSON API)

```
D=~/.skills/web-browse/sites/drives-app/drives.py
```

Never ketch_scrape drives.app: it's a JS-only page (title "celadon"), and the headless browser rejects the internal Pure CA (`ERR_CERT_AUTHORITY_INVALID`). Use the API instead.

| Command | Purpose |
|---|---|
| `python3 $D query '<q>' [--json]` | filter drives with the app's search syntax (`?q=` of a drives.app URL, URL-decoded) |
| `python3 $D get <path>` | raw GET of `/api/starbase/api/v1/<path>`, e.g. `drives?serial_number=X&limit=1`, `reservations`, `launchpads?testbed=T`, `testbeds`, `history?...`, `jobs?principal=U`, `models` |

Query syntax, as in the app:
- Terms are joined with `&&` (all), `||` (any) and `!` (not).
- `key:value` matches the whole value. A bare word matches the start of any field. `*` is a wildcard; values are regexes and case-insensitive.
- Keys: `board nand model serial testbed bay slot status user capacity_gb pcie_gen dies nand_iface channels controller dram plp suffix location`.
- `status` is one of `idle`, `unassigned`, `held`, `denied`. `user` is the reservation owner.
- `ras:<label>` matches a RAS launchpad label (prefix match). The label comes from the slot's partitioned launchpad if there is one, otherwise from `lp-<testbed>`. Example: `fw-mercury03` gets `shared_testbed` via `lp-fw-mercury03-node1`.

Examples: `ras:shared_testbed && board:usher`, `board:usher && status:idle`, `user:jasyang`, `testbed:fw-quicksilver0*`.

Notes:
- Reads need no auth. Reservations and denies (POST/DELETE) are not wrapped; use the app UI.
- TLS verifies against the system CA. If verification fails, add `-k` before the subcommand.
- Output columns: testbed, slot (bay label), serial, model, board, fw, availability, reservation user, jira ticket.
