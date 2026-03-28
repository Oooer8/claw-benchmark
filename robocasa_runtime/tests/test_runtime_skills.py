from robocasa_runtime.runtime_skills import get_runtime_skill, list_runtime_skills


def test_runtime_skill_names_are_unique():
    payload = list_runtime_skills()
    names = [skill["name"] for skill in payload["skills"]]
    assert len(names) == len(set(names))


def test_recommended_skill_sets_reference_known_skills():
    payload = list_runtime_skills()
    known_names = {skill["name"] for skill in payload["skills"]}
    for skill_set in payload["recommended_skill_sets"].values():
        assert set(skill_set).issubset(known_names)


def test_lifecycle_contract_exposes_new_phases():
    payload = list_runtime_skills()
    lifecycle_phases = payload["lifecycle_contract"]["lifecycle_phases"]
    assert lifecycle_phases["idle"]
    assert lifecycle_phases["episode_active"]
    assert lifecycle_phases["episode_done"]
    assert lifecycle_phases["episode_done_pending_auto_reset"]


def test_observables_skill_is_exposed():
    skill = get_runtime_skill("inspect_runtime_observables")
    assert skill is not None
    assert skill["category"] == "perception"
    assert "current_observation_keys" in skill["output_signals"]


def test_viewer_skill_reports_runtime_handle_signals():
    skill = get_runtime_skill("control_runtime_viewer")
    assert skill is not None
    assert skill["category"] == "debug"
    assert "viewer_initialized" in skill["output_signals"]
    assert "viewer_handle_created" in skill["output_signals"]
    assert "viewer_active" in skill["output_signals"]
