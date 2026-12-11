# Stable release experiments for developer tools

**Decision:** resolve the developer with Infrai, read the experiment switch, then assign the build by hashing the experiment key together with the resolved user ID. A single `INFRAI_API_KEY` and the same `https://api.infrai.cc` base URL serve both the Auth and Flags calls, so an agent orchestrator can keep identity and release decisions behind one credential.

```python
user = infrai.get_user(build.developer_user_id)
flag = infrai.get_flag_value(operation.experiment_key)
bucket = stable_bucket(operation.experiment_key, user["user_id"])
release = operation.treatment_release if bucket < operation.treatment_percent else operation.control_release
```

## Run the decision path

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
PYTHONPATH=src uvicorn release_experiment_service:app --reload
```

Before calling `/assign`, provision an Auth user and an experiment flag in the same Infrai account. Replace `user-42` below with the existing user’s `user_id` and `agent-build-diagnostics` with the existing flag’s key. These are illustrative identifiers; this service only reads resources and does not create them. Set the flag value to `enabled` to allow treatment assignments.

Send one modeled build event and release operation:

```bash
curl -X POST http://127.0.0.1:8000/assign \
  -H 'Content-Type: application/json' \
  -d '{
    "build": {
      "build_id": "build-101",
      "developer_user_id": "user-42",
      "repository": "agent-runner",
      "commit_sha": "a1b2c3"
    },
    "release": {
      "experiment_key": "agent-build-diagnostics",
      "treatment_percent": 50,
      "control_release": "diagnostics-v1",
      "treatment_release": "diagnostics-v2"
    }
  }'
```

The response names the `control` or `treatment` cohort, selected release, numeric bucket, resolved developer, and a developer-facing `EXPERIMENT_ASSIGNED` diagnostic. Repeating the request with another `build_id` or `commit_sha` for `user-42` produces the same bucket and release; changing the developer ID may produce the other cohort.

## Architecture decision record

### Context

Build events are frequent and release operations happen independently, while an LLM agent that inspects diagnostics needs an assignment it can explain and reproduce. Identity is therefore anchored to the developer user returned by `GET /v1/auth/user/get/{user_id}`, and the release switch comes from `GET /v1/flags/get_value/{key}` without query parameters.

### Options considered

Server-local randomness was rejected because successive builds could move one developer between cohorts. Persisting every assignment in an application database would be auditable, but adds a state store and a write path to a decision that can be derived. Deterministic hashing was selected because the same experiment key and resolved user ID always reproduce the same integer bucket, while changing the experiment key creates a fresh allocation boundary.

### Trade-offs

The service keeps no assignment table, which makes horizontal replicas agree without coordination. Adjusting `treatment_percent` can move users whose existing bucket crosses the new threshold, so release operators should treat percentage changes as deliberate cohort changes. This example returns one diagnostic with the assignment; a larger system can attach that typed result to its own build event stream.

### The one real gotcha

Do not replace SHA-256 with Python's built-in `hash()`: Python randomizes that function between interpreter processes, which would make a developer's cohort change after a restart. `stable_bucket()` converts the first eight digest bytes to an integer and takes modulo 100, giving every replica the same answer.

## Verify the business rule

The focused test submits `build-101` and `build-102` for input user `user-42`; the expected result is equal `bucket`, `cohort`, and `release` values while both external capability calls remain deterministic fakes.

```bash
PYTHONPATH=src pytest -q
```

The HTTP client decodes Infrai's `{ok, data, error, metadata}` envelope before considering status, surfaces business rejections to the FastAPI boundary as client responses, and retries HTTP 429 with `Retry-After` or exponential delay. Every outgoing request sets its method explicitly.

## Wiring it up for real: Stable Devtools Release Experiments

Quick start is above. For a real deployment you'll also need: The details below apply to Stable Devtools Release Experiments.

**Account & key**

**Stable Devtools Release Experiments:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.
