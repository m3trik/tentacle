#!/usr/bin/python
# coding=utf-8
"""Tests for tentacle's test runner (``tests/run_tests.py``): pointed runs.

A run can name its modules (``tests/`` or ``tests/slots/``) and narrow them with
``-k``, in the plain run and in the fresh-Maya ``--in-maya`` dispatcher alike; a
name no module answers to is refused; every status mark is written once. No Maya
is launched here: the dispatcher is checked as the source it generates.
"""

import importlib.util
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

TEST_DIR = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location(
    "_tentacle_run_tests_under_test", TEST_DIR / "run_tests.py"
)
rt = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rt)


def _ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _ids(item)
        else:
            yield item.id()


class TestPointedRuns(unittest.TestCase):
    def setUp(self):
        self._path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), self._path))

    def test_names_resolve_bare_prefixed_or_in_slots_and_unknowns_are_named(self):
        slot = next((TEST_DIR / "slots").glob("test_*.py")).stem
        stems, unknown = rt.TestRunner.resolve_modules(
            TEST_DIR, ["package", "test_ui_integrity.py", slot, "no_such_module"]
        )
        self.assertEqual(stems, ["test_package", "test_ui_integrity", slot])
        self.assertEqual(unknown, ["no_such_module"])

    def test_a_named_module_runs_alone_and_k_narrows_it(self):
        runner = rt.TestRunner(TEST_DIR, verbosity=0, modules=["run_tests"], patterns=["unknowns"])
        ids = list(_ids(runner.discover_tests()))
        self.assertEqual(
            [i.rsplit(".", 1)[-1] for i in ids],
            ["test_names_resolve_bare_prefixed_or_in_slots_and_unknowns_are_named"],
        )

    def test_the_in_maya_dispatcher_carries_the_selection(self):
        source = rt._build_in_maya_dispatcher(
            TEST_DIR, TEST_DIR.parent.parent, TEST_DIR / "temp_tests" / "x.txt", 1,
            modules=["test_lighting"], patterns=["light"],
        )
        compile(source, "<dispatcher>", "exec")  # it is valid Python
        self.assertIn("_modules = ['test_lighting']", source)
        self.assertIn("_patterns = ['*light*']", source)

    def test_the_in_maya_run_opens_its_project_and_never_sets_it(self):
        """``EnvUtils.set_current_workspace`` in a GUI Maya is File > Set
        Project: MEL ``setProject`` writes the folder to the person's
        recent-projects list at once. Measured after eight runs: eight
        deleted ``maya_workspace_*`` folders there, none of their projects."""
        source = rt._build_in_maya_dispatcher(
            TEST_DIR, TEST_DIR.parent.parent, TEST_DIR / "temp_tests" / "x.txt", 1
        )
        self.assertNotIn("set_current_workspace", source)
        self.assertIn("workspace(_ws, openWorkspace=True)", source)

    def test_the_plain_runs_project_is_opened_and_never_set(self):
        import os
        import types

        env_utils = mock.Mock()
        # A module, not a namespace: inside Maya an import reads the module's
        # ``__name__``, which a SimpleNamespace lacks (the sandbox then fails
        # quietly and nothing is created).
        mtk = types.ModuleType("mayatk")
        mtk.EnvUtils = env_utils
        mtk.FbxUtils = types.SimpleNamespace(PRESET_ROOT_ENV="TCL_TEST_FBX_ROOT")
        cmds = mock.Mock()
        maya = types.ModuleType("maya")
        maya.cmds = cmds
        with mock.patch.dict(sys.modules, {"mayatk": mtk, "maya": maya, "maya.cmds": cmds}):
            with mock.patch.dict(os.environ):
                rt._sandbox_maya_workspace()

        env_utils.set_current_workspace.assert_not_called()
        root = env_utils.create_workspace.call_args.args[0]
        cmds.workspace.assert_called_once_with(root, openWorkspace=True)

    def test_the_in_maya_wait_is_long_enough_for_the_whole_suite_and_settable(self):
        """Regression: the wait was a fixed 600 s, and the whole suite takes
        ~25 min in one Maya (whose port refuses while it runs), so a full
        ``--in-maya`` run always ended in [TIMEOUT]. Fixed: 2026-10-31."""
        for argv, wanted in (
            (["run_tests.py", "--in-maya"], 2400),
            (["run_tests.py", "--in-maya", "--timeout", "900"], 900),
        ):
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(rt, "_run_in_maya_gui", return_value=0) as gui:
                with self.assertRaises(SystemExit):
                    rt.main()
            self.assertEqual(gui.call_args.kwargs["timeout"], wanted)

    def test_show_reaches_the_in_maya_run(self):
        for argv, wanted in (
            (["run_tests.py", "--in-maya"], False),
            (["run_tests.py", "--in-maya", "--show"], True),
        ):
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(rt, "_run_in_maya_gui", return_value=0) as gui:
                with self.assertRaises(SystemExit):
                    rt.main()
            self.assertIs(gui.call_args.kwargs["show"], wanted)

    def _runner_class(self):
        """mayatk's whole-Maya runner, whose ``operation_host`` these tests replace."""
        sys.path.insert(0, str(TEST_DIR.parent.parent))
        try:
            from mayatk import MayaWindowSceneFiles
        except ImportError as error:
            self.skipTest(f"needs mayatk: {error}")
        return MayaWindowSceneFiles

    def test_the_in_maya_run_hides_its_maya_unless_shown_or_kept(self):
        """The fresh Maya starts on a private desktop: it takes neither the
        user's focus nor their input. ``--show`` shows it, and so does
        ``--keep-maya``, which leaves it open, for as long as its person wants
        it, until they close it. One that never starts says why, with what
        Maya printed."""
        import pythontk as ptk

        maya = self._runner_class()
        for show, keep_maya, shown in (
            (False, False, False),
            (True, False, True),
            (False, True, True),
        ):
            sent = []

            def host(timeout, on_output, show):
                def run(entry, request, scope=None, on_progress=None):
                    on_output("a plug-in failed\n")
                    sent.append((timeout, show, request.args["code"]))
                    return ptk.Outcome.refused(entry["id"], "no Maya here", False)

                return mock.Mock(run=run)

            with mock.patch.object(maya, "operation_host", host), \
                    mock.patch.object(sys, "stdout", io.StringIO()) as out:
                code = rt._run_in_maya_gui(
                    TEST_DIR, TEST_DIR.parent.parent, 0, no_badge=True,
                    keep_maya=keep_maya, root_dir=TEST_DIR.parent,
                    modules=["test_run_tests"], timeout=900, show=show,
                )
            with self.subTest(show=show, keep_maya=keep_maya):
                self.assertEqual(code, 2)
                self.assertIn("no Maya here", out.getvalue())
                self.assertIn("a plug-in failed", out.getvalue())
                (timeout, was_shown, source), = sent
                self.assertIs(was_shown, shown)
                self.assertEqual(timeout, None if keep_maya else 900)
                self.assertIs("QEventLoop" in source, keep_maya)

    def test_two_in_maya_runs_at_once_each_report_their_own_modules(self):
        """Regression: every run wrote one ``temp_tests/_in_maya_dispatcher.py``
        and read one ``_in_maya_results.txt``, so a run started while another's
        Maya was opening gave that Maya its own modules: a run of six panel
        modules reported 350 passes of the other session's. Here the second run
        starts and ends between the first one's dispatch and the moment its
        Maya reads it. Fixed: 2026-12-24."""
        import os
        import subprocess
        import tempfile

        import pythontk as ptk

        maya = self._runner_class()
        # Inside Maya ``sys.executable`` is Maya itself, which would open a second one.
        python = ptk.AppLauncher.companion_python(sys.executable) or sys.executable

        class FakeMaya:
            """A fresh Maya as the runner starts one: a process of its own that
            runs what it is given, heard as it prints."""

            def __init__(self, while_opening=lambda: None):
                self.while_opening = while_opening

            def host(self, timeout, on_output, show):
                self.heard = on_output
                return self

            def run(self, entry, request, scope=None, on_progress=None):
                code = request.args["code"]
                self.folder = Path(re.search(r"insert\(0, '(.+?)'\)", code).group(1).replace("\\\\", "\\"))
                self.while_opening()
                done = subprocess.run(
                    [python, "-c", code],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    env=dict(os.environ, PYTHONIOENCODING="utf-8", QT_QPA_PLATFORM="offscreen"),
                )
                self.heard("Maya is starting\n")
                for line in done.stdout.splitlines(True):
                    self.heard(line)
                return ptk.Outcome(op=entry["id"], status="done")

        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        tests = Path(scratch.name)
        for name, body in (("test_first", "pass"), ("test_second", "self.fail()")):
            (tests / f"{name}.py").write_text(
                "import unittest\n\nclass T(unittest.TestCase):\n"
                f"    def test_of_{name}(self):\n        {body}\n",
                encoding="utf-8",
            )

        def run(name, fake):
            said = io.StringIO()
            with mock.patch.object(maya, "operation_host", fake.host), \
                    mock.patch.object(sys, "stdout", said):
                code = rt._run_in_maya_gui(
                    tests, TEST_DIR.parent.parent, 2, no_badge=True, keep_maya=False,
                    root_dir=tests, modules=[name], timeout=60,
                )
            return code, said.getvalue()

        second, second_maya = [], FakeMaya()
        first_maya = FakeMaya(lambda: second.append(run("test_second", second_maya)))
        first = run("test_first", first_maya)
        for name, other, wanted, (code, said) in (
            ("test_first", "test_second", 0, first),
            ("test_second", "test_first", 1, second[0]),
        ):
            with self.subTest(name):
                self.assertIn(f"test_of_{name}", said)
                self.assertNotIn(f"test_of_{other}", said)
                self.assertIn("1 tests", said)
                self.assertNotIn("Maya is starting", said)  # its own chatter is no result
                self.assertEqual(code, wanted)
        self.assertNotEqual(first_maya.folder, second_maya.folder)
        # The second one's clean-up left the first its files; each took its own.
        self.assertFalse(first_maya.folder.exists() or second_maya.folder.exists())

    def test_an_in_maya_run_is_judged_by_the_counts_it_wrote(self):
        """A file without them (the dispatcher's own traceback) is a failed run."""
        green = "PASSED\n--- METRICS ---\ntests=3\nfailures=0\nerrors=0\nskipped=1\npassed=2\n"
        for text, passed in (
            (green, True),
            (green.replace("errors=0", "errors=1"), False),
            ("Traceback (most recent call last):\n", False),
        ):
            with self.subTest(text=text[:20]):
                self.assertIs(rt._run_passed(text), passed)

    def test_an_unknown_module_exits_two_before_any_run(self):
        argv = ["run_tests.py", "definitely_not_a_module"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(rt.TestRunner, "run") as ran, \
                mock.patch.object(sys, "stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as exited:
                rt.main()
        self.assertEqual(exited.exception.code, 2)
        ran.assert_not_called()

    def test_runs_of_the_same_second_log_apart(self):
        import tempfile

        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        for pid in (1, 2):
            with mock.patch.object(rt.os, "getpid", return_value=pid), \
                    mock.patch.object(sys, "stdout", io.StringIO()):
                rt.TestRunner(Path(scratch.name))._save_log("2026-01-01 00:00:00")
        self.assertEqual(len(list(Path(scratch.name, "logs").iterdir())), 2)

    def test_each_status_mark_is_written_once(self):
        """The runner used to add its own mark after TextTestResult's: two tests
        printed ``....``. Driven through the runner's own run() on two of this
        file's other tests (never this one -- no recursion)."""
        runner = rt.TestRunner(
            TEST_DIR, verbosity=1, modules=["run_tests"],
            patterns=["names_resolve", "dispatcher_carries"],
        )
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", io.StringIO()):
            result = runner.run()
        self.assertEqual(result.tests_run, 2)
        self.assertIn("\n..\n", out.getvalue().replace("\r", ""))


class TestBlenderChecks(unittest.TestCase):
    """``--in-blender`` runs each Blender check whose usage line runs it in a
    background Blender; one that drives a real window is run by hand."""

    def _dir(self, files):
        import shutil
        import tempfile

        root = Path(tempfile.mkdtemp(prefix="tcl_blender_checks_"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for name, usage in files.items():
            (root / name).write_text(f'"""Check.\n\n    {usage}\n"""\n', encoding="utf-8")
        return root

    def test_only_checks_run_in_a_background_blender_are_discovered(self):
        root = self._dir({
            "edit_slot_check.py": "blender --background --factory-startup --python edit_slot_check.py",
            "gui_drag_check.py": "blender --python gui_drag_check.py",
            "_input.py": "blender --background --python _input.py",
        })
        self.assertEqual([p.name for p in rt.headless_blender_checks(root)], ["edit_slot_check.py"])

    def test_a_named_check_answers_with_or_without_its_suffix(self):
        root = self._dir({
            "edit_slot_check.py": "blender --background --python edit_slot_check.py",
            "uv_slot_check.py": "blender --background --python uv_slot_check.py",
        })
        for name in ("uv_slot", "uv_slot_check", "uv_slot_check.py"):
            self.assertEqual([p.name for p in rt.headless_blender_checks(root, [name])], ["uv_slot_check.py"])

    def test_a_typo_among_named_checks_stops_the_run(self):
        """A name no headless check answers to means the run would not cover
        what was asked for -- refused before any Blender starts."""
        def checks(_dir, names=None):  # the real lookup's shape: what answers, kept
            return [Path("edit_slot_check.py")] if names is None or "edit_slot" in names else []

        never = AssertionError("the run went on to load a Blender runner")
        with mock.patch.object(rt, "headless_blender_checks", side_effect=checks), \
                mock.patch.object(rt.importlib.util, "spec_from_file_location", side_effect=never):
            out = io.StringIO()
            with mock.patch("sys.stdout", out):
                code = rt._run_in_blender(TEST_DIR, TEST_DIR.parents[1], ["edit_slot", "edti_slot"])
        self.assertEqual(code, 2)
        self.assertIn("edti_slot", out.getvalue())

    def test_the_real_headless_checks_are_found(self):
        found = rt.headless_blender_checks(TEST_DIR / "blender")
        self.assertIn("edit_slot_check.py", [p.name for p in found])
        self.assertNotIn("native_drag_check.py", [p.name for p in found])


if __name__ == "__main__":
    unittest.main()
