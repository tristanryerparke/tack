"""Fixtures for tests that launch a disposable Rhino instance."""

import json
import os
import shutil
import signal
import subprocess
from pathlib import Path

import pytest

BLANK_FILE = Path(__file__).with_name("blank_file.3dm")
TEST_RHINO_ROOT = Path(
    os.environ.get(
        "TACK_TEST_RHINO_ROOT",
        Path.home() / ".local/share/run-in-rhino/rhino8-test",
    )
).expanduser()
TEST_RHINO_EXECUTABLE = TEST_RHINO_ROOT / "bin/rhinoceros-test"
TEST_RHINO_MONITOR = (
    TEST_RHINO_ROOT
    / "Rhino 8 Test.app/Contents/Frameworks/RhinoMonitor.app/Contents/MacOS/RhinoMonitor"
)
TEST_RHINO_TMPDIR = TEST_RHINO_ROOT / "tmp"


def _test_monitor_process_ids(rhino_process_id):
    result = subprocess.run(
        ["ps", "-axo", "pid=,command="],
        check=True,
        capture_output=True,
        text=True,
    )
    process_ids = []
    expected_prefix = f"{TEST_RHINO_MONITOR} "
    expected_parent = f" -ppid {rhino_process_id} "
    for line in result.stdout.splitlines():
        pid_text, separator, command = line.strip().partition(" ")
        if (
            separator
            and command.startswith(expected_prefix)
            and expected_parent in f" {command} "
        ):
            process_ids.append(int(pid_text))
    return process_ids


def _stop_test_rhino(instance):
    monitor_process_ids = _test_monitor_process_ids(instance.process.pid)
    pipe_path = Path(instance.pipe_path)
    instance.stop()
    pipe_path.unlink(missing_ok=True)
    for process_id in monitor_process_ids:
        try:
            os.kill(process_id, signal.SIGTERM)
        except ProcessLookupError:
            pass


def _launch_test_rhino(source):
    from run_in_rhino.app_control.instance import launch_rhino

    if not TEST_RHINO_EXECUTABLE.is_file():
        raise FileNotFoundError(
            f"Isolated Rhino test executable not found: {TEST_RHINO_EXECUTABLE}"
        )

    TEST_RHINO_TMPDIR.mkdir(parents=True, exist_ok=True)
    previous_tmpdir = os.environ.get("TMPDIR")
    os.environ["TMPDIR"] = str(TEST_RHINO_TMPDIR)
    try:
        return launch_rhino(
            source,
            executable=TEST_RHINO_EXECUTABLE,
            disposable=True,
        )
    finally:
        if previous_tmpdir is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = previous_tmpdir


@pytest.fixture(scope="session")
def _rhino_instance_for_document():
    from run_in_rhino.orchestration import run_rhino_python_til_done

    current = {"source": None, "instance": None}

    def run_script(instance, script):
        reason, data = run_rhino_python_til_done(
            script=script,
            pipe_path=instance.pipe_path,
        )
        assert reason == "done"
        return data

    def open_document(instance, source):
        destination = instance.document_path.parent / source.name
        shutil.copy2(source, destination)
        run_script(
            instance,
            """import rhinoscriptsyntax as rs
from run_in_rhino.rhino_env.client import SocketConnection
from run_in_rhino.rhino_env.parasite import OutputParasite

target = {!r}
connection = SocketConnection()
with OutputParasite(connection, done_msg=True):
    assert rs.Command("_-Save _Enter", echo=False)
    assert rs.Command('_-Open "{{}}" _Enter'.format(target), echo=False)
""".format(str(destination)),
        )
        data = run_script(
            instance,
            """import json
import Rhino
from run_in_rhino.rhino_env.client import SocketConnection
from run_in_rhino.rhino_env.parasite import OutputParasite

connection = SocketConnection()
with OutputParasite(connection, done_msg=True):
    connection.send_data(json.dumps({"document_path": Rhino.RhinoDoc.ActiveDoc.Path}))
""",
        )
        assert len(data) == 1
        assert Path(json.loads(data[0])["document_path"]).resolve() == destination
        instance.document_path = destination

    def instance_for(source):
        source = Path(source).resolve()
        instance = current["instance"]
        if (
            current["source"] == source
            and instance is not None
            and instance.process.poll() is None
        ):
            return instance
        if instance is None or instance.process.poll() is not None:
            instance = _launch_test_rhino(source)
            run_script(
                instance,
                """# r: websocket-client
from run_in_rhino.rhino_env.client import SocketConnection
SocketConnection().send_done()
""",
            )
        else:
            open_document(instance, source)

        current["source"] = source
        current["instance"] = instance
        return instance

    yield instance_for

    if current["instance"] is not None:
        _stop_test_rhino(current["instance"])


@pytest.fixture
def rhino_instance(_rhino_instance_for_document):
    return _rhino_instance_for_document(BLANK_FILE)
