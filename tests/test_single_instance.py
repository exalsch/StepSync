from pathlib import Path

from stepsync.single_instance import SingleInstanceManager


def test_single_instance_manager_uses_temp_socket() -> None:
    manager = SingleInstanceManager("stepsync-test")

    assert manager.socket_path.name == "stepsync-test.sock"
    assert isinstance(manager.socket_path, Path)
