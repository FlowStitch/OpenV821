"""Offline preparation, card deployment, and OpenSSH integration for the wizard."""

import base64
import binascii
import ctypes
from dataclasses import dataclass
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import zipfile

from prepare_modules import PATCHES, ROOT, patched_modules, verify


FACTORY = "FastIoT_factoryTest"
STARTUP = f"{FACTORY}/factory.sh"
DASHBOARD = f"{FACTORY}/www/index.html"
ZIP_LIMIT = 64 * 1024 * 1024
SHA256 = r"[0-9a-fA-F]{64}"
PRIVATE_NETWORKS = tuple(map(ipaddress.IPv4Network, (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
)))


def release_files(path, checksum):
    """Return the allowlisted SD files from a locally verified release ZIP."""
    checksum = checksum.strip()
    if not re.fullmatch(SHA256, checksum):
        raise ValueError("Enter the complete 64-character SHA-256 digest.")
    with path.open("rb") as source:
        data = source.read(ZIP_LIMIT + 1)
    if len(data) > ZIP_LIMIT:
        raise ValueError("Release ZIP exceeds the 64 MiB limit.")
    verify(data, checksum.lower(), "Release ZIP")

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if (len({name.casefold() for name in names}) != len(entries)
                or sum(entry.file_size for entry in entries) > ZIP_LIMIT
                or any(entry.is_dir() or stat.S_ISLNK(entry.external_attr >> 16)
                       for entry in entries)):
            raise ValueError("Release ZIP contains duplicate, non-file, or oversized entries.")
        if "SHA256SUMS" not in names:
            raise ValueError("Release ZIP has no SHA256SUMS.")
        hashes = {}
        for line in archive.read("SHA256SUMS").decode("utf-8").splitlines():
            match = re.fullmatch(f"({SHA256})  (.+)", line)
            if not match or match[2] in hashes:
                raise ValueError("Invalid or duplicate SHA256SUMS entry.")
            hashes[match[2]] = match[1].lower()
        if hashes.keys() != names - {"SHA256SUMS"}:
            raise ValueError("SHA256SUMS does not cover every release file.")

        manifest = json.loads((ROOT / "firmware/deployment-manifest.json").read_bytes())
        allowed = {f"sd-card/{row['path']}" for row in manifest["baseline"]
                   if row["status"] == "included"}
        spec = json.loads(PATCHES.read_bytes())
        module_hashes = {f"sd-card/{FACTORY}/{row['output']}": row["patched_sha256"]
                         for row in spec["modules"]}
        sd_names = {name for name in hashes if name.startswith("sd-card/")}
        if sd_names not in (allowed, allowed | module_hashes.keys()):
            raise ValueError("Release ZIP has an unsupported SD file layout.")

        payload = {}
        for name, expected in hashes.items():
            contents = archive.read(name)
            verify(contents, expected, name)
            if name in allowed:
                payload[name.removeprefix("sd-card/")] = contents
            elif name in module_hashes:
                verify(contents, module_hashes[name], name)
        if ("firmware/patches/modules.json" not in hashes
                or json.loads(archive.read("firmware/patches/modules.json")) != spec):
            raise ValueError("Release ZIP uses an unsupported module specification.")
        return payload


def prepare_modules(mode, path):
    spec = json.loads(PATCHES.read_bytes())
    if mode == "Patched modules":
        modules = {}
        for row in spec["modules"]:
            name = row["output"]
            contents = (path / name).read_bytes()
            verify(contents, row["patched_sha256"], name)
            modules[name] = contents
    elif mode == "Original firmware":
        if not shutil.which("unsquashfs"):
            raise ValueError("Original firmware requires unsquashfs on PATH. "
                             "You can also use matching stock or patched modules.")
        modules = patched_modules(spec, path, None)
    elif mode == "Stock modules":
        modules = patched_modules(spec, None, path)
    else:
        raise ValueError("Choose a module source.")
    return {f"{FACTORY}/{name}": contents for name, contents in modules.items()}


def wifi_files(ssid, password):
    files = {}
    for name, value, minimum, maximum, placeholder in (
        ("wifi-ssid", ssid, 1, 32, "REPLACE_WITH_YOUR_SSID"),
        ("wifi-passphrase", password, 8, 63, "REPLACE_WITH_YOUR_WIFI_PASSPHRASE"),
    ):
        data = value.encode("utf-8")
        if (not minimum <= len(data) <= maximum or value == placeholder
                or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            raise ValueError(f"{name} must be {minimum}–{maximum} UTF-8 bytes "
                             "without control characters or template values.")
        files[f"{FACTORY}/{name}"] = data + b"\n"
    return files


def volume_identity(root):
    """Identify an existing FAT32 volume by its mount root and volume identity."""
    if root.resolve(strict=True) != root:
        raise ValueError("Select the card's actual mount root.")
    if os.name == "nt":
        from ctypes import wintypes

        if (root != Path(root.anchor) or not re.fullmatch(r"[A-Za-z]:\\", str(root))
                or root.drive.casefold() == os.environ.get("SystemDrive", "C:").casefold()):
            raise ValueError("Select the SD card drive root, such as E:\\.")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        drive_type = kernel.GetDriveTypeW
        drive_type.argtypes = [wintypes.LPCWSTR]
        drive_type.restype = wintypes.UINT
        if drive_type(str(root)) not in (2, 3):
            raise ValueError("Select a locally mounted SD card.")
        volume_info = kernel.GetVolumeInformationW
        volume_info.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
                                ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
                                ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD]
        volume_info.restype = wintypes.BOOL
        serial = wintypes.DWORD()
        label = ctypes.create_unicode_buffer(261)
        fs = ctypes.create_unicode_buffer(261)
        if not volume_info(str(root), label, len(label), ctypes.byref(serial),
                           None, None, fs, len(fs)):
            raise ctypes.WinError(ctypes.get_last_error())
        if fs.value != "FAT32":
            raise ValueError("Select a FAT32 SD card.")
        return (f"{serial.value:08X}", label.value or "Unlabeled")

    if root == Path(root.anchor):
        raise ValueError("Select the mount root of the SD card.")
    with open("/proc/self/mountinfo", "rb") as mounts:
        for row in mounts:
            before, after = row.split(b" - ", 1)
            mount_id, _, device, subdir, mountpoint, *_ = before.split()
            filesystem, source, *_ = after.split()
            mountpoint = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), mountpoint)
            if (mountpoint == os.fsencode(root) and filesystem == b"vfat"
                    and source.startswith(b"/dev/") and subdir == b"/"):
                return (os.fsdecode(mount_id + b":" + device), os.fsdecode(source))
    raise ValueError("Select the mount root of a VFAT SD card.")


def deploy(root, confirmed_identity, payload):
    """Create and hash-check every file, leaving existing card files alone."""
    def check_volume():
        if volume_identity(root) != confirmed_identity:
            raise ValueError("The selected volume changed. Confirm the destination again.")

    def write_new(relative, contents):
        path = root / relative
        with path.open("xb") as output:
            created.append(path)
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        verify(path.read_bytes(), hashlib.sha256(contents).hexdigest(), relative)

    check_volume()
    ordered = sorted(payload, key=lambda name: (name == STARTUP, name))
    directories = {parent for name in ordered for parent in Path(name).parents
                   if parent != Path(".")}
    occupied = {path.name.casefold() for path in root.iterdir()}
    for top in {Path(name).parts[0] for name in ordered}:
        if top.casefold() in occupied:
            raise ValueError(f"The card already contains {top}. Choose a spare card.")

    created = []
    try:
        for folder in sorted(directories, key=lambda path: (len(path.parts), path)):
            check_volume()
            path = root / folder
            path.mkdir()
            created.append(path)
        for name in ordered:
            check_volume()
            write_new(name, payload[name])
        check_volume()
        for name in ordered:
            verify((root / name).read_bytes(), hashlib.sha256(payload[name]).hexdigest(), name)
    except (OSError, ValueError):
        try:
            for path in reversed(created):
                check_volume()
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()
        except (OSError, ValueError) as cleanup:
            raise ValueError("Deployment failed and cleanup was incomplete. "
                             "Check the spare card before using it.") from cleanup
        raise


def openssh(tool):
    path = shutil.which(tool)
    if path is None:
        raise ValueError(f"Install OpenSSH and make {tool} available on PATH.")
    return path


def operator_key(existing):
    """Generate under the user's .ssh directory or derive an existing public key."""
    keygen = openssh("ssh-keygen")
    if existing is None:
        ssh_home = Path.home() / ".ssh"
        ssh_home.mkdir(mode=0o700, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="openv821-", dir=ssh_home))
        key = directory / "id_ed25519"
        try:
            subprocess.run([keygen, "-t", "ed25519", "-C", "OpenV821", "-f", str(key)],
                           check=True)
        except (OSError, subprocess.CalledProcessError):
            if not any(directory.iterdir()):
                directory.rmdir()
            raise ValueError("Key generation failed. Check the terminal.")
        public = key.with_suffix(".pub").read_bytes()
    else:
        key = existing.resolve(strict=True)
        if not key.is_file():
            raise ValueError("Select an existing Ed25519 private key file.")
        result = subprocess.run([keygen, "-y", "-f", str(key)], stdout=subprocess.PIPE)
        if result.returncode:
            raise ValueError("Could not read the selected private key. Check the terminal.")
        public = result.stdout

    fields = public.split()
    if len(fields) < 2 or fields[0] != b"ssh-ed25519":
        raise ValueError("Select an Ed25519 operator key.")
    return key, b" ".join(fields[:2]) + b"\n"


def local_subnet():
    """Find the on-link subnet of the workstation's default IPv4 interface."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            # UDP connect selects a source address without sending a packet.
            route.connect(("192.0.2.1", 9))
            local_ip = ipaddress.IPv4Address(route.getsockname()[0])
        if os.name == "nt":
            command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                       "Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | "
                       'ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" }']
        else:
            command = ["ip", "-o", "-4", "addr", "show", "up", "scope", "global"]
        output = subprocess.check_output(command, text=True, timeout=8)
        for value in re.findall(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}\b", output):
            interface = ipaddress.IPv4Interface(value)
            if interface.ip == local_ip:
                prefix = max(24, interface.network.prefixlen)
                return str(ipaddress.IPv4Network((local_ip, prefix), strict=False))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    raise ValueError("Could not determine the local subnet. Enter the camera's private "
                     "IPv4 address or your private subnet.")


def discovery_targets(value):
    target = value.strip() or local_subnet()
    try:
        network = ipaddress.IPv4Network(target, strict=True)
    except ValueError as error:
        raise ValueError("Enter a camera IPv4 address or a local subnet such as 192.168.1.0/24.") from error
    if network.prefixlen < 24 or not any(network.subnet_of(lan) for lan in PRIVATE_NETWORKS):
        raise ValueError("Use a private IPv4 address or a private subnet of /24 or smaller.")
    return [str(address) for address in network.hosts()]


NEW_HOST = "First use"
TRUSTED_HOST = "Trusted"
CHANGED_HOST = "Host key changed"
ED25519_HEADER = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"


@dataclass(frozen=True)
class Camera:
    host: str
    key: str
    status: str

    @property
    def fingerprint(self):
        digest = hashlib.sha256(base64.b64decode(self.key)).digest()
        return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")

    @property
    def known_hosts_line(self):
        return f"[{self.host}]:2223 ssh-ed25519 {self.key}\n"


def scan_host_keys(scanner, addresses, port):
    result = subprocess.run(
        [scanner, "-T", "2", "-p", str(port), "-t", "ed25519", *addresses],
        capture_output=True, text=True, timeout=20,
    )
    endpoints = {f"[{address}]:{port}": address for address in addresses}
    keys = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) != 3 or fields[0] not in endpoints or fields[1] != "ssh-ed25519":
            continue
        try:
            key = base64.b64decode(fields[2], validate=True)
        except binascii.Error:
            continue
        if key.startswith(ED25519_HEADER) and len(key) == len(ED25519_HEADER) + 32:
            canonical = base64.b64encode(key).decode("ascii")
            keys.setdefault(endpoints[fields[0]], set()).add(canonical)
    return keys


def host_record(host):
    address = ipaddress.IPv4Address(host)
    return Path.home() / ".ssh" / "openv821-known-hosts" / str(address)


def saved_host_key(host):
    try:
        return host_record(host).read_text(encoding="ascii")
    except FileNotFoundError:
        return None


def strict_fingerprint(fingerprint):
    if fingerprint is None:
        return None
    fingerprint = fingerprint.strip()
    if not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}=?", fingerprint):
        raise ValueError("Enter the previously verified Ed25519 SHA256 fingerprint.")
    return fingerprint.rstrip("=")


def discover(target, fingerprint=None):
    """Find matching Ed25519 keys on both OpenV821 SSH ports without trusting them."""
    expected = strict_fingerprint(fingerprint)
    addresses = discovery_targets(target)
    scanner = openssh("ssh-keyscan")
    dashboard = scan_host_keys(scanner, addresses, 2223)
    if not dashboard:
        return []
    shell = scan_host_keys(scanner, list(dashboard), 2222)
    candidates = []
    for host in addresses:
        web_keys = dashboard.get(host, set())
        if not web_keys:
            continue
        shell_keys = shell.get(host, set())
        saved = saved_host_key(host)
        observed = [Camera(host, key, CHANGED_HOST) for key in sorted(web_keys | shell_keys)]
        changed = next((camera for camera in observed if camera.known_hosts_line != saved), None)
        if saved is not None and changed is not None:
            candidates.append(changed)
        elif web_keys == shell_keys and len(web_keys) == 1:
            camera = Camera(host, next(iter(web_keys)), TRUSTED_HOST if saved else NEW_HOST)
            if expected is None or camera.fingerprint == expected:
                candidates.append(camera)
    return candidates


def trust_camera(camera, fingerprint=None, *, confirmed=False):
    """Return the exact key to pin after enforcing the saved key and first-use consent."""
    path = host_record(camera.host)
    key = camera.known_hosts_line
    saved = saved_host_key(camera.host)
    if camera.status == CHANGED_HOST or (saved is not None and saved != key):
        raise ValueError(f"The SSH host key for {camera.host} changed. Connection blocked. "
                         "Verify the camera's identity before changing the saved trust record.")
    expected = strict_fingerprint(fingerprint)
    if expected is not None and camera.fingerprint != expected:
        raise ValueError("The camera does not match the previously verified fingerprint.")
    if saved is not None:
        return key
    if not confirmed:
        raise ValueError("Accept this camera's host identity before connecting.")

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # Another wizard may have accepted a key since discovery. Never replace it.
        return trust_camera(camera, fingerprint)
    with os.fdopen(descriptor, "w", encoding="ascii", newline="\n") as record:
        record.write(key)
        record.flush()
        os.fsync(record.fileno())
    return key


def open_tunnel(host, host_key, identity, expected_dashboard):
    """Open a host-key-pinned, loopback-only tunnel and wait for the deployed page."""
    ssh = openssh("ssh")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="openv821-ssh-") as directory:
        known_hosts = Path(directory) / "known_hosts"
        known_hosts.write_text(host_key, encoding="ascii")
        process = subprocess.Popen([
            ssh, "-F", "none", "-i", str(identity), "-p", "2223", "-N",
            "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "UpdateHostKeys=no",
            "-o", f'UserKnownHostsFile="{known_hosts.as_posix()}"',
            "-o", "GlobalKnownHostsFile=none", "-o", "ExitOnForwardFailure=yes",
            "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=2",
            "-L", f"127.0.0.1:{port}:127.0.0.1:8080", f"root@{host}",
        ])
        try:
            deadline = time.monotonic() + 90
            while process.poll() is None and time.monotonic() < deadline:
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    connection.request("GET", "/index.html")
                    response = connection.getresponse()
                    if response.status == 200 and response.read(len(expected_dashboard) + 1) == expected_dashboard:
                        if process.poll() is None:
                            return process, f"http://127.0.0.1:{port}/"
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    connection.close()
                time.sleep(0.25)
            raise ValueError("The SSH tunnel did not serve the verified dashboard. "
                             "Check the terminal and camera startup.")
        except BaseException:
            stop_tunnel(process)
            raise


def stop_tunnel(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
