"""LineState와 상태 전이 (docs/spec/02-server-core.md 3·4절, 10-verification.md 3.1절)."""

from __future__ import annotations

import pytest

from factory_simulator.config import load_config
from factory_simulator.state import InFlight, LineState


@pytest.fixture
def config():
    return load_config({})


@pytest.fixture
def state(config):
    return LineState(config)


class Recorder:
    def __init__(self) -> None:
        self.calls: list[frozenset[str]] = []

    def __call__(self, changed: frozenset[str]) -> None:
        self.calls.append(changed)


def add_item(state: LineState, product_id: str, spawn_line_time: float = 0.0) -> None:
    with state.transaction():
        state.in_flight[product_id] = InFlight(
            product_id=product_id,
            spawn_line_time=spawn_line_time,
            spawned_at="2026-09-25T00:00:00.000Z",
            fault_level=state.fault_level,
            severity=state.severity,
            defect_probability=state.defect_probability,
            defect=None,
            render_seed=1,
        )


def test_initial_values(config, state):
    assert state.conveyor == "RUNNING"
    assert state.fault_level == 0
    assert state.severity == 0.0
    assert state.defect_probability == pytest.approx(0.02)
    assert state.motor_rpm == config.motor.rpm
    assert state.renderer_session is None
    assert state.renderer_visible is False
    assert state.production_active is False
    assert (state.line_time, state.next_spawn_at, state.product_seq) == (0.0, 0.0, 0)
    assert state.in_flight == {}
    assert state.counters_view() == {"spawned": 0, "created": 0, "expired": 0, "in_flight": 0}
    assert state.recent_products == []
    assert state.last_command is None
    assert state.mqtt_connected is False


def test_initial_values_from_config(tmp_path):
    overlay = tmp_path / "o.yaml"
    overlay.write_text("line:\n  initial_conveyor: STOPPED\n  initial_fault_level: 8\n", encoding="utf-8")
    state = LineState(load_config({"FSIM_CONFIG": str(overlay)}), product_seq=7)
    assert state.conveyor == "STOPPED"
    assert state.motor_rpm == 0.0
    assert state.fault_level == 8
    assert state.severity == pytest.approx(0.7482, abs=5e-5)
    assert state.defect_probability == pytest.approx(0.3447, abs=5e-5)
    assert state.product_seq == 7


def test_production_active_derivation(state):
    # RUNNING, 렌더러 있음, visible 셋이 모두 참일 때만 활성
    assert state.production_active is False
    state.renderer_connect("a")
    assert state.production_active is False
    state.set_visibility("a", True)
    assert state.production_active is True
    state.apply_command("STOP")
    assert state.production_active is False
    assert state.motor_rpm == 0.0
    state.apply_command("START")
    assert state.production_active is True
    state.set_visibility("a", False)
    assert state.production_active is False
    state.set_visibility("a", True)
    state.renderer_disconnect("a")
    assert state.production_active is False
    assert state.renderer_visible is False


def test_renderer_connect_clears_in_flight(state):
    state.renderer_connect("a")
    state.set_visibility("a", True)
    with state.transaction():
        state.line_time = 42.0
    add_item(state, "P-00000001")
    add_item(state, "P-00000002")
    changed = state.renderer_connect("b")
    assert state.renderer_session == "b"
    assert state.renderer_visible is False
    assert state.in_flight == {}
    assert state.next_spawn_at == 42.0
    # 비운 제품은 만료로 세지 않는다(04 5절)
    assert state.counters.expired == 0
    assert state.counters.created == 0
    assert {"renderer_session", "renderer_visible", "production_active", "in_flight", "next_spawn_at"} <= changed


def test_late_disconnect_keeps_new_renderer(state):
    state.renderer_connect("old")
    state.renderer_connect("new")
    state.set_visibility("new", True)
    add_item(state, "P-00000001")
    changed = state.renderer_disconnect("old")
    assert changed == frozenset()
    assert state.renderer_session == "new"
    assert state.renderer_visible is True
    assert state.production_active is True
    assert list(state.in_flight) == ["P-00000001"]


def test_disconnect_current_renderer_clears(state):
    state.renderer_connect("a")
    state.set_visibility("a", True)
    add_item(state, "P-00000001")
    changed = state.renderer_disconnect("a")
    assert state.renderer_session is None
    assert state.renderer_visible is False
    assert state.in_flight == {}
    assert state.counters.expired == 0
    assert {"renderer_session", "renderer_visible", "production_active", "in_flight"} <= changed


def test_visibility_from_other_session_ignored(state):
    state.renderer_connect("old")
    state.renderer_connect("new")
    assert state.set_visibility("old", True) == frozenset()
    assert state.renderer_visible is False
    assert state.set_visibility("unknown", True) == frozenset()
    assert state.renderer_visible is False
    assert state.set_visibility("new", True) == frozenset({"renderer_visible", "production_active"})


@pytest.mark.parametrize("value", [-1, 11, 2.5, 5.0, "5", None, True])
def test_fault_level_validation(state, value):
    with pytest.raises(ValueError):
        state.set_fault_level(value)
    assert state.fault_level == 0


def test_fault_level_updates_derived(state):
    rec = Recorder()
    state.add_listener(rec)
    changed = state.set_fault_level(8)
    assert changed == frozenset({"fault_level", "severity", "defect_probability"})
    assert rec.calls == [changed]
    assert state.severity == pytest.approx(0.7482, abs=5e-5)
    assert state.defect_probability == pytest.approx(0.3447, abs=5e-5)
    # 같은 값이면 변화 없음, 알림 없음
    assert state.set_fault_level(8) == frozenset()
    assert len(rec.calls) == 1
    state.set_fault_level(10)
    assert (state.severity, state.defect_probability) == (1.0, pytest.approx(0.60))
    state.set_fault_level(0)
    assert (state.severity, state.defect_probability) == (0.0, pytest.approx(0.02))


def test_apply_command_results(state):
    meta = {"command_id": "c1", "source": "mqtt", "received_at": "2026-09-25T05:21:00.015Z", "reason": "INTERLOCK"}
    changed = state.apply_command("STOP", meta)
    assert state.conveyor == "STOPPED"
    assert state.motor_rpm == 0.0
    assert state.last_command == {
        "command": "STOP",
        "command_id": "c1",
        "source": "mqtt",
        "received_at": "2026-09-25T05:21:00.015Z",
        "result": "APPLIED",
        "reason": "INTERLOCK",
        "error": None,
    }
    assert {"conveyor", "motor_rpm", "last_command"} <= changed
    # 같은 명령 반복 → NO_CHANGE. conveyor는 그대로지만 last_command는 바뀐다
    changed = state.apply_command("STOP", {**meta, "command_id": "c2"})
    assert state.last_command["result"] == "NO_CHANGE"
    assert state.last_command["command_id"] == "c2"
    assert changed == frozenset({"last_command"})
    state.apply_command("START", {**meta, "command_id": "c3"})
    assert state.conveyor == "RUNNING"
    assert state.last_command["result"] == "APPLIED"
    assert state.motor_rpm == 1800.0
    state.apply_command("START", {**meta, "command_id": "c4"})
    assert state.last_command["result"] == "NO_CHANGE"


def test_apply_command_rejects_unknown(state):
    with pytest.raises(ValueError):
        state.apply_command("PAUSE")
    assert state.last_command is None


def test_record_command_rejection(state):
    rejected = {
        "command": None,
        "command_id": None,
        "source": "mqtt",
        "received_at": "2026-09-25T05:21:00.015Z",
        "result": "REJECTED",
        "reason": None,
        "error": "retained_ignored",
    }
    assert state.record_command(rejected) == frozenset({"last_command"})
    assert state.last_command == rejected
    assert state.conveyor == "RUNNING"


def test_listener_receives_changed_fields(state):
    rec = Recorder()
    state.add_listener(rec)
    state.renderer_connect("a")
    state.set_visibility("a", True)
    state.apply_command("STOP", {"source": "local"})
    state.set_mqtt_connected(True)
    assert rec.calls[0] == frozenset({"renderer_session"})
    assert rec.calls[1] == frozenset({"renderer_visible", "production_active"})
    assert rec.calls[2] == frozenset({"conveyor", "motor_rpm", "production_active", "last_command"})
    assert rec.calls[3] == frozenset({"mqtt_connected"})
    state.remove_listener(rec)
    state.set_mqtt_connected(False)
    assert len(rec.calls) == 4


def test_nested_transaction_notifies_once(state):
    rec = Recorder()
    state.add_listener(rec)
    with state.transaction() as changed:
        state.set_fault_level(3)
        state.apply_command("STOP")
        with state.transaction():
            state.line_time = 1.0
        assert rec.calls == []
    assert len(rec.calls) == 1
    assert rec.calls[0] == changed
    assert {"fault_level", "severity", "conveyor", "last_command", "line_time"} <= changed


def test_listener_exception_does_not_break_state(state):
    def broken(changed: frozenset[str]) -> None:
        raise RuntimeError("boom")

    rec = Recorder()
    state.add_listener(broken)
    state.add_listener(rec)
    state.set_fault_level(5)
    assert state.fault_level == 5
    assert rec.calls == [frozenset({"fault_level", "severity", "defect_probability"})]
