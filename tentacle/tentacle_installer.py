# !/usr/bin/python
# coding=utf-8
# tentacle: GPL-3.0-or-later, with an additional permission for mayatk and Maya.
# Terms: https://github.com/m3trik/tentacle (COPYING and COPYING.EXCEPTION)
"""Install, update or uninstall tentacle in a DCC -- one file, dropped in, no administrator rights.

Maya (2025+)
    Drag this file into the viewport. Maya imports it and calls :func:`onMayaDroppedPythonFile`:
    the first time it registers a user-owned Maya module
    (``<MAYA_APP_DIR>/<version>/modules/tentacle.mod`` -> ``<MAYA_APP_DIR>/<version>/tentacle/``),
    provisions ``tentacletk[maya]`` into that module's ``site`` folder and launches the menu;
    from then on the module's own ``scripts/userSetup.py`` calls it back at every start through
    ``scripts/tentacle_startup.py`` -- a copy of this file under its own name, so a re-drop
    always runs the file that was dropped and refreshes that copy. Dropped again, it offers
    **Update / Uninstall** (**Install**, after a first attempt that failed).

Blender (5.1+)
    *Edit > Preferences > Add-ons > Install from Disk*, pick this file, enable it. Blender copies
    it into its add-ons folder and calls :func:`register` on every start; the first one provisions
    ``tentacletk[blender]`` plus a Qt binding into Blender's per-user ``scripts/addons/modules``.
    The add-on's preferences carry **Update** and **Uninstall**. An older Blender is told which
    one tentacle needs, and nothing is installed into it.

Command line (deployment scripts, no UI)::

    "<mayapy>" tentacle_installer.py [install|update|uninstall]
    blender --background --python tentacle_installer.py -- [install|update|uninstall]

    (Under mayapy the verb is immediate. Under Blender ``install`` installs and enables the
    add-on; ``update`` / ``uninstall`` run after the enabled add-on has already imported
    tentacle, so they are recorded and applied by the next start -- one more
    ``blender --background`` run completes them. Do not add ``--factory-startup``: saving
    preferences from a factory session overwrites the user's. Exit code 0 = done or
    recorded, 1 = failed, an install that did not take included.)

Both hosts share one policy, :class:`TentacleInstaller`: everything lands in a per-user,
per-DCC-version directory the host already imports from at TAIL precedence -- Blender's
``addons/modules`` (``sys.path`` index 9, after the bundled site-packages at 7), the Maya module's
``site`` via the ``.mod``'s ``PYTHONPATH +:=`` (26-38, after site-packages at 7-19; measured) -- so
nothing installed can shadow what the host bundles and no elevation is ever needed. Provisioning
is resolver-aware (``pythontk.PackageManager.install_targeted``: pip plans against the host's own
site-packages and only the reported set is applied), bootstrapped by a single ``--no-deps``
install of pythontk, and runs on a worker thread with progress in the host UI.

**Update / uninstall apply now if nothing of ours is imported yet, otherwise at the next start.**
A running menu has compiled extensions mapped into the process (``PIL/_imaging.pyd``, PySide6's
DLLs) that Windows will not let pip replace or delete; both startup hooks run *before* anything
of ours is imported, so a request recorded in the manifest (``tentacle_installer.json`` beside the
packages: spec, pins applied, pending verb) completes there with nothing locked. Uninstall removes
exactly what the manifest records (Blender's ``addons/modules`` is shared with every other add-on's
dependencies) -- for Maya the whole module folder and its ``.mod``. A lock beside the manifest
(``tentacle_installer.lock``, kept alive by the holder's heartbeat) serializes provisioning across
processes -- two sessions starting on one pending update wait for each other instead of running two
pips into one directory -- and update / uninstall are refused while it is held.

**A target carried to another Python is repaired, once per interpreter.** Blender's *Load Previous
Settings* copies the whole previous user dir, so a 4.x (3.11) ``addons/modules`` arrives in 5.1
(3.13) with its manifest and a Pillow whose ``_imaging.cp311-win_amd64.pyd`` never imports there.
A recorded dist whose compiled modules were all built for another Python is pip-uninstalled and
provisioned fresh: at the first start on the new interpreter (the manifest's ``abi`` records the
one it was checked for) and by every Update.

Nothing happens at import: the API-registry generator, Maya's drop executor and Blender's add-on
loader all *import* this module before calling anything.
"""

import contextlib
import csv
import importlib
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
from importlib import metadata

# Blender's add-on contract -- module-scope ``bl_info`` + ``register`` / ``unregister``.
bl_info = {
    "name": "Tentacle Marking Menu",
    "author": "m3trik",
    "version": (1, 4, 0),
    "blender": (5, 1, 0),
    "location": "3D View > activation key (default Z); Preferences > Add-ons for update / uninstall",
    "description": "Installs tentacle on first start (no admin rights) and launches its marking menu.",
    "category": "Interface",
}


class TentacleInstaller:
    """Provision tentacle into the host's per-user import dir, launch it, update or remove it.

    Every public method is a classmethod: the class is the namespace for one process-wide
    install flow, and the only state it keeps is the worker thread of an in-progress
    provisioning (so a second trigger while one runs is a no-op) and the Blender UI classes it
    registered.
    """

    #: Distribution name; the host's engine rides in as the extra (``tentacletk[maya]``).
    DIST = "tentacletk"
    #: Engine package each extra brings -- checked, with ``tentacle``, to decide "installed".
    ENGINES = {"maya": "mayatk", "blender": "blendertk"}
    #: Blender ships no Qt; installed with the package on a FRESH install so tentacle's own
    #: on-demand Qt bootstrap finds a binding and no-ops. Never named on an update: with
    #: ``--upgrade`` that would pull a newer Qt nobody asked for. Must equal
    #: ``blendertk.QtBootstrap.QT_SPECS`` (drift-guarded by the test suite).
    QT_SPECS = ("PySide6", "qtpy")
    #: pip settings for a provisioning run: bounded waits -- pip's defaults stack to over a
    #: minute against a firewall that drops rather than refuses -- and no upgrade notice.
    #: Two retries ride out a proxy's dropped connection on one of the ~10 wheels a fresh
    #: install fetches, while a black-holed host still fails inside a minute.
    PIP_ENV = {
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_RETRIES": "2",
        "PIP_TIMEOUT": "15",
    }
    #: Maya module name (the ``.mod`` line and the folder under the version prefs dir).
    MAYA_MODULE = "tentacle"
    #: Module name of this file's copy in ``<module>/scripts`` -- what ``userSetup.py``
    #: imports at every start. Deliberately NOT the dropped file's name: Maya's drop
    #: executor is ``importlib.import_module(<file stem>)``, a cache hit once a module of
    #: that name is imported, so a copy named ``tentacle_installer`` made every re-drop
    #: run the OLD copy and the file actually dropped never ran (installer 1.1).
    MAYA_STARTUP = "tentacle_startup"
    #: What this installer put in the target dir, any pending verb, the last update.
    MANIFEST = "tentacle_installer.json"
    #: Held beside the manifest while a provisioning runs; another process waits on it.
    LOCK = "tentacle_installer.lock"
    #: The holder touches its lock this often (seconds), from a thread of its own, for as
    #: long as pip runs...
    LOCK_BEAT = 5.0
    #: ...so a lock untouched for this long has no live holder (a DCC killed mid-install).
    LOCK_STALE = 60.0
    #: The longest a second process waits for a live holder before giving up (seconds).
    LOCK_WAIT = 1800
    #: Seconds between polls of a lock another process holds.
    LOCK_POLL = 2.0
    #: How long a manifest read or write waits out a sharing violation (seconds): Windows
    #: answers a file an antivirus scan or a sync client holds for a moment with
    #: PermissionError. One that lasts longer is a folder this user cannot write.
    SHARE_WAIT = 2.0
    VERBS = ("install", "update", "uninstall")
    #: Seconds between worker polls while a GUI provisioning runs.
    POLL_INTERVAL = 0.5

    _worker = None
    _timer = None  # Maya: the QTimer polling the worker (kept alive here)
    _blender_ui = ()  # bpy classes registered by :meth:`register_blender_ui`
    _blender_addon = None  # the add-on module name Blender knows this file by

    # ------------------------------------------------------------------ host facts
    @staticmethod
    def host():
        """``"blender"`` / ``"maya"`` for the DCC this interpreter is embedded in, else None."""
        try:
            import bpy  # noqa: F401

            return "blender"
        except ImportError:
            pass
        try:
            import maya.cmds  # noqa: F401

            return "maya"
        except ImportError:
            return None

    @staticmethod
    def headless(host):
        """True with no UI to report into (``blender --background``, ``mayapy`` / ``maya -batch``)."""
        if host == "blender":
            import bpy

            return bool(bpy.app.background)
        if host == "maya":
            try:
                from maya import cmds

                return bool(cmds.about(batch=True))
            except Exception:
                return True
        return True

    @staticmethod
    def _unsupported(host):
        """Why tentacle cannot run in this *host*, or None.

        Blender enables an add-on whose ``bl_info`` names a later version than its own; only
        the add-on's entry in the preferences carries a warning.
        """
        if host != "blender":
            return None
        import bpy

        needed = bl_info["blender"]
        if bpy.app.version >= needed:
            return None
        return (
            f"Tentacle needs Blender {needed[0]}.{needed[1]} or later; "
            f"this is Blender {'.'.join(map(str, bpy.app.version))}."
        )

    @staticmethod
    def loaded():
        """True once our code is imported in this process -- its extension modules are then
        mapped and cannot be replaced or deleted on Windows, so verbs defer to the next start."""
        return "tentacle" in sys.modules

    @classmethod
    def specs(cls, host, fresh=True):
        """pip requirements for *host*: the package with its engine extra (+ Qt on a fresh Blender install)."""
        specs = [f"{cls.DIST}[{host}]"]
        if host == "blender" and fresh:
            specs.extend(cls.QT_SPECS)
        return specs

    @staticmethod
    def python_exe(host):
        """The host's own interpreter (``sys.executable`` is the DCC binary in a GUI session).

        Never the DCC binary itself: ``maya.exe -s -m pip ...`` / ``blender -s -m pip ...``
        starts another copy of the application, and the install worker waits on it. So
        ``sys.executable`` is the answer only when it IS an interpreter (mayapy, a bare
        python), and anything else found nowhere raises.
        """
        candidates = []
        if host == "blender":
            bindir = os.path.join(sys.prefix, "bin")
            candidates += [
                os.path.join(bindir, name)
                for name in ("python.exe", "python3.exe", "python", "python3")
            ]
            if os.path.isdir(bindir):  # mac / linux: python3.13 and friends
                candidates += [
                    os.path.join(bindir, name)
                    for name in sorted(os.listdir(bindir))
                    if name.startswith("python") and not name.endswith((".dll", ".zip"))
                ]
        elif host == "maya":
            name = "mayapy.exe" if os.name == "nt" else "mayapy"
            # Beside the binary on Windows / Linux. macOS keeps it apart
            # (Maya.app/Contents/bin/mayapy vs Contents/MacOS/Maya), where MAYA_LOCATION --
            # which Maya sets for itself -- is Maya.app/Contents.
            candidates.append(os.path.join(os.path.dirname(sys.executable), name))
            if os.environ.get("MAYA_LOCATION"):
                candidates.append(
                    os.path.join(os.environ["MAYA_LOCATION"], "bin", name)
                )
        for exe in candidates:
            if os.path.isfile(exe):
                return exe
        if os.path.basename(sys.executable).lower().startswith(("python", "mayapy")):
            return sys.executable
        raise RuntimeError(
            f"cannot find {host}'s Python interpreter to run pip with "
            f"(looked for {', '.join(candidates) or 'nothing'}; {sys.executable} is not one)"
        )

    @classmethod
    def maya_paths(cls, app_dir=None, version=None):
        """``(module_root, mod_file)`` for this Maya -- both under the per-version prefs dir.

        ``<app_dir>/<version>/modules`` is on Maya's default module path, so the ``.mod`` needs
        no environment setup; the module root beside it holds ``scripts/`` (this file + the
        ``userSetup.py`` that calls it) and ``site/`` (the packages). Deleting both uninstalls.
        """
        if app_dir is None or version is None:
            from maya import cmds

            app_dir = app_dir or cmds.internalVar(userAppDir=True)
            version = version or cmds.about(version=True)
        base = os.path.join(os.path.normpath(app_dir), str(version))
        return (
            os.path.join(base, cls.MAYA_MODULE),
            os.path.join(base, "modules", f"{cls.MAYA_MODULE}.mod"),
        )

    @classmethod
    def target_dir(cls, host):
        """Where the packages go: a per-user dir the host imports from at tail precedence."""
        if host == "blender":
            import bpy

            return os.path.normpath(
                bpy.utils.user_resource("SCRIPTS", path="addons/modules", create=True)
            )
        if host == "maya":
            return os.path.join(cls.maya_paths()[0], "site")
        raise RuntimeError("tentacle_installer: run this inside Maya or Blender.")

    # ------------------------------------------------------------------ state
    @staticmethod
    def _origin(name):
        """The file *name* would import from, or ``None`` when it backs no real file.

        The one probe both :meth:`_has` and the shadow reports go through. A bare folder
        of that name anywhere on the path (a repo checkout root, a stray ``tentacle/``
        next to a script) resolves as an empty namespace package -- a spec with no file
        behind it -- which would read as "installed" and skip the install.
        """
        importlib.invalidate_caches()
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            return None
        if spec is None or not (spec.has_location and spec.origin):
            return None
        return spec.origin

    @classmethod
    def _has(cls, name):
        """True when *name* resolves to a REAL package on the current ``sys.path``."""
        return cls._origin(name) is not None

    @classmethod
    def _outside_origins(cls, host, target):
        """``{name: origin}`` for our packages that import from OUTSIDE *target*.

        Nothing this installer removes can reach them, which is exactly what makes a
        removal look like it did nothing: the next start imports that copy and the menu
        is back. A dev checkout on ``PYTHONPATH`` and a plain ``pip install tentacletk``
        in the user site are both this.

        This never raises. It runs on the pending path, straight out of ``userSetup.py``
        / ``register()``, and now runs AFTER a removal that already succeeded -- a
        diagnostic that can propagate there would have the host report the add-on as
        broken over a message about the add-on. One guard here covers every caller.
        """
        # The separator matters: a bare prefix test also swallows a SIBLING of the
        # target (``<target>_old``), which is a copy the removal cannot reach.
        root = os.path.normcase(os.path.normpath(target)) + os.sep
        found = {}
        try:
            for name in ("tentacle", cls.ENGINES.get(host)):
                origin = cls._origin(name) if name else None
                if origin and not os.path.normcase(os.path.normpath(origin)).startswith(
                    root
                ):
                    found[name] = origin
        except Exception:  # noqa: BLE001 -- see above
            return {}
        return found

    @classmethod
    def is_installed(cls, host):
        """True when ``tentacle`` and the host's engine both resolve on ``sys.path``."""
        return all(cls._has(name) for name in ("tentacle", cls.ENGINES[host]))

    @staticmethod
    def _rmtree(path):
        """Remove a tree, or raise naming the first path that would not go.

        Addressed through :meth:`_long_path` on Windows -- a package tree under a
        per-version prefs dir reaches ``MAX_PATH`` -- and a silently half-removed module
        is worse than a message.
        """
        if not os.path.isdir(path):
            return
        target = TentacleInstaller._long_path(os.path.abspath(path))
        failed = []

        def on_error(_func, failed_path, _exc):
            failed.append(TentacleInstaller._short_path(str(failed_path)))

        if sys.version_info >= (
            3,
            12,
        ):  # onerror is deprecated there; onexc absent before
            shutil.rmtree(target, onexc=on_error)
        else:
            shutil.rmtree(target, onerror=on_error)
        if failed or os.path.isdir(path):
            first = failed[0] if failed else path
            raise RuntimeError(
                f"could not remove {first} - close the application and delete {path} by hand"
            )

    @staticmethod
    def _long_path(path):
        """Address *path* past ``MAX_PATH`` on Windows; unchanged elsewhere.

        A package tree under a per-version prefs dir reaches ``MAX_PATH`` (a
        260-character ``__pycache__`` entry survived an ``ignore_errors`` rmtree,
        measured), and a silently half-removed module is worse than a message.

        A UNC path takes ``\\\\?\\UNC\\<server>\\<share>``, NOT ``\\\\?\\<path>``:
        prefixing the plain form yields ``\\\\?\\\\\\<server>\\...``, which Windows
        rejects with WinError 123. A prefs dir on a network home (``MAYA_APP_DIR``,
        or a redirected Documents) is exactly that shape, so without this the
        uninstall could never succeed there -- and it failed claiming a file was
        locked, which was never true.
        """
        if os.name != "nt" or path.startswith("\\\\?\\"):
            return path
        if path.startswith("\\\\"):
            return "\\\\?\\UNC" + path[1:]
        return "\\\\?\\" + path

    @staticmethod
    def _short_path(path):
        """Inverse of :meth:`_long_path`, so a reported path stays readable.

        Longest prefix first: ``\\\\?\\`` is a prefix of ``\\\\?\\UNC``, and stripping
        it alone would report a UNC failure as ``UNC\\server\\share\\...``.
        """
        for prefix, restore in (("\\\\?\\UNC", "\\"), ("\\\\?\\", "")):
            if path.startswith(prefix):
                return restore + path[len(prefix) :]
        return path

    @staticmethod
    def _ensure_on_path(directory):
        """Append *directory* to ``sys.path`` (never insert: the host keeps precedence)."""
        wanted = os.path.normcase(os.path.normpath(directory))
        if wanted not in {os.path.normcase(os.path.normpath(p)) for p in sys.path if p}:
            sys.path.append(directory)

    # ------------------------------------------------------------------ install lock
    @classmethod
    def lock_path(cls, target):
        return os.path.join(target, cls.LOCK)

    @staticmethod
    def _worker_alive():
        """True while a provisioning worker runs in THIS process -- any module instance.

        Keyed on the thread's name rather than :attr:`_worker`: after a re-drop the
        dropped file and the startup copy are two module objects with two ``_worker``
        slots, and the thread list is the only thing they share.
        """
        return any(
            t.name == "tentacle-installer" and t.is_alive()
            for t in threading.enumerate()
        )

    @classmethod
    def _lock_held(cls, target):
        """True while *target*'s lock is kept alive by its holder's heartbeat.

        Liveness is the file's mtime and nothing else: the holder touches it every
        :attr:`LOCK_BEAT` seconds from a thread of its own for as long as pip runs, so a
        lock :attr:`LOCK_STALE` seconds untouched belongs to a process that is gone. No
        PIDs -- Windows recycles them fast enough that a dead holder's number can be a
        live process (even this one) by the next start, and a PID-keyed lock then waits
        on nothing for as long as its age cap allows.
        """
        try:
            age = time.time() - os.path.getmtime(cls.lock_path(target))
        except OSError:
            return False
        return age <= cls.LOCK_STALE

    @classmethod
    def _in_progress(cls, target):
        """True while a provisioning runs -- in this process (any module instance) or another."""
        return cls._worker_alive() or cls._lock_held(target)

    @classmethod
    def _acquire_lock(cls, target, token):
        """Create *target*'s lock holding *token*, or take over one whose holder is gone.

        Waits while a live holder keeps it, and never past :attr:`LOCK_WAIT`: the
        deadline is checked on every pass, not only a live holder's -- a stale lock
        this process cannot write its claim into never turns fresh, so a check on
        that branch alone let the wait spin forever. A stale lock is CLAIMED, never
        deleted: two processes that both find it stale would each delete it, and the
        second delete can take the fresh lock the first has just created. The claimer
        writes its token and reads it back a moment later -- when two claim at once
        one sees the other's token and goes back to waiting. A claim also lets two
        heartbeats pass first, so a holder that just woke from a system sleep gets to
        touch its lock before it is taken. Returns False when the wait ran out.

        ``PermissionError`` from the exclusive create is how Windows reports a lock
        another process is deleting or has open (a sharing violation) -- a moment's
        contention, waited out like a held lock. One that outlasts :attr:`LOCK_STALE`
        is no lock state (no contention lasts that long) but a folder this user
        cannot write, so it is raised, not waited on until :attr:`LOCK_WAIT` runs out
        and blames "another install".
        """
        path = cls.lock_path(target)
        deadline = time.time() + cls.LOCK_WAIT
        refused = None  # since when the create has answered PermissionError
        while True:
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            except (FileExistsError, PermissionError) as error:
                now = time.time()
                if now > deadline:
                    return False
                if isinstance(error, PermissionError):
                    if refused is None:
                        refused = now
                    elif now - refused > cls.LOCK_STALE:
                        raise
                    time.sleep(cls.LOCK_POLL)
                    continue
                refused = None
                if cls._lock_held(target):
                    time.sleep(cls.LOCK_POLL)
                    continue
                time.sleep(cls.LOCK_BEAT * 2)
                if cls._lock_held(target):
                    continue
                try:
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(token)
                    time.sleep(cls.LOCK_POLL / 4)
                    with open(path, "r", encoding="utf-8") as fh:
                        if fh.read() == token:
                            return True
                except OSError:
                    pass
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(token)
            return True

    @classmethod
    @contextlib.contextmanager
    def _locked(cls, target):
        """Hold *target*'s lock for a ``with`` body, heartbeating it from a thread of its own."""
        token = f"{os.getpid()} {os.urandom(8).hex()}"
        if not cls._acquire_lock(target, token):
            raise RuntimeError(
                f"another install has held {cls.lock_path(target)} for over "
                f"{cls.LOCK_WAIT // 60} minutes - if none is running, delete it and retry"
            )
        path = cls.lock_path(target)
        stop = threading.Event()

        def beat():
            while not stop.wait(cls.LOCK_BEAT):
                try:
                    os.utime(path, None)
                except OSError:
                    pass

        threading.Thread(
            target=beat, name="tentacle-installer-lock", daemon=True
        ).start()
        try:
            yield
        finally:
            stop.set()
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    ours = fh.read() == token
                if ours:
                    os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------------------ manifest
    @classmethod
    def manifest_path(cls, target):
        return os.path.join(target, cls.MANIFEST)

    @classmethod
    def read_manifest(cls, target):
        """The manifest dict (``{}`` when absent or unreadable)."""
        return cls._read_manifest(target) or {}

    @classmethod
    def _read_manifest(cls, target):
        """``{}`` when ABSENT, ``None`` when present-but-unreadable, else the dict.

        The distinction is what stops :meth:`write_manifest` from silently replacing
        a truncated manifest's ``pins`` with a shorter list: a manifest that cannot be
        read still describes an install that is on disk, and treating it as empty is
        how a later uninstall came to remove nothing while reporting success.
        """
        path = cls.manifest_path(target)
        if not os.path.isfile(path):
            return {}

        def load():
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)

        try:
            # A file held for a moment is not unreadable: that verdict makes
            # _settle_pending clear a verb it cannot see (:meth:`_patient`).
            data = cls._patient(load)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    @classmethod
    def _patient(cls, fn):
        """``fn()``, retried while it raises ``PermissionError`` -- a sharing
        violation, a moment's contention like the lock's -- for up to
        :attr:`SHARE_WAIT` seconds; a refusal that outlasts that is raised."""
        deadline = time.time() + cls.SHARE_WAIT
        while True:
            try:
                return fn()
            except PermissionError:
                if time.time() >= deadline:
                    raise
                time.sleep(0.05)

    @classmethod
    def write_manifest(cls, target, **updates):
        """Merge *updates* into the manifest. ``pins`` accumulates (union) across runs.

        Written atomically (sibling temp + ``os.replace``): the previous non-atomic
        ``open(...,'w') + json.dump`` could be interrupted by a DCC crash or a full
        disk and leave a truncated file, which then read as an EMPTY manifest and made
        the install look like it had nothing to uninstall.

        An unreadable existing manifest is kept, not destroyed: its pins cannot be
        merged (that is what unreadable means), but the install it describes is still
        on disk, so it is moved aside to ``<manifest>.corrupt`` before the fresh record
        is written. Overwriting it outright would drop the only list of what to remove.
        A sharing violation on the write is waited out (:meth:`_patient`): on a synced
        folder the replace was refused within a few writes.
        """
        data = cls._read_manifest(target)
        if data is None:
            # Unreadable. Its pins are unrecoverable, but they name packages that ARE
            # on disk, so preserve the file for hand-recovery instead of overwriting
            # the only record of what this installer put there.
            cls._preserve_corrupt_manifest(target)
            data = {}
        pins = set(data.get("pins") or [])
        if "pins" in updates:
            pins |= set(updates.pop("pins") or [])
        data.update(updates)
        data["pins"] = sorted(pins)
        cls._put_manifest(target, data)
        return data

    @classmethod
    def _put_manifest(cls, target, data):
        """Write *data* as *target*'s manifest, atomically (see :meth:`write_manifest`)."""
        os.makedirs(target, exist_ok=True)
        path = cls.manifest_path(target)
        tmp = path + ".tmp"

        def put():
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)

        try:
            cls._patient(put)
        finally:
            if os.path.isfile(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    @classmethod
    def _preserve_corrupt_manifest(cls, target):
        """Move an unparseable manifest to ``<manifest>.corrupt``; never raise.

        Called before a fresh record replaces it. The pins inside name packages that
        are really on disk, so the file is evidence for a hand-cleanup even though it
        cannot be merged. Best effort by design: failing to preserve it must not stop
        the install that is trying to repair the situation. A sharing violation is
        waited out first (:meth:`_patient`, the manifest write's own retry): skipping
        the move on a moment's hold let the fresh write destroy the file.
        """
        path = cls.manifest_path(target)
        keep = path + ".corrupt"
        try:
            cls._patient(lambda: os.replace(path, keep))
            print(f"[tentacle] unreadable manifest preserved as {keep}")
        except OSError:
            pass

    @classmethod
    def _settle_pending(cls, target, verb, **updates):
        """Write *updates*, clearing ``pending`` unless it holds a verb other than *verb*.

        *verb* is the one this process has just settled -- carried out, or failed and
        reported, which drops it rather than retry it at every start -- and ``None``
        for a fresh install, which settles none. A verb queued in another session
        meanwhile belongs to that user: the blanket ``pending=None`` every write-out
        used to make silently dropped an Uninstall chosen while an update ran. A value
        that is no verb at all is still cleared, and the key is always left in place.
        """
        current = cls.read_manifest(target).get("pending")
        if current == verb or current not in cls.VERBS:
            updates["pending"] = None
        if updates:
            cls.write_manifest(target, **updates)

    @classmethod
    def installed_version(cls, target, name=None):
        """A dist's version as recorded in *target*'s dist-info (default: tentacletk), else None -- no import."""
        return cls._dists(target).get(cls._dist_key(name or cls.DIST), (None, None))[1]

    @classmethod
    def _dists(cls, target):
        """``{dist key: (name, version)}`` for the dists in *target* -- no import.

        Where a dist has two dist-infos the copy written LAST wins: ``pip install
        --target --upgrade`` left the superseded one beside the one it installed until
        pythontk's ``install_targeted`` pruned it, and name order is no tie-break
        (``0.13.100`` sorts before ``0.13.99``).
        """
        found = {}
        for path, name, version in cls._dist_infos(target):
            try:
                stamp = os.path.getmtime(path)
            except OSError:
                continue
            key = cls._dist_key(name)
            if key not in found or stamp >= found[key][2]:
                found[key] = (name, version, stamp)
        return {key: (name, version) for key, (name, version, _) in found.items()}

    @staticmethod
    def _dist_infos(target):
        """``(path, name, version)`` for EVERY ``*.dist-info`` in *target*, copies included.

        A plain directory scan through ``metadata.PathDistribution``, never
        ``metadata.distributions``: that memoizes a listing under ``(path, st_mtime)``,
        and Windows' mtime resolution is coarse enough that a dist-info written in the
        same tick as an earlier scan read as absent (measured on mayapy 2025: 14 of 60
        scan/create/scan cycles) -- the shape of "install, then ask what is installed",
        which is what every caller here does. An unreadable dir or dist-info is skipped.
        """
        try:
            entries = sorted(os.listdir(target))
        except OSError:
            return
        for entry in entries:
            if not entry.endswith(".dist-info"):
                continue
            path = os.path.join(target, entry)
            try:
                meta = metadata.PathDistribution(pathlib.Path(path)).metadata
                name, version = meta["Name"], meta["Version"]
            except Exception:  # noqa: BLE001 -- one broken dist-info hides no other
                continue
            if name:
                yield path, name, version

    @staticmethod
    def _record_entries(info):
        """The paths the dist-info *info*'s RECORD lists, as written (``[]`` without one).

        Read from the RECORD text, never ``Distribution.files``: from Python 3.12 that
        drops every entry whose file is missing where it resolves (under Blender 5.1's
        3.13 it found 0 of 24 console launchers; 3.11 lists them all).
        """
        try:
            with open(os.path.join(info, "RECORD"), encoding="utf-8", newline="") as fh:
                return [row[0] for row in csv.reader(fh) if row]
        except (OSError, ValueError, csv.Error):
            return []

    #: uitk compiles a packaged ``<name>.ui`` to ``<name>_ui.py`` beside it
    #: (``UiCompiler.compiled_path_for``) and heads every file it writes with this line
    #: (what ``UiCompiler.read_embedded_hash`` reads). Spelled here because this file runs
    #: before uitk exists; the test suite pins both to uitk's own functions.
    _UI_COMPILED_SUFFIX = "_ui.py"
    _UI_HASH_LINE = re.compile(r"""^__source_hash__\s*=\s*['"][a-f0-9]+['"]""")
    #: The banner uic (pyside2/6-uic; pyuic5/6 say "Form implementation ...") opens its
    #: output with, naming the .ui it read.
    _UIC_BANNER = re.compile(r"generated from reading ui file '([^']+)'", re.IGNORECASE)

    @classmethod
    def _compiled_ui(cls, ui_path):
        """The module uitk compiles the Designer file *ui_path* to."""
        return os.path.splitext(ui_path)[0] + cls._UI_COMPILED_SUFFIX

    @classmethod
    def _is_compiled_ui(cls, path, ui_name):
        """True when *path* is provably a compile of the Designer file *ui_name*.

        Either uitk's header (any ``.ui``: uitk wrote it) or uic's own banner naming
        *ui_name* within the first 40 lines. The second is an editor's live compile of a
        ``.ui`` it saw land (measured here: VS Code's Qt for Python extension compiles
        every new ``**/*.ui`` in the workspace, on by default) -- uitk overwrites exactly
        that file at the next load, and uic marks it "All changes made in this file will
        be lost". A file with neither is someone's own, whatever its name.
        """
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for _ in range(40):
                    line = fh.readline()
                    if not line:
                        break
                    if cls._UI_HASH_LINE.match(line):
                        return True
                    banner = cls._UIC_BANNER.search(line)
                    if banner and os.path.basename(banner.group(1)) == ui_name:
                        return True
        except (OSError, UnicodeDecodeError):
            pass
        return False

    @classmethod
    def _ui_modules(cls, target, names):
        """``(module, ui name)`` for each ``.ui`` the dists *names* recorded: where it compiles to.

        uitk compiles each packaged ``<name>.ui`` to ``<name>_ui.py`` beside it at first
        load, and importing that caches ``__pycache__/<name>_ui.<tag>.pyc``; pip, reading
        only RECORD, leaves both. None ship: ``*_ui.py`` is gitignored in every repo, and
        uitk compiles with the RUNNING Qt's own uic because a newer uic's output fails on
        an older runtime. Measured on 5.1: an Uninstall left ``blendertk/``, ``tentacle/``
        and ``uitk/`` in the SHARED addons/modules holding only those.

        Read from the RECORDs, so before pip drops them; what is actually there is
        decided after pip has run (:meth:`_generated_files`). A module the RECORD lists
        itself is pip's to remove, and one that would land outside *target* is skipped.
        """
        root = os.path.normcase(os.path.normpath(target)) + os.sep
        keys = {cls._dist_key(name) for name in names}
        found = []
        for info, name, _version in cls._dist_infos(target):  # every copy's RECORD
            if cls._dist_key(name) not in keys:
                continue
            entries = cls._record_entries(info)
            recorded = {
                os.path.normcase(os.path.normpath(os.path.join(target, entry)))
                for entry in entries
            }
            for entry in entries:
                if not entry.endswith(".ui"):
                    continue
                module = cls._compiled_ui(os.path.normpath(os.path.join(target, entry)))
                key = os.path.normcase(module)
                if key.startswith(root) and key not in recorded:
                    found.append((module, os.path.basename(entry)))
        return found

    @classmethod
    def _generated_files(cls, modules):
        """The files of *modules* (:meth:`_ui_modules`) on disk NOW that are provably generated.

        Asked after pip has run, not before: an editor compiling ``.ui`` files as they
        land keeps writing while pip works (measured: 11 blendertk modules written during
        the uninstall survived a sweep listed before it). Only a module that is a compile
        of its own ``.ui`` (:meth:`_is_compiled_ui`), and that module's caches: a
        hand-written file of that name and anything else in the folder are left alone.
        """
        found = []
        for module, ui_name in modules:
            if os.path.exists(module):
                if not cls._is_compiled_ui(module, ui_name):
                    continue
                found.append(module)
            cache = os.path.join(os.path.dirname(module), "__pycache__")
            stem = os.path.splitext(os.path.basename(module))[0] + "."
            try:
                found += [
                    os.path.join(cache, entry)
                    for entry in sorted(os.listdir(cache))
                    if entry.startswith(stem) and entry.endswith(".pyc")
                ]
            except OSError:
                pass
        return found

    # ------------------------------------------------------------------ recorded dists at start
    @classmethod
    def _missing_dists(cls, target):
        """Recorded dists with no dist-info left in *target* -- no import, one listing.

        ``is_installed`` asks for tentacle and the engine only, so a start launched with a
        recorded dependency gone (another add-on's uninstall taking a shared Pillow, a
        hand clean-up) and the menu broke at its first use of it. The listing reads the
        dist-info FOLDER names (``<name>-<version>.dist-info``, the name escaped with
        ``_``); a name not found there is confirmed from the METADATA before it counts,
        so a folder spelled some other way is not reinstalled at every start.
        """
        recorded = {}
        for pin in cls.read_manifest(target).get("pins") or []:
            name = pin.split("==")[0]
            recorded.setdefault(cls._dist_key(name), name)
        if not recorded:
            return []
        try:
            listed = {
                cls._dist_key(entry.split("-")[0])
                for entry in os.listdir(target)
                if entry.endswith(".dist-info")
            }
        except OSError:
            return []
        gone = set(recorded) - listed
        if gone:
            gone -= set(cls._dists(target))
        return sorted(recorded[key] for key in gone)

    @classmethod
    def _forget_gone(cls, target):
        """Drop the pins whose dist is not in *target* after a provisioning that succeeded.

        That run's plan found them missing and did not install them, so nothing needs
        them now (a dependency a release dropped, one the host has since bundled). Kept,
        every start would find them gone (:meth:`_missing_dists`) and provision again, and
        an Uninstall could one day remove a dist of that name another add-on installed.
        Never raises: the provisioning it tidies after has already succeeded.
        """
        try:
            data = cls._read_manifest(target)
            if not data or not data.get("pins"):
                return
            present = cls._dists(target)
            kept = [
                pin
                for pin in data["pins"]
                if cls._dist_key(pin.split("==")[0]) in present
            ]
            if kept != data["pins"]:
                data["pins"] = kept
                cls._put_manifest(target, data)
        except Exception as error:  # noqa: BLE001 -- see above
            print(f"[tentacle] could not forget the pins gone from {target}: {error}")

    # ------------------------------------------------------------------ interpreter change
    #: A compiled module's CPython tag: ``cp311-win_amd64`` / ``cpython-311-x86_64-linux-gnu``.
    _CPYTHON_TAG = re.compile(r"cp(?:ython-)?\d")

    @staticmethod
    def _abi():
        """The extension-module suffixes of the interpreter that imports what is installed.

        That is the RUNNING one: this file only ever runs inside the DCC whose Python
        imports the target (``register()``, ``userSetup.py``, ``blender --python``,
        ``mayapy``), and :meth:`python_exe` is that interpreter's own binary.
        """
        return list(importlib.machinery.EXTENSION_SUFFIXES)

    @classmethod
    def _foreign_dists(cls, target, names=None, suffixes=None):
        """Recorded dists in *target* holding a compiled module this interpreter cannot import.

        A module is foreign when its RECORD lists it only under CPython tags none of
        *suffixes* is (``_imaging.cp311-win_amd64.pyd`` against 3.13's
        ``.cp313-win_amd64.pyd`` / ``.pyd``). abi3 wheels -- PySide6, shiboken6 -- carry a
        plain ``.pyd`` / ``.abi3.so`` and are never foreign, and neither is a module whose
        wheel also ships this interpreter's build. The dist-info alone cannot tell: it says
        the dist is installed, which is why an Update planned nothing.

        Parameters:
            target (str): The install dir.
            names (list): Dist names to check; default the manifest's pins. Nothing else
                is read -- Blender's ``addons/modules`` is shared with other add-ons.
            suffixes (list): The importing interpreter's extension suffixes; default
                :meth:`_abi`.

        Returns:
            list: The foreign dists' names, sorted.
        """
        if names is None:
            pins = cls.read_manifest(target).get("pins") or []
            names = [pin.split("==")[0] for pin in pins]
        suffixes = list(suffixes or cls._abi())
        kinds = {suffix.rsplit(".", 1)[-1] for suffix in suffixes}  # pyd / so
        keys = {cls._dist_key(name) for name in names}
        foreign = set()
        for info, name, _version in cls._dist_infos(target):
            if cls._dist_key(name) not in keys:
                continue
            imports = {}  # (folder, module) -> a recorded build imports here
            for entry in cls._record_entries(info):
                folder, _, base = entry.replace("\\", "/").rpartition("/")
                module, dot, tail = base.partition(".")
                if not dot:
                    continue
                if "." + tail in suffixes:
                    imports[(folder, module)] = True
                    continue
                tag, _, kind = tail.rpartition(".")
                if kind in kinds and cls._CPYTHON_TAG.match(tag):
                    imports.setdefault((folder, module), False)
            if not all(imports.values()):
                foreign.add(name)
        return sorted(foreign)

    @classmethod
    def _reinstall_due(cls, target):
        """The recorded dists a start must reinstall; checked once per interpreter.

        The manifest's ``abi`` names the interpreter *target* was last checked for, so a
        start on that one reads no RECORD (a real 5.1 profile holds 660 KB of them: 300 ms
        cold, measured), and a wrong verdict costs one reinstall per interpreter rather
        than one per start. A clean check records it here -- unless a provisioning holds
        the target, which records it itself and whose manifest writes this one would race;
        a repair records it when its provisioning ends (:meth:`provision`), however that
        went -- Update retries, a start does not. The bound is on this CHECK only: a repair
        that removed the old build and then failed left a recorded dist gone, which the
        next start repairs (:meth:`_missing_dists`).
        """
        manifest = cls.read_manifest(target)
        if not manifest.get("pins") or manifest.get("abi") == cls._abi():
            return []
        foreign = cls._foreign_dists(target)
        if not foreign and not cls._in_progress(target):
            cls._mark_checked(target)
        return foreign

    @classmethod
    def _mark_checked(cls, target):
        """Record this interpreter as the one *target* was checked for; never raise.

        Nothing is written for a target that records no pins: there is nothing of ours to
        vouch for, and ``addons/modules`` is shared.
        """
        try:
            manifest = cls.read_manifest(target)
            if manifest.get("pins") and manifest.get("abi") != cls._abi():
                cls.write_manifest(target, abi=cls._abi())
        except Exception as error:  # noqa: BLE001 -- runs at start and after a failure
            print(
                f"[tentacle] could not record the Python {target} was checked for: {error}"
            )

    @classmethod
    def _remove_dists(cls, target, names, python):
        """pip-uninstall *names* from *target* -- every copy -- and the files pip cannot find.

        *names* must be dists *target* holds: pip removes the FIRST dist of a name on
        ``sys.path``, which with ``PYTHONPATH=<target>`` is the target's copy while it is
        there -- but a name that has left it resolves to the next copy, the host's own
        bundled site-packages. pip removes ONE dist of a name per run, and a target
        updated before pythontk's install_targeted pruned superseded dist-infos holds
        several: repeat while a copy is left. Never more passes than copies -- each pass
        removes one or pip raises, so the bound only stops a pip that says it removed
        nothing. "The files pip cannot find": the launchers its RECORD misplaces
        (:meth:`_relocated_files`) and the modules the runtime compiled inside the
        packages (:meth:`_ui_modules`), then each folder that leaves empty.
        """
        # Both read the RECORDs, so before pip drops them.
        relocated = cls._relocated_files(target, names)
        modules = cls._ui_modules(target, names)
        keys = {cls._dist_key(name) for name in names}
        copies = [n for _, n, _ in cls._dist_infos(target) if cls._dist_key(n) in keys]
        pending = list(names)
        for _ in range(len(copies)):
            cls._run_checked(
                [python, "-s", "-m", "pip", "uninstall", "-y"] + pending,
                env={**os.environ, "PYTHONPATH": target},
            )
            left = cls._dists(target)
            pending = [name for name in pending if cls._dist_key(name) in left]
            if not pending:
                break
        # What was compiled is decided now: an editor may have written while pip ran.
        cls._remove_within(target, relocated + cls._generated_files(modules))

    # ------------------------------------------------------------------ verbs
    @classmethod
    def install(cls, host, target=None, python=None, upgrade=False):
        """Provision (or upgrade) the host's spec set and record it; returns the pins applied."""
        target = target or cls.target_dir(host)
        python = python or cls.python_exe(host)
        pins = cls.provision(
            host,
            upgrade=upgrade,
            target=target,
            python=python,
            specs=cls.specs(host, fresh=not upgrade),
        )
        cls._settle_pending(
            target, "update" if upgrade else None, spec=cls.specs(host)[0], pins=pins
        )
        return pins

    @classmethod
    def update(cls, host, target=None, python=None):
        """Upgrade the package (and whatever its floors now require); never re-plans Qt."""
        return cls.install(host, target, python, upgrade=True)

    @classmethod
    def uninstall(cls, host, target=None, python=None):
        """Remove what this installer put there; returns the dist names removed.

        Maya: the module folder (scripts + site) and its ``.mod`` -- exclusively ours. Blender:
        ``addons/modules`` is shared, so only the dists the manifest records AND the target
        still holds are removed (``pip uninstall`` finds them through ``PYTHONPATH``), then
        the add-on removes itself.

        *target* is honored on BOTH hosts. It used to be read for the manifest and then
        discarded on the Maya branch, which recomputed the tree from :meth:`maya_paths` --
        so a caller honoring the published signature deleted the real prefs-dir module
        instead of the directory it named. Since ``target_dir('maya')`` is
        ``<root>/site``, deriving root and ``.mod`` back from *target* reproduces
        :meth:`maya_paths` exactly in the default case.
        """
        target = target or cls.target_dir(host)
        names = sorted(
            {pin.split("==")[0] for pin in cls.read_manifest(target).get("pins", [])}
        )
        if host == "maya":
            root, mod = cls._maya_uninstall_paths(target)
            # The one destructive rmtree in this file. Refuse a tree that does not
            # look like ours rather than trusting a computed path: the .mod still
            # goes, so a half-written module can always be uninstalled, it just
            # does not take an unrelated directory with it.
            if cls._is_our_module_root(root):
                cls._rmtree(root)
            elif os.path.isdir(root):
                print(
                    f"[tentacle] {root} does not look like a tentacle module "
                    "(no scripts/ or site/) - leaving it alone; remove it by hand"
                )
            if os.path.isfile(mod):
                os.remove(mod)
            return names
        # Only what is IN the target (see _remove_dists for why).
        present = cls._dists(target)
        names = [name for name in names if cls._dist_key(name) in present]
        if names:
            cls._remove_dists(target, names, python or cls.python_exe(host))
        # The manifest and the .corrupt breadcrumb a failed read may have left
        # beside it: addons/modules is SHARED, so an uninstall that leaves its own
        # files there is the very thing this branch exists to avoid.
        for leftover in (
            cls.manifest_path(target),
            cls.manifest_path(target) + ".corrupt",
            cls.lock_path(target),
        ):
            try:
                os.remove(leftover)
            except OSError:
                pass
        cls._remove_blender_addon()
        return names

    @classmethod
    def _relocated_files(cls, target, names):
        """Files the dists *names* put in *target* outside their packages -- pip cannot find them.

        ``pip install --target`` stages into a temp prefix and moves the result in: the
        packages from its ``lib/python``, the rest (``bin/`` console-script launchers)
        from its root. The RECORD keeps the staging path, ``../../bin/qtpy.exe``, which
        ``pip uninstall`` resolves two levels ABOVE the target and never finds -- measured
        on 5.1.2, an Uninstall left ``bin/`` with PySide6's 23 launchers and qtpy.exe in
        the SHARED addons/modules. Mapped back here (``../../<rest>`` ->
        ``<target>/<rest>``); a path that would land outside *target* is ignored.
        Read through :meth:`_record_entries` -- ``Distribution.files`` drops exactly these.
        """
        root = os.path.normcase(os.path.normpath(target)) + os.sep
        keys = {cls._dist_key(name) for name in names}
        found = []
        for info, name, _version in cls._dist_infos(target):  # every copy's RECORD
            if cls._dist_key(name) not in keys:
                continue
            for entry in cls._record_entries(info):
                parts = entry.replace("\\", "/").split("/")
                if len(parts) < 3 or parts[:2] != ["..", ".."]:
                    continue
                path = os.path.normpath(os.path.join(target, *parts[2:]))
                if os.path.normcase(path).startswith(root):
                    found.append(path)
        return found

    @staticmethod
    def _remove_within(target, paths):
        """Delete *paths*, then each folder that leaves empty -- never *target* itself."""
        root = os.path.normcase(os.path.normpath(target))
        folders = set()
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                continue
            folders.add(os.path.dirname(path))
        for folder in sorted(folders, key=len, reverse=True):  # deepest first
            while os.path.normcase(os.path.normpath(folder)).startswith(root + os.sep):
                try:
                    os.rmdir(folder)  # refuses a folder that still holds anything
                except OSError:
                    break
                folder = os.path.dirname(folder)

    @classmethod
    def _maya_uninstall_paths(cls, target):
        """``(module_root, mod_file)`` derived from *target*.

        ``target_dir('maya')`` is ``<root>/site`` and :meth:`maya_paths` puts the
        ``.mod`` at ``<root>/../modules/<name>.mod``, so both come back from the one
        argument -- identical to ``maya_paths()`` when *target* is the default, and
        actually pointing at what the caller named when it is not.
        """
        root = os.path.dirname(os.path.normpath(target))
        base = os.path.dirname(root)
        return root, os.path.join(base, "modules", f"{cls.MAYA_MODULE}.mod")

    @classmethod
    def _is_our_module_root(cls, root):
        """True when *root* carries the shape :meth:`write_maya_module` builds."""
        if not os.path.isdir(root):
            return False
        return any(
            os.path.isdir(os.path.join(root, part)) for part in ("scripts", "site")
        )

    @classmethod
    def request(cls, host, verb):
        """The one entry every surface calls with a verb; returns the message to show.

        ``install`` is :meth:`ensure_and_launch`. ``update`` / ``uninstall`` apply now when
        nothing of ours is imported yet, otherwise they are recorded as *pending* for the next
        start (see the module docstring for why) -- and are refused outright while a
        provisioning is running here or in another process, since either would race its pip.
        """
        if verb not in cls.VERBS:
            raise ValueError(f"unknown verb {verb!r}; expected one of {cls.VERBS}")
        target = cls.target_dir(host)
        if verb != "install" and cls._in_progress(target):
            message = (
                "Tentacle is still installing - wait for it to finish, then try again"
            )
            cls._say(host, message)
            return message
        unsupported = cls._unsupported(host) if verb == "update" else None
        if unsupported:
            cls._say(host, unsupported, error=True)
            return unsupported
        if verb == "install":
            cls.ensure_and_launch(host)
            if cls._worker_alive():
                return "Tentacle install started"
            if cls.is_installed(host):
                return "Tentacle is installed"
            return "Tentacle is not installed - see the messages above"
        if cls.loaded():
            cls.write_manifest(target, pending=verb)
            done = {"update": "updated", "uninstall": "uninstalled"}[verb]
            message = f"Tentacle will be {done} when {host.capitalize()} next starts - restart to apply"
            cls._say(host, message)
            return message
        if verb == "uninstall":
            return cls._report_uninstall(host, target, cls.uninstall(host, target))
        # update, nothing loaded: like a first install, and launch when done.
        cls._ensure_on_path(target)
        if cls.headless(host):
            cls._report(host, cls.update(host, target))
            cls.launch(host)
            return "Tentacle updated"
        cls._provision_async(host, True, target)
        return "Tentacle update started"

    @classmethod
    def _report_uninstall(cls, host, target, names):
        """Show what a removal actually achieved; returns the message.

        A copy of ours the removal could not reach is a problem report, not a routine
        success, and Maya's success channel is a four-second fading ``inViewMessage`` --
        the wrong carrier for the one message that explains why the menu is still
        there. It goes out on the error channel instead, which is a dialog that waits.
        """
        outside = cls._outside_origins(host, target)
        message = cls._uninstall_message(host, target, names, outside)
        cls._say(host, message, error=bool(outside))
        return message

    @classmethod
    def _unrecorded_in(cls, target, names):
        """Top-level entries in *target* that no removed pin accounts for.

        Blender's target is ``addons/modules``, SHARED with every other add-on,
        and the removal is driven entirely by recorded pins -- so anything that
        arrived by another route is invisible to it. The on-demand Qt bootstrap
        is exactly that route: blendertk's ``QtBootstrap`` installs PySide6/qtpy into this
        same directory through its own path and records no pin.

        Deliberately keyed on what is PRESENT rather than on a list of names
        this class would have to keep in step with ``QtBootstrap.QT_SPECS``.
        Importing that constant would couple the installer to blendertk, which
        this standalone drop-in runs before (it is what installs it), and copying
        it here would be one more pair of lists to drift -- while the directory
        itself cannot be out of date about its own contents.

        Returns:
            list: Entry names, sorted. Empty when the directory is unreadable.
        """
        try:
            present = sorted(os.listdir(target))
        except OSError:  # never existed, or already gone with the add-on
            return []
        accounted = {cls._dist_key(name) for name in (names or ())}
        manifest = os.path.basename(cls.manifest_path(target))
        skip = {manifest, manifest + ".corrupt", cls.LOCK, "__pycache__"}
        left = []
        for entry in present:
            if entry.startswith(".") or entry in skip:
                continue
            stem = entry.split(".dist-info")[0].split(".egg-info")[0].split("-")[0]
            if cls._dist_key(stem) in accounted:
                continue
            left.append(entry)
        return left

    @staticmethod
    def _dist_key(name):
        """Compare distribution names the way packaging does (PEP 503: ``-`` ``_`` ``.`` alike)."""
        return name.lower().replace("-", "_").replace(".", "_")

    @classmethod
    def _uninstall_message(cls, host, target, names, outside):
        """What a removal reports -- including any copy of ours it could not reach.

        Maya's removal is exclusive (the whole module folder is ours), so it is complete
        whatever the manifest said. Blender's is driven ENTIRELY by the recorded pins
        into a SHARED ``addons/modules``, so no pins means nothing was removed -- and
        saying 'uninstalled' there, after deleting the add-on that is the only UI to
        retry from, is the report that hid the leftovers.

        Neither reaches a ``tentacle`` that resolves from OUTSIDE *target*, and that copy
        relaunches the menu at the next start -- so a complete removal still reads as
        having done nothing.

        Anything in *target* that no removed pin accounts for is NAMED rather than
        deleted (:meth:`_unrecorded_in`), which is the only safe answer for a shared
        directory: the Qt bootstrap's own install records nothing, so it survived
        every uninstall unmentioned, while deleting an unrecorded PySide6 could break
        an add-on that is not ours.

        Measured on a machine carrying the repo on ``PYTHONPATH``:
        a drop then Uninstall removed only the empty module shell the drop had just
        written, reported "Tentacle uninstalled", and the menu was back one restart
        later. It leads the message rather than trailing it, because Blender's popup
        shows the first line only.
        """
        # Maya's removal is exclusive -- the whole module folder is ours and it
        # is gone -- so listing what used to be in it would be noise. Computed
        # BEFORE the message because the no-pins line used to assert leftovers
        # without ever looking, and that line is the whole report in Blender.
        left = cls._unrecorded_in(target, names) if host != "maya" else []
        if host == "maya" or names:
            removed = f" ({len(names)} package(s) removed)" if names else ""
            message = f"Tentacle uninstalled{removed}"
        elif left:
            # "may have added": a shared folder cannot prove ownership, which is
            # the same reason nothing here is deleted.
            message = (
                "Nothing was recorded to remove - the add-on is gone, but "
                f"packages this installer may have added are still in {target}"
            )
        else:
            message = (
                "Nothing was recorded to remove - the add-on is gone, and "
                f"nothing is left in {target}"
            )
        if left:
            message += (
                f"\nStill in {target}, recorded by nothing: {', '.join(left)}."
                "\nLeft in place ON PURPOSE: that folder is SHARED with every other "
                "add-on, so a package there may predate tentacle or belong to another "
                "tool, and removing it could break that tool. The Qt this add-on "
                "installs on demand goes in by a route that records no pin, so it "
                "will be in this list: remove by hand if nothing else needs it."
            )
        if outside:
            where = "; ".join(
                f"{name} in {os.path.dirname(origin)}"
                for name, origin in sorted(outside.items())
            )
            message += (
                " - tentacle still loads from outside the install dir, so the menu "
                "comes back at the next start."
                f"\nFound: {where}"
                "\nThat copy is not this installer's; remove it separately (a checkout "
                "on PYTHONPATH, or 'pip uninstall tentacletk' in that interpreter)."
            )
        return message

    # ------------------------------------------------------------------ provisioning
    @classmethod
    def provision(cls, host, upgrade=False, target=None, python=None, specs=None):
        """Install *specs* into *target*; returns the pins applied.

        Bootstrap order: make sure the interpreter has pip; put pythontk in the target with
        one ``--no-deps`` install when nothing provides it yet (a pure-Python wheel -- no
        resolver involved, so ``--target`` is safe here); then hand the real work to
        ``pythontk.PackageManager.install_targeted``, which is the one implementation of the
        resolver-aware policy. Raises ``RuntimeError`` with pip's own message on failure.

        *target* / *python* default to :meth:`target_dir` / :meth:`python_exe`, but the worker
        path MUST pass them: those resolve through ``cmds`` / ``bpy``, which are main-thread
        only -- ``cmds.internalVar`` called from the worker answered with a relative path and
        the packages landed beside the working directory (measured in a GUI Maya).

        Runs under the target's lock (:meth:`_locked`): a second process starting on the
        same pending verb waits here and runs no pip at all when what it came for is
        done by then -- a fresh install importable, or an upgrade recorded in the
        manifest (``updated``) while it waited. That record is written HERE, under the
        lock, clearing a pending update (:meth:`_settle_pending`): the queued process
        takes the lock the moment it goes. ``pending`` alone cannot tell it: a reported
        failure clears it too, and after a failure the queued process runs the upgrade
        itself. An update asked for directly, with nothing pending, always runs.

        A run that fails part-way records what it left in *target* (:meth:`_record_landed`).
        Every run first reinstalls what was built for another Python (:meth:`_foreign_dists`),
        and however it ends records this interpreter as checked (:meth:`_reinstall_due`);
        one that succeeds forgets the pins its plan no longer installs (:meth:`_forget_gone`).
        """
        target = target or cls.target_dir(host)
        python = python or cls.python_exe(host)
        specs = list(specs or cls.specs(host, fresh=not upgrade))
        os.makedirs(target, exist_ok=True)
        cls._ensure_on_path(target)
        had = cls.is_installed(host)
        before = cls.read_manifest(target)  # like ``had``: read before the wait
        with cls._locked(target):
            importlib.invalidate_caches()
            if not had and not upgrade and cls.is_installed(host):
                return []  # it appeared while waiting: the other process provisioned it
            if (
                upgrade
                and before.get("pending") == "update"
                and cls.read_manifest(target).get("updated") != before.get("updated")
            ):
                return []  # it finished while waiting: the other process upgraded it
            present = cls._dists(target)  # under the lock: nobody else is writing
            try:
                pins = cls._provision_locked(host, upgrade, target, python, specs)
            except BaseException:
                cls._record_landed(target, present)
                raise
            finally:
                cls._mark_checked(target)
            cls._forget_gone(target)
            if upgrade:
                cls._settle_pending(target, "update", updated=time.time())
            return pins

    @classmethod
    def _record_landed(cls, target, present):
        """Record the dists that arrived in *target* since *present* was taken; never raise.

        A provisioning that fails part-way leaves what it had applied: on Blender that is
        the SHARED ``addons/modules``, and a dist there that no pin names is one Uninstall
        can never remove. Recording what ARRIVED -- rather than the names that were asked
        for -- catches every dependency that landed and claims nothing that was there
        first: the spec-name record named PySide6 / qtpy on every fresh Blender install,
        so a failed install followed by Uninstall removed another add-on's PySide6.
        Swallows its own errors so the failure being handled is the one reported.
        """
        try:
            landed = [
                f"{name}=={version}"
                for key, (name, version) in sorted(cls._dists(target).items())
                if key not in present
            ]
            if landed:
                cls.write_manifest(target, pins=landed)
        except Exception as error:  # noqa: BLE001 -- see above
            print(f"[tentacle] could not record what the failed install left: {error}")

    @classmethod
    def _provision_locked(cls, host, upgrade, target, python, specs):
        """The pip work of :meth:`provision`, under its lock."""
        saved = {key: os.environ.get(key) for key in cls.PIP_ENV}
        os.environ.update(cls.PIP_ENV)
        try:
            if cls._run([python, "-s", "-m", "pip", "--version"]).returncode != 0:
                cls._run([python, "-m", "ensurepip", "--upgrade"])
            # Gone before the plan, which then finds them missing and installs this
            # interpreter's build: left in place, their dist-info satisfies it.
            foreign = cls._foreign_dists(target)
            if foreign:
                print(
                    f"[tentacle] reinstalling {', '.join(foreign)}: built for another "
                    "Python version"
                )
                cls._remove_dists(target, foreign, python)
            bootstrapped = []
            if not cls._has("pythontk"):
                cls._bootstrap_pythontk(python, target)
                # Not part of install_targeted's report (already satisfied by then), so record
                # it here or uninstall leaves it behind (measured: a pythontk dist-info survived).
                version = cls.installed_version(target, "pythontk")
                if version:
                    bootstrapped.append(f"pythontk=={version}")
                    # Recorded NOW, not with the rest at the end: everything after
                    # this point can raise (a resolver failure, a full disk, the DCC
                    # being closed), and a pythontk that is on disk but absent from
                    # the manifest is one a later uninstall silently leaves behind.
                    cls.write_manifest(target, pins=bootstrapped)
            importlib.invalidate_caches()
            import pythontk as ptk

            manager = getattr(ptk, "PackageManager", None)
            if manager is None or not hasattr(manager, "install_targeted"):
                raise RuntimeError(
                    f"the pythontk at {os.path.dirname(getattr(ptk, '__file__', '?'))} is too old "
                    "(no PackageManager.install_targeted) - remove it so a current one is installed."
                )
            pins = bootstrapped + manager(python_path=python).install_targeted(
                specs, target, upgrade=upgrade
            )
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        importlib.invalidate_caches()
        if not cls.is_installed(host):
            raise RuntimeError(
                f"pip reported success but tentacle / {cls.ENGINES[host]} do not import from "
                f"{target}. Applied: {pins or 'nothing'}"
            )
        return pins

    @classmethod
    def _bootstrap_pythontk(cls, python, target):
        """One ``--no-deps`` install of pythontk into *target* (pure Python: no resolver).

        The target reaches pip as ``PIP_TARGET``, never ``--target <path>``: mayapy.exe
        decodes its ANSI command line as UTF-8 -- measured on Maya 2025, an accented
        letter arrived as a lone surrogate, Cyrillic as "???", while the environment
        arrived intact -- so under the prefs dir of a user with such a name pip installed
        into a DIFFERENT directory and the install died on "No module named 'pythontk'".
        It is this file's only pip argument that can hold a user path; pythontk's own
        calls go through ``PackageManager._run_pip``, which moves every argument.
        """
        cls._run_checked(
            [
                python,
                "-s",
                "-m",
                "pip",
                "install",
                "--no-deps",
                "--upgrade",
                "pythontk",
            ],
            env={**os.environ, "PIP_TARGET": target},
        )

    @staticmethod
    def _startupinfo():
        """Keep pip's console window off the screen on Windows (output is captured anyway)."""
        if os.name != "nt":
            return None
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = subprocess.SW_HIDE
        return info

    @classmethod
    def _run(cls, command, env=None):
        return subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            env=env,
            startupinfo=cls._startupinfo(),
        )

    @classmethod
    def _run_checked(cls, command, env=None):
        result = cls._run(command, env=env)
        if result.returncode != 0:
            tail = (result.stderr or result.stdout or "").strip().splitlines()[-8:]
            raise RuntimeError(
                f"Command '{' '.join(command)}' failed:\n" + "\n".join(tail)
            )
        return result

    # ------------------------------------------------------------------ launch / teardown
    @classmethod
    def launch(cls, host):
        """Start the menu through tentacle's own host-aware entry (deferred as the host needs)."""
        importlib.invalidate_caches()
        from tentacle import Tcl

        cls._advise_shadow(host)
        key = os.environ.get("TENTACLE_KEY")
        return Tcl.launch(key_show=key) if key else Tcl.launch()

    @classmethod
    def _advise_shadow(cls, host):
        """Say so when anything of ours resolved from somewhere ahead of the install dir.

        Maya reads the user site ahead of everything (index 14 vs the module's 26-38); a stale
        ``tentacletk`` left there by a bare ``pip install`` wins every import and looks like
        an update that never took. pip cannot see that; this can.
        """
        try:
            target = cls.target_dir(host)
        except Exception:  # noqa: BLE001 -- cmds / bpy unavailable; nothing to compare to
            return
        for name, origin in sorted(cls._outside_origins(host, target).items()):
            print(
                f"[tentacle] {name} loads from {os.path.dirname(origin)}, not from the "
                "install dir: a copy earlier on sys.path outranks it "
                "(uninstall that one to use this install)."
            )

    @classmethod
    def shutdown(cls):
        """Blender add-on teardown: tear down the keymap bridge if tentacle ever came up.

        Through the add-on stub when something imported it, else blendertk's bridge
        directly: ``Tcl.launch`` (this installer's route) builds the menu without the
        stub. ``sys.modules`` only -- a teardown never imports what never came up.
        """
        module = sys.modules.get("tentacle.tcl_blender")
        if module is not None:
            module.unregister()
            return
        bridge = sys.modules.get("blendertk.ui_utils.marking_menu_host.keymap_bridge")
        if bridge is not None:
            bridge.KeymapBridge.teardown()

    # ------------------------------------------------------------------ orchestration
    @classmethod
    def ensure_and_launch(cls, host=None):
        """The startup entry both hosts call: finish a pending verb, install if needed, launch.

        A pending *uninstall* removes everything and does not launch. A pending *update*, or a
        missing install, provisions -- synchronously when there is no UI (batch / background,
        where a launch is a no-op anyway), on a worker thread with host-UI progress when there
        is one -- and launches when done. Otherwise it is ``import`` -> launch, no subprocess.

        Nothing escapes into the host. ``register()`` and ``userSetup.py`` are its startup,
        and Blender answers an exception out of ``register()`` by deleting the module and,
        when the add-on is being enabled, dropping it from the preferences -- the Update and
        Uninstall buttons with it, the one way out of whatever went wrong. A failure is
        reported on the channel that waits instead; a failed pending uninstall stays pending.
        """
        host = host or cls.host()
        if host is None:
            raise RuntimeError("tentacle_installer: run this inside Maya or Blender.")
        try:
            return cls._start(host)
        except Exception as error:  # noqa: BLE001 -- see above
            cls._report_start_failure(host, error)
            return None

    @classmethod
    def _start(cls, host):
        """The body of :meth:`ensure_and_launch`, free to raise."""
        target = cls.target_dir(host)
        cls._ensure_on_path(target)
        pending = cls.read_manifest(target).get("pending")
        if pending == "uninstall":
            try:
                names = cls.uninstall(host, target)
            except Exception as error:  # noqa: BLE001 -- reported, never raised
                message = f"Tentacle could not be uninstalled:\n{error}"
                # Blender's manifest is untouched by a failed pip, so the verb stays
                # pending; Maya's rmtree carries on past a locked file and can take the
                # manifest with it, and its own message says what to do by hand.
                if host == "blender":
                    message += "\n\nIt will be tried again when Blender next starts."
                cls._say(host, message, error=True)
                return None
            cls._report_uninstall(host, target, names)
            return None
        unsupported = cls._unsupported(host)
        if unsupported:
            cls._say(host, unsupported, error=True)
            return None
        upgrade = pending == "update"
        # An install that imports but cannot run -- a recorded dependency gone, or one
        # carried over from another Python -- is repaired like a missing one.
        if cls.is_installed(host) and not upgrade:
            missing = cls._missing_dists(target)
            if missing:
                print(
                    f"[tentacle] {', '.join(missing)} recorded but gone from {target} "
                    "- reinstalling"
                )
            elif not cls._reinstall_due(target):
                return cls.launch(host)
        if cls.headless(host):
            # Unguarded, a failed pending verb propagates out of register() /
            # userSetup and the host reports the add-on itself as broken -- so a
            # transient network failure costs the artist the whole menu.
            try:
                cls._report(host, cls.install(host, target, upgrade=upgrade))
            except Exception as error:
                print(f"[tentacle] install failed: {error}")
                if upgrade:
                    cls._settle_pending(target, "update")
                if not cls.is_installed(host):
                    return None
            return cls.launch(host)
        cls._provision_async(host, upgrade, target)
        return None

    @classmethod
    def _report(cls, host, pins):
        target = cls.target_dir(host)
        print(
            f"[tentacle] installed {', '.join(pins) if pins else 'nothing new'} into {target}"
        )
        print(f"[tentacle] {cls._how_to_manage(host)}")

    @staticmethod
    def _how_to_manage(host):
        """Where this host's Update / Uninstall live."""
        how = (
            "drop tentacle_installer.py into the viewport again"
            if host == "maya"
            else f"Edit > Preferences > Add-ons > {bl_info['name']}"
        )
        return f"To update or uninstall: {how}"

    @classmethod
    def _report_start_failure(cls, host, error):
        """Say why tentacle did not come up, and where the way out is."""
        cls._say(
            host,
            f"Tentacle could not start:\n{error}\n\n{cls._how_to_manage(host)}",
            error=True,
        )

    @classmethod
    def _launch_reported(cls, host):
        """:meth:`launch`, a failure reported instead of raised.

        For the host timer that finishes an install. Raised there, a failure is a
        traceback in Maya's script editor, and in Blender -- where a timer callback's
        error goes to the hidden system console -- nothing at all, straight after the
        user was told the install succeeded.
        """
        try:
            return cls.launch(host)
        except Exception as error:  # noqa: BLE001 -- see above
            cls._report_start_failure(host, error)
            return None

    @classmethod
    def _provision_async(cls, host, upgrade, target):
        """Worker thread + host timer: the UI stays live and shows progress; finish on the main thread.

        Everything the worker needs from the host (*target*, the interpreter) is resolved HERE,
        on the main thread, and handed over -- the worker never touches ``cmds`` / ``bpy``.
        """
        if cls._worker_alive():
            return
        outcome = {}
        python = cls.python_exe(host)

        def work():
            try:
                outcome["pins"] = cls.install(host, target, python, upgrade=upgrade)
            except Exception as error:  # reported on the main thread below
                outcome["error"] = error

        cls._worker = threading.Thread(
            target=work, name="tentacle-installer", daemon=True
        )

        def finish():
            if "error" not in outcome:
                cls._report(host, outcome.get("pins"))
            cls._feedback_end(host, upgrade, outcome)
            if "error" not in outcome:
                cls._launch_reported(host)
                return

            # The provision failed and the user has just been shown why. Two
            # things must not survive into the next start. Its `pending` is cleared
            # HERE and only here -- the one branch that reported the failure --
            # because otherwise an unreachable index turns one Update click into
            # a modal error and a missing menu at EVERY start, forever, with a
            # working install sitting in the target dir and no way back but
            # hand-editing JSON. They can re-request from the same surface.
            if upgrade:
                try:
                    cls._settle_pending(target, "update")
                except Exception as error:
                    print(f"[tentacle] could not clear the pending verb: {error}")
            # ...and an install that is already importable still gets to run.
            if cls.is_installed(host):
                try:
                    cls.launch(host)
                except Exception as error:
                    print(f"[tentacle] could not launch the existing install: {error}")

        def start():
            cls._feedback_begin(host, upgrade)
            cls._worker.start()
            cls._poll(host, finish)

        if host == "maya":
            # userSetup.py runs before Maya's UI exists: the progress window and the QTimer
            # that finishes the job need the idle loop, so start on it (immediate from a drop).
            from maya.utils import executeDeferred

            executeDeferred(start)
        else:
            start()

    @classmethod
    def _poll(cls, host, finish):
        """Call *finish* on the main thread once the worker is done."""
        ticks = {"n": 0}

        def tick():
            ticks["n"] += 1
            if cls._worker.is_alive():
                cls._feedback_tick(host, ticks["n"])
                return True
            finish()
            return False

        if host == "blender":
            import bpy

            def blender_tick():
                return cls.POLL_INTERVAL if tick() else None

            # persistent: a start that opens a .blend (a double-clicked scene) loads it
            # AFTER register() -- and a file load drops every non-persistent timer
            # (measured on 5.1.2), so the install finished with no report and no launch.
            bpy.app.timers.register(
                blender_tick, first_interval=cls.POLL_INTERVAL, persistent=True
            )
            return
        try:
            from PySide6 import QtCore
        except ImportError:  # Maya < 2025 is below our floor, but never crash on it
            from PySide2 import QtCore  # type: ignore

        timer = QtCore.QTimer()
        timer.setInterval(int(cls.POLL_INTERVAL * 1000))

        def qt_tick():
            if not tick():
                timer.stop()
                cls._timer = None

        timer.timeout.connect(qt_tick)
        cls._timer = timer
        timer.start()

    # ------------------------------------------------------------------ host feedback
    @staticmethod
    def _ui(action):
        """Run a host-UI call as best effort: feedback must never break the install itself."""
        try:
            return action()
        except Exception:
            return None

    @classmethod
    def _say(cls, host, message, error=False):
        """Print *message* and echo it in the host UI (in-view / dialog / popup).

        Headless, the print is all there is: a ``popup_menu`` with no window is a NATIVE
        access violation in ``blender --background`` (measured), which no ``try`` catches.

        Blender's popup always goes out on a timer. It needs a window, and ``register()``
        at start has none: measured on 5.1.2 it raised 'context "window" is None' there,
        so the report of a pending uninstall completed at start reached only the system
        console Windows hides. A timer callback has one (the popup renders, measured by
        screenshot), and ``persistent`` keeps it through the .blend a start may open.
        """
        print(f"[tentacle] {message}")
        if cls.headless(host):
            return
        if host == "blender":

            def popup():
                import bpy

                # Every line, not the first: a failure's reason is on its second line.
                lines = [line[:200] for line in message.splitlines() if line.strip()][
                    :8
                ]

                def draw(menu, _ctx):
                    for line in lines:
                        menu.layout.label(text=line)

                bpy.context.window_manager.popup_menu(
                    draw, title="Tentacle", icon="ERROR" if error else "INFO"
                )

            def deferred():
                cls._ui(popup)
                return None  # one shot

            def schedule():
                import bpy

                bpy.app.timers.register(deferred, first_interval=0.1, persistent=True)

            cls._ui(schedule)
        elif host == "maya":
            from maya import cmds
            from maya.utils import executeDeferred

            def show():
                if error:
                    return cmds.confirmDialog(
                        title="Tentacle",
                        message=message[:1500],
                        button=["OK"],
                        icon="critical",
                    )
                return cmds.inViewMessage(
                    amg=f"<hl>{message}</hl>",
                    pos="topCenter",
                    fade=True,
                    fadeStayTime=4000,
                )

            # Deferred: userSetup.py runs before the UI exists, and a message from there
            # would be lost; on idle it lands in the viewport that is up by then.
            executeDeferred(lambda: cls._ui(show))

    @classmethod
    def _feedback_begin(cls, host, upgrade):
        verb = "Updating" if upgrade else "Installing"
        message = f"{verb} tentacle - a minute or so, first start only..."
        print(f"[tentacle] {message}")
        if host == "blender":
            cls._reveal_console()
        elif host == "maya":
            from maya import cmds

            cls._ui(
                lambda: cmds.progressWindow(
                    title="Tentacle",
                    status=message,
                    maxValue=100,
                    isInterruptable=False,
                )
            )

    @classmethod
    def _feedback_tick(cls, host, n):
        if host == "maya":
            from maya import cmds

            cls._ui(lambda: cmds.progressWindow(edit=True, progress=n % 100))
        elif host == "blender":
            cls._ui(cls._redraw_blender_prefs)

    @classmethod
    def _feedback_end(cls, host, upgrade, outcome):
        if host == "maya":
            from maya import cmds

            cls._ui(lambda: cmds.progressWindow(endProgress=True))
        elif host == "blender":
            cls._ui(cls._redraw_blender_prefs)
        error = outcome.get("error")
        if error is None:
            done = "updated" if upgrade else "installed"
            if upgrade and not outcome.get("pins"):
                done = "already up to date"
            # A key the user persisted earlier outranks the default, so name the default as such.
            cls._say(
                host,
                f"Tentacle {done} - hover the viewport and hold the activation key (Z by default)",
            )
        else:
            try:
                python = cls.python_exe(host)
            except RuntimeError:  # the reason itself, already in *error*
                python = f"{host.capitalize()}'s Python"
            cls._say(
                host,
                f"Tentacle could not be {'updated' if upgrade else 'installed'}:\n{error}\n\n"
                f"Check that {python} can reach PyPI (firewall / proxy), then try again.",
                error=True,
            )

    @staticmethod
    def _redraw_blender_prefs():
        """Repaint the Preferences editor so its "Installing..." line tracks the worker."""
        import bpy

        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "PREFERENCES":
                    area.tag_redraw()

    @staticmethod
    def _reveal_console():
        """Windows hides Blender's system console; show it so pip's progress is visible."""
        if os.name != "nt":
            return
        try:
            import ctypes

            handle = ctypes.windll.kernel32.GetConsoleWindow()
            if handle:
                ctypes.windll.user32.ShowWindow(handle, 5)  # SW_SHOW
        except Exception:
            pass

    # ------------------------------------------------------------------ Maya surface
    @classmethod
    def write_maya_module(cls, source, app_dir=None, version=None):
        """Register the user-owned Maya module that re-runs this file at every start.

        Writes ``<root>/scripts/<MAYA_STARTUP>.py`` (a copy of *source* -- see
        :attr:`MAYA_STARTUP` for why it is not the dropped file's name),
        ``<root>/scripts/userSetup.py`` (two lines that call :meth:`ensure_and_launch`) and
        ``<mod>`` with ``PYTHONPATH +:= site``. Idempotent: rerunning rewrites the same bytes.
        A copy left by installer 1.1 under the old name is removed. Returns the module root.

        The ``.mod`` names the root RELATIVE to itself (``../tentacle``). Maya never resolved
        the absolute path it used to carry once that path had a non-ASCII letter in it
        (measured on Maya 2025, a prefs dir named with accented letters ("é", "Å"), UTF-8
        .mod): such a user got a working first drop and no tentacle at any start after it.
        The relative form loaded there, with a space and plain alike, and it is pure ASCII.
        """
        root, mod = cls.maya_paths(app_dir, version)
        scripts = os.path.join(root, "scripts")
        os.makedirs(scripts, exist_ok=True)
        os.makedirs(os.path.join(root, "site"), exist_ok=True)
        os.makedirs(os.path.dirname(mod), exist_ok=True)

        def same(a, b):
            return os.path.normcase(os.path.abspath(a)) == os.path.normcase(
                os.path.abspath(b)
            )

        copy = os.path.join(scripts, f"{cls.MAYA_STARTUP}.py")
        if not same(source, copy):  # the module's own copy may be what was dropped
            shutil.copyfile(source, copy)
        legacy = os.path.join(scripts, "tentacle_installer.py")
        if os.path.isfile(legacy) and not same(source, legacy):
            try:
                os.remove(legacy)
            except OSError as error:
                print(
                    f"[tentacle] could not remove the old startup copy {legacy}: {error}"
                )
        with open(os.path.join(scripts, "userSetup.py"), "w", encoding="utf-8") as fh:
            fh.write(
                "# Written by tentacle_installer.py - starts tentacle in this Maya.\n"
                "# To remove it, drop tentacle_installer.py into the viewport and choose Uninstall.\n"
                f"import {cls.MAYA_STARTUP}\n"
                f"{cls.MAYA_STARTUP}.TentacleInstaller.ensure_and_launch('maya')\n"
            )
        relative = os.path.relpath(root, os.path.dirname(mod)).replace(os.sep, "/")
        with open(mod, "w", encoding="utf-8") as fh:
            fh.write(f"+ {cls.MAYA_MODULE} {bl_info['version'][0]}.0 {relative}\n")
            fh.write("PYTHONPATH +:= site\n")
        return root

    @classmethod
    def dropped(cls, source):
        """Maya drop hook body: first drop installs; a later drop asks Update / Uninstall.

        Refused while a provisioning runs (here or in another session): a second drop
        used to reach the dialog and could start a second pip into the same target.
        """
        # Captured BEFORE the module is written, because writing it is what makes
        # a re-drop look like a first drop forever: the .mod and scripts/userSetup.py
        # land here unconditionally, but the Update/Uninstall dialog used to be gated
        # on the install having SUCCEEDED. So exactly when provisioning can never
        # succeed -- no route to PyPI, or a Maya whose Python the wheel refuses --
        # every start re-ran the failing pip behind a modal error, and dropping the
        # file in again only retried it. Uninstall was unreachable, while the
        # userSetup.py just written tells the user verbatim to drop the file in and
        # choose Uninstall.
        root, mod = cls.maya_paths()
        site = os.path.join(root, "site")
        if cls._in_progress(site):
            cls._say(
                "maya",
                "Tentacle is still installing - wait for the progress window to close, "
                "then drop the file again",
            )
            return "busy"
        existed = os.path.isfile(mod) or os.path.isdir(root)
        cls.write_maya_module(source)
        version = cls.installed_version(site)
        if version is None and not cls.is_installed("maya") and not existed:
            cls.ensure_and_launch("maya")
            return "install"
        from maya import cmds

        message = cls._drop_message(root, version)
        choice = cls._ui(
            lambda: cmds.confirmDialog(
                title="Tentacle",
                message=message,
                # "Update" for a package that was never installed is the wrong verb.
                button=["Update" if version else "Install", "Uninstall", "Cancel"],
                defaultButton="Cancel",
                cancelButton="Cancel",
                dismissString="Cancel",
            )
        )
        verb = (choice or "Cancel").lower()
        if verb in cls.VERBS:
            cls.request("maya", verb)
        return verb

    @classmethod
    def _drop_message(cls, root, version):
        """What the re-drop dialog states about this machine before offering the verbs.

        *version* is what the module's own ``site`` records, so ``None`` means this
        module has nothing in it -- the drop just created it. Saying "Tentacle ? is
        installed in <root>" there invited an Uninstall that could only remove that
        empty shell, while the ``tentacle`` actually being imported (a checkout on
        ``PYTHONPATH``, a plain ``pip install tentacletk`` in the user site) is beyond
        this installer's reach and comes back at the next start.
        """
        if version:
            message = f"Tentacle {version} is installed in\n{root}"
        else:
            message = f"No packages of ours are installed in\n{root}"
        outside = cls._outside_origins("maya", os.path.join(root, "site"))
        if outside:
            found = "\n".join(
                f"    {name}: {os.path.dirname(origin)}"
                for name, origin in sorted(outside.items())
            )
            message += (
                "\n\nBut Maya imports ours from outside this module:\n"
                f"{found}\n\nUninstall cannot remove that copy - it has to go separately."
            )
        return message

    # ------------------------------------------------------------------ Blender surface
    @classmethod
    def register_blender_ui(cls, addon_name):
        """Build and register the add-on preferences (version, Update, Uninstall) lazily --
        ``bpy`` classes cannot exist at module level in a file Maya also imports."""
        import bpy

        cls._blender_addon = addon_name
        installer = cls

        class TENTACLE_OT_installer_update(bpy.types.Operator):
            bl_idname = "tentacle_installer.update"
            bl_label = "Update Tentacle"
            bl_description = "Upgrade tentacle to the latest release (applies at the next start if the menu is running)"

            def execute(self, _context):
                self.report({"INFO"}, installer.request("blender", "update"))
                return {"FINISHED"}

        class TENTACLE_OT_installer_uninstall(bpy.types.Operator):
            bl_idname = "tentacle_installer.uninstall"
            bl_label = "Uninstall Tentacle"
            bl_description = "Remove the packages this add-on installed, then the add-on (applies at the next start if the menu is running)"

            def execute(self, _context):
                self.report({"INFO"}, installer.request("blender", "uninstall"))
                return {"FINISHED"}

        class TentacleInstallerPreferences(bpy.types.AddonPreferences):
            bl_idname = addon_name

            def draw(self, _context):
                target = installer.target_dir("blender")
                manifest = installer.read_manifest(target)
                version = installer.installed_version(target)
                layout = self.layout
                unsupported = installer._unsupported("blender")
                if unsupported:
                    layout.label(text=unsupported, icon="ERROR")
                if installer._in_progress(target):
                    layout.label(
                        text="Installing tentacle... progress is in the system console",
                        icon="TIME",
                    )
                if manifest.get("pending"):
                    layout.label(
                        text=f"Pending: {manifest['pending']} - restart Blender to apply",
                        icon="INFO",
                    )
                layout.label(
                    text=f"tentacletk {version} in {target}"
                    if version
                    else "Not installed yet"
                )
                row = layout.row()
                row.operator("tentacle_installer.update", icon="FILE_REFRESH")
                row.operator("tentacle_installer.uninstall", icon="TRASH")

        classes = (
            TENTACLE_OT_installer_update,
            TENTACLE_OT_installer_uninstall,
            TentacleInstallerPreferences,
        )
        for klass in classes:
            bpy.utils.register_class(klass)
        cls._blender_ui = classes

    @classmethod
    def unregister_blender_ui(cls):
        import bpy

        for klass in reversed(cls._blender_ui):
            try:
                bpy.utils.unregister_class(klass)
            except Exception:
                pass
        cls._blender_ui = ()

    @classmethod
    def _remove_blender_addon(cls):
        """Have Blender forget this add-on: disable it (drops the preferences entry), delete
        its file, save preferences -- what ``preferences.addon_remove`` does, minus the operator,
        which needs an area to redraw and raises from a timer / at startup after doing the work.
        Directly when headless; on a timer from a running session (removing the add-on from
        inside its own operator would pull the rug out)."""
        name = cls._blender_addon
        if not name:
            return

        def remove():
            try:
                import bpy
                import addon_utils

                path = getattr(sys.modules.get(name), "__file__", None)
                addon_utils.disable(name, default_set=True)
                if path and os.path.isfile(path):
                    os.remove(path)
                if not getattr(bpy.app, "factory_startup", False):
                    cls._ui(bpy.ops.wm.save_userpref)
            except Exception as error:
                print(
                    f"[tentacle] could not remove the add-on entry ({error}); remove it in Preferences"
                )
            return None

        if cls.headless("blender"):
            remove()
        else:
            import bpy

            # persistent: a pending uninstall runs from register() at start, BEFORE a
            # .blend on the command line loads -- and a file load drops every
            # non-persistent timer (measured on 5.1.2). Dropped, the packages were gone but
            # the add-on stayed enabled, found nothing installed at the next start, and
            # reinstalled everything.
            bpy.app.timers.register(remove, first_interval=0.5, persistent=True)

    # ------------------------------------------------------------------ command line
    @classmethod
    def main(cls, argv=None):
        """``[install|update|uninstall]`` from a plain ``mayapy`` / ``blender --background`` run.

        Under mayapy this initializes Maya standalone itself, skipping ``userSetup.py`` so
        nothing of ours is imported first and the verb applies immediately.

        Returns the exit code: 0 done (or recorded for the next start), 1 failed -- an
        install that did not take included -- and 2 outside a DCC.
        """
        args = [
            a for a in (argv if argv is not None else sys.argv[1:]) if a in cls.VERBS
        ]
        verb = args[-1] if args else "install"
        host = cls.host()
        if host is None:
            print(__doc__.split("\n\n")[0])
            print(
                "Run it with mayapy or blender --background, or drop it into the DCC."
            )
            return 2
        unsupported = cls._unsupported(host) if verb != "uninstall" else None
        if unsupported:
            print(f"[tentacle] {unsupported}")
            return 1
        if host == "maya":
            from maya import cmds

            try:
                cmds.about(batch=True)
            except Exception:  # bare mayapy: not initialized yet
                os.environ["MAYA_SKIP_USERSETUP_PY"] = "1"
                import maya.standalone

                maya.standalone.initialize()
        if host == "maya" and verb == "install":
            cls.write_maya_module(os.path.abspath(__file__))
        if host == "blender" and verb == "install":
            # The add-on IS the launch hook: install and enable it; enabling runs register()
            # -> ensure_and_launch, which provisions (synchronously, headless).
            import bpy

            stem = os.path.splitext(os.path.basename(__file__))[0]
            bpy.ops.preferences.addon_install(
                filepath=os.path.abspath(__file__), overwrite=True
            )
            bpy.ops.preferences.addon_enable(module=stem)
            if getattr(bpy.app, "factory_startup", False):
                print(
                    "[tentacle] add-on enabled for this session only: --factory-startup "
                    "preferences are never saved (that would overwrite yours)"
                )
            else:
                bpy.ops.wm.save_userpref()
            if not cls.is_installed(host):  # enabling ran the install; it reported why
                print(
                    f"[tentacle] add-on {stem} is enabled, but tentacle did not install"
                )
                return 1
            print(f"[tentacle] add-on {stem} installed and enabled")
            return 0
        try:
            print(f"[tentacle] {cls.request(host, verb)}")
        except Exception as error:
            print(f"[tentacle] {verb} failed: {error}")
            return 1
        # A deployment script reads the exit code: an install that did not take is a failure.
        return 1 if verb == "install" and not cls.is_installed(host) else 0


# ------------------------------------------------------------------------------------------
# Host entry points -- each a thin delegator (Blender's add-on contract and Maya's drop hook
# both require module-level functions).
# ------------------------------------------------------------------------------------------
def register():
    """Blender add-on entry: preferences UI, then finish any pending verb / install / launch."""
    TentacleInstaller.register_blender_ui(__name__)
    TentacleInstaller.ensure_and_launch("blender")


def unregister():
    """Blender add-on teardown."""
    TentacleInstaller.unregister_blender_ui()
    TentacleInstaller.shutdown()


def onMayaDroppedPythonFile(*_args):  # noqa: N802 -- Maya's hook name
    """Maya drop hook: first drop installs and launches; later drops offer Update / Uninstall."""
    TentacleInstaller.dropped(os.path.abspath(__file__))


if __name__ == "__main__":
    sys.exit(TentacleInstaller.main())
