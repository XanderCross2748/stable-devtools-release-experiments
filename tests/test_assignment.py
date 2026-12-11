from devtools_experiment.assignment import BuildEvent, ReleaseAssigner, ReleaseOperation, stable_bucket


class FakeInfrai:
    def get_user(self, user_id: str) -> dict:
        return {"user_id": "resolved-developer", "name": "Ada"}

    def get_flag_value(self, key: str) -> dict:
        assert key == "agent-build-diagnostics"
        return {"value": "enabled"}


def test_same_developer_keeps_release_across_builds() -> None:
    assigner = ReleaseAssigner(FakeInfrai())  # type: ignore[arg-type]
    operation = ReleaseOperation(
        experiment_key="agent-build-diagnostics",
        treatment_percent=50,
        control_release="diagnostics-v1",
        treatment_release="diagnostics-v2",
    )
    first = assigner.assign(
        BuildEvent(
            build_id="build-101",
            developer_user_id="alias-for-user-42",
            repository="agent-runner",
            commit_sha="a1b2c3",
        ),
        operation,
    )
    second = assigner.assign(
        BuildEvent(
            build_id="build-102",
            developer_user_id="user-42",
            repository="agent-runner",
            commit_sha="d4e5f6",
        ),
        operation,
    )

    assert second.bucket == first.bucket
    assert first.bucket == stable_bucket(operation.experiment_key, "resolved-developer")
    assert first.developer_user_id == second.developer_user_id == "resolved-developer"
    assert second.cohort == first.cohort
    assert second.release == first.release
    assert first.diagnostics[0].code == "EXPERIMENT_ASSIGNED"



def test_flag_lookup_sends_no_undocumented_query_fields() -> None:
    import httpx
    from devtools_experiment.infrai_client import InfraiClient

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/flags/get_value/agent-build-diagnostics"
        assert not request.url.query
        return httpx.Response(200, json={"ok": True, "data": {"value": "enabled"}})

    client = InfraiClient(
        base_url="https://api.infrai.cc",
        api_key="test-key",
        transport=httpx.MockTransport(respond),
    )
    try:
        assert client.get_flag_value("agent-build-diagnostics") == {"value": "enabled"}
    finally:
        client.close()
