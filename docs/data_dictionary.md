# Source data dictionary

Generated paths are relative to `data/source` by default. The same input layout
is available under `tests/fixtures/demo` for the fixed fixture. CSV files use UTF-8,
a header row, and comma delimiters. Source identifiers are case-sensitive.

## `usage/usage_YYYY-MM-DD.csv`

The intended grain is one usage event per row, keyed by `usage_event_id`. Fault
injection can produce an exact repeat of an event. File dates correspond to the
assigned local day in UTC+07:00, including when an injected timestamp is invalid.

| Field | Source representation | Contract |
|---|---|---|
| `usage_event_id` | Text | Required business key, e.g. `EVT000001` |
| `customer_id` | Text | Required reference to `customers.csv` |
| `network_area_id` | Text | Required reference to an `areas.json` `area_id` |
| `event_time` | ISO 8601 text | Required timestamp with an explicit offset |
| `usage_amount` | Decimal text | Required finite, nonnegative value |
| `usage_unit` | Text | Required, one of `MB`, `GB`, `MiB`, `GiB` |

The future transform will canonicalize to whole signed BIGINT bytes and reject
values outside that contract. Multipliers are 1,000,000 for MB, 1,000,000,000 for
GB, 1,048,576 for MiB, and 1,073,741,824 for GiB. Reports will display GiB.

## Master sources

| File | Grain and key | Other fields |
|---|---|---|
| `customers.csv` | One customer per `customer_id` | `plan_id` references a plan, `signup_date` is ISO date text, `status` is `ACTIVE` or `INACTIVE` |
| `plans.csv` | One plan per `plan_id` | `plan_name` is text, `quota_gib` is nonnegative decimal text and may be absent according to the source contract |
| `areas.json` | One area per `area_id` in the top-level `areas` array | `area_name` is text, `network_type` is `4G` or `5G` |

## `manifest.json`

The generated manifest records `generated_at_utc`, the seed and configuration,
`usage_row_count` including duplicate rows, and counts of each injected anomaly.
`files` maps each source-relative path to its `row_count` and `sha256`. CSV row
counts exclude headers. For `areas.json` the count is the length of `areas`.
This describes source generation. The Extract milestone will record its own
raw snapshot and input identity.
