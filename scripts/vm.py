"""Boot a disposable QEMU/KVM VM from a cloud image (overlay disk, cloud-init over HTTP)
and run commands over ssh.

Users: 'op' (passwordless sudo) and 'dev' (no sudo), both with keys from vm/keys. The
first NIC is QEMU user-mode networking for ssh; `extra` appends QEMU arguments, such as
a second NIC on a host tap device.
"""

import http.server
import shlex
import socket
import subprocess
import threading
import time
from collections.abc import Iterable
from functools import partial
from pathlib import Path
from typing import cast, final, override

ROOT = Path(__file__).resolve().parent.parent / "vm"
KEY = ROOT / "keys/id_ed25519"
SSH_OPTIONS = [
    "-q",
    "-i",
    str(KEY),
    "-o",
    "StrictHostKeyChecking=no",
    "-o",
    "UserKnownHostsFile=/dev/null",
    "-o",
    "BatchMode=yes",
]

USER_DATA = """#cloud-config
users:
  - name: op
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys: [{key}]
  - name: dev
    shell: /bin/bash
    ssh_authorized_keys: [{key}]
ssh_pwauth: false
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return cast(int, s.getsockname()[1])


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    @override
    def log_message(self, format: str, *args: object) -> None:
        pass


@final
class VM:
    def __init__(
        self,
        name: str,
        image: Path,
        forwards: Iterable[int] = (),
        memory: int = 4096,
        disk: str = "30G",
        smp: int = 4,
        extra: Iterable[str] = (),
    ) -> None:
        self.dir = ROOT / "run" / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.disk = self.dir / "disk.qcow2"
        self.ssh_port = free_port()
        self.forwards = {g: free_port() for g in forwards}
        if not self.disk.exists():
            _ = subprocess.run(
                [
                    "qemu-img",
                    "create",
                    "-q",
                    "-f",
                    "qcow2",
                    "-F",
                    "qcow2",
                    "-b",
                    str(image),
                    str(self.disk),
                    disk,
                ],
                check=True,
            )
        seed = self.dir / "seed"
        seed.mkdir(exist_ok=True)
        _ = (seed / "user-data").write_text(
            USER_DATA.format(key=(KEY.with_suffix(".pub")).read_text().strip())
        )
        _ = (seed / "meta-data").write_text(
            f"instance-id: {name}\nlocal-hostname: {name}\n"
        )
        _ = (seed / "vendor-data").write_text("")
        handler = partial(QuietHandler, directory=str(seed))
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        fwd = ",".join(
            [f"hostfwd=tcp:127.0.0.1:{self.ssh_port}-:22"]
            + [f"hostfwd=tcp:127.0.0.1:{h}-:{g}" for g, h in self.forwards.items()]
        )
        self.pidfile = self.dir / "qemu.pid"
        self.args = [
            "sudo",
            "-n",
            "qemu-system-x86_64",
            "-enable-kvm",
            "-machine",
            "q35",
            "-cpu",
            "host",
            "-m",
            str(memory),
            "-smp",
            str(smp),
            "-display",
            "none",
            "-daemonize",
            "-pidfile",
            str(self.pidfile),
            "-serial",
            f"file:{self.dir / 'serial.log'}",
            "-drive",
            f"file={self.disk},if=virtio,format=qcow2",
            "-nic",
            f"user,model=virtio-net-pci,{fwd}",
            "-smbios",
            f"type=1,serial=ds=nocloud;s=http://10.0.2.2:{self.httpd.server_port}/",
            *extra,
        ]
        self.start()

    def start(self):
        _ = subprocess.run(self.args, check=True)
        self.wait_ssh()

    def wait_ssh(self, timeout: int = 600) -> None:
        end = time.time() + timeout
        while time.time() < end:
            if self.run("op", "true", check_timeout=15) is not None and (
                self.run("op", "cloud-init status --wait >/dev/null 2>&1; echo ok")
                == "ok"
            ):
                return
            time.sleep(5)
        raise TimeoutError(f"no ssh on {self.dir}")

    def run(
        self, user: str, script: str, check_timeout: int | None = None
    ) -> str | None:
        cmd = [
            "ssh",
            *SSH_OPTIONS,
            "-p",
            str(self.ssh_port),
            "-o",
            "ConnectTimeout=10",
            f"{user}@127.0.0.1",
            "bash -lc " + shlex.quote(script),
        ]
        try:
            r = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=check_timeout or 1800,
            )
        except subprocess.TimeoutExpired:
            return None
        if check_timeout and r.returncode == 255:
            return None
        return (r.stdout + r.stderr).strip()

    def root(self, script: str) -> str | None:
        return self.run("op", "sudo bash -c " + shlex.quote(script))

    def reboot(self):
        """Reboot from inside, then wait for ssh. Returns without logging anyone in
        except the admin probe."""
        _ = self.run("op", "sudo systemctl reboot", check_timeout=10)
        time.sleep(15)
        self.wait_ssh()

    def stop(self):
        _ = self.run("op", "sudo systemctl poweroff", check_timeout=10)
        for _ in range(60):
            if (
                subprocess.run(
                    ["sudo", "-n", "test", "-e", f"/proc/{self.pid()}"], check=False
                ).returncode
                != 0
            ):
                break
            time.sleep(1)
        self.httpd.shutdown()

    def pid(self):
        return subprocess.run(
            ["sudo", "-n", "cat", str(self.pidfile)],
            check=False,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def __enter__(self):
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()
