"""Verified runtime staging and a recoverable SD state journal for bootstrap fixtures."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import zipfile

from prepare_modules import ROOT

LIMIT = 64 * 1024 * 1024
SIGNING_NAMESPACE = "openv821-update"
VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)-alpha")
SLOT = re.compile(r"runtime-[0-9a-f]{16}")


def version(value):
    match = VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError("Expected an alpha version identifier.")
    return tuple(map(int, match.groups()))


def runtime_paths():
    source = json.loads((ROOT / "firmware/deployment-manifest.json").read_bytes())
    return {entry["path"] for entry in source["baseline"] if entry["status"] == "included"}


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_bounded(path, limit):
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input exceeds the configured size limit.")
    return data


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def verify_signature(raw, detached, allowed_signers):
    with tempfile.TemporaryDirectory(prefix="openv821-signature-") as temp:
        signature = Path(temp) / "manifest.sig"
        signature.write_bytes(detached)
        result = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(allowed_signers), "-I", "openv821-release",
             "-n", SIGNING_NAMESPACE, "-s", str(signature)],
            input=raw, capture_output=True, timeout=10, check=False,
        )
    if result.returncode != 0:
        raise ValueError("Bundle signature is untrusted.")


def signed_manifest(bundle, allowed_signers, profile):
    entries = bundle.infolist()
    names = {item.filename for item in entries}
    if (len(entries) != len(names) or sum(item.file_size for item in entries) > LIMIT
            or any(item.is_dir() or stat.S_ISLNK(item.external_attr >> 16) for item in entries)
            or not {"manifest.json", "manifest.sig"} <= names
            or any(bundle.getinfo(name).file_size > 16384
                   for name in ("manifest.json", "manifest.sig"))):
        raise ValueError("Invalid bundle entries or size.")
    raw = bundle.read("manifest.json")
    detached = bundle.read("manifest.sig")
    verify_signature(raw, detached, allowed_signers)
    value = parse_manifest(raw, profile)
    if names != {"manifest.json", "manifest.sig"} | {f"payload/{name}" for name in value["files"]}:
        raise ValueError("Bundle has missing or unexpected runtime files.")
    return value, raw, detached


def parse_manifest(raw, profile):
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get("schema_version") != 1 or value.get("profile") != profile:
        raise ValueError("Bundle schema or compatibility profile mismatch.")
    version(value.get("version"))
    files = value.get("files")
    allowed = runtime_paths()
    if (not isinstance(files, dict) or files.keys() != allowed
            or any(not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{64}", item)
                   for item in files.values())):
        raise ValueError("Bundle has missing or unexpected runtime files.")
    return value


class Installer:
    def __init__(self, sd, profile, bundle, allowed_signers):
        self.sd = sd.resolve(strict=True)
        self.profile = profile
        self.bundle = bundle
        self.allowed_signers = allowed_signers

    @contextmanager
    def locked(self):
        fd = os.open(self.sd / ".openv821-install.lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def read(self):
        records = []
        journal_found = False
        for slot in range(2):
            path = self.sd / f"install-state-{slot}.json"
            try:
                with path.open("rb") as source:
                    raw = source.read(8193)
            except FileNotFoundError:
                continue
            journal_found = True
            try:
                if len(raw) > 8192:
                    continue
                item = json.loads(raw)
                state = item["state"]
                if (item["sha256"] == hashlib.sha256(json_bytes(state)).hexdigest()
                        and isinstance(state["generation"], int)
                        and state["generation"] >= 1
                        and all(record is None or (SLOT.fullmatch(record["slot"])
                                                   and version(record["version"]))
                                for record in (state["active"], state["previous"], state["pending"]))):
                    records.append(state)
            except (ValueError, TypeError, KeyError):
                continue
        if not records and journal_found:
            raise ValueError("Installation state is corrupt. Recover the card offline.")
        return max(records, key=lambda item: item["generation"], default={
            "generation": 0, "active": None, "previous": None, "pending": None,
        })

    def save(self, state):
        state["generation"] += 1
        path = self.sd / f'install-state-{state["generation"] % 2}.json'
        contents = json_bytes({"state": state, "sha256": hashlib.sha256(json_bytes(state)).hexdigest()})
        with tempfile.NamedTemporaryFile(dir=self.sd, prefix=".install-state-", delete=False) as output:
            temp = Path(output.name)
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.replace(temp, path)
            sync_directory(self.sd)
        finally:
            temp.unlink(missing_ok=True)

    def stage(self):
        if not self.profile:
            raise ValueError("Installation blocked by compatibility detection.")
        with self.locked():
            state = self.read()
            if state["pending"]:
                raise ValueError("Resolve the pending update before staging another.")
            return self._stage(state)

    def _stage(self, state):
        with self.bundle.open("rb") as source:
            if os.fstat(source.fileno()).st_size > LIMIT:
                raise ValueError("Bundle exceeds 64 MiB.")
            with zipfile.ZipFile(source) as bundle:
                manifest, raw, detached = signed_manifest(bundle, self.allowed_signers, self.profile)
                if state["active"] and version(manifest["version"]) <= version(state["active"]["version"]):
                    raise ValueError("The bundle is not newer than the active version.")
                size = sum(bundle.getinfo(f"payload/{name}").file_size for name in manifest["files"])
                if shutil.disk_usage(self.sd).free < size + 128 * 1024:
                    raise ValueError("Insufficient space on the card.")
                slot = f"runtime-{secrets.token_hex(8)}"
                folder = self.sd / slot
                folder.mkdir(mode=0o700)
                try:
                    for name, expected in manifest["files"].items():
                        self.copy_verified(bundle, folder, name, expected)
                    for name, data in (("manifest.json", raw), ("manifest.sig", detached)):
                        with (folder / name).open("xb") as item:
                            item.write(data)
                            item.flush()
                            os.fsync(item.fileno())
                    for directory, _, _ in os.walk(folder, topdown=False):
                        sync_directory(directory)
                    sync_directory(self.sd)
                except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
                    shutil.rmtree(folder)
                    raise

        state["pending"] = {"slot": slot, "version": manifest["version"]}
        self.save(state)
        return state

    @staticmethod
    def copy_verified(bundle, folder, name, expected):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with bundle.open(f"payload/{name}") as member, path.open("xb") as output:
            shutil.copyfileobj(member, output, length=65536)
            output.flush()
            os.fsync(output.fileno())
        with path.open("rb") as source:
            actual = hashlib.file_digest(source, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Payload digest mismatch for {name}.")

    def verify_slot(self, slot):
        folder = self.sd / slot["slot"]
        if folder.resolve() != folder:
            raise ValueError("Runtime slot moved outside the fixture directory.")
        raw, detached = [read_bounded(folder / name, 16384) for name in ("manifest.json", "manifest.sig")]
        verify_signature(raw, detached, self.allowed_signers)
        manifest = parse_manifest(raw, self.profile)
        if manifest["version"] != slot["version"]:
            raise ValueError("Runtime slot version changed.")
        for name, expected in manifest["files"].items():
            path = folder / name
            if not path.resolve().is_relative_to(folder):
                raise ValueError("Runtime slot contains an unexpected link.")
            with path.open("rb") as source:
                if (os.fstat(source.fileno()).st_size > LIMIT
                        or hashlib.file_digest(source, "sha256").hexdigest() != expected):
                    raise ValueError("Runtime slot payload failed verification.")
        return folder

    def resolve_pending(self, healthy, probe):
        with self.locked():
            state = self.read()
            pending = state["pending"]
            if not pending:
                raise ValueError("No pending runtime.")
            if healthy:
                if not probe(self.verify_slot(pending)):
                    raise ValueError("Pending runtime failed its health check.")
                state["previous"], state["active"] = state["active"], pending
            state["pending"] = None
            self.save(state)
            return state

    def rollback(self):
        with self.locked():
            state = self.read()
            if state["pending"] or not state["previous"]:
                raise ValueError("No eligible previous runtime.")
            self.verify_slot(state["previous"])
            state["active"], state["previous"] = state["previous"], state["active"]
            self.save(state)
            return state
