#!/usr/bin/env python3
"""OpenV821 Setup Wizard v0.1."""

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import setup_wizard_core as setup


TITLE = "OpenV821 Setup Wizard v0.1"
PAGES = ("Verify release", "Prepare kernel modules", "Configure spare SD card",
         "Deploy and verify", "Connect to the camera")


class Wizard:
    def __init__(self, root):
        self.root = root
        root.title(TITLE)
        root.minsize(640, 480)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.page = 0
        self.busy = False
        self.results = SimpleQueue()
        self.files = {}
        self.modules = {}
        self.key = None
        self.public = None
        self.tunnel = None
        self.cameras = {}
        self.destination = None
        self.release = tk.StringVar()
        self.checksum = tk.StringVar()
        self.module_mode = tk.StringVar(value="Stock modules")
        self.module_path = tk.StringVar()
        self.card = tk.StringVar()
        self.ssid = tk.StringVar()
        self.password = tk.StringVar()
        self.key_label = tk.StringVar(value="Choose or generate an Ed25519 key.")
        self.target = tk.StringVar()
        self.fingerprint = tk.StringVar()
        self.verification = tk.StringVar(value="Standard")
        self.verification.trace_add('write', self.clear_camera)
        self.target.trace_add("write", self.clear_camera)
        self.fingerprint.trace_add("write", self.clear_camera)
        self.status = tk.StringVar()
        self.heading = tk.StringVar()
        ttk.Label(root, textvariable=self.heading, font=("TkDefaultFont", 16),
                  padding=(20, 16)).pack(anchor="w")
        self.body = ttk.Frame(root, padding=(20, 0))
        self.body.pack(fill="both", expand=True)
        footer = ttk.Frame(root, padding=20)
        footer.pack(fill="x")
        ttk.Label(footer, textvariable=self.status, wraplength=580).pack(anchor="w", pady=(0, 8))
        self.back = ttk.Button(footer, text="Back", command=lambda: self.show(self.page - 1))
        self.back.pack(side="left")
        self.next = ttk.Button(footer)
        self.next.pack(side="right")
        self.show(0)

    def note(self, text):
        ttk.Label(self.body, text=text, wraplength=580, justify="left").pack(anchor="w", pady=(0, 10))

    def field(self, label, variable, browse=None, masked=False, readonly=False):
        ttk.Label(self.body, text=label).pack(anchor="w")
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(2, 9))
        entry = ttk.Entry(row, textvariable=variable, show="*" if masked else "",
                          state="readonly" if readonly else "normal")
        entry.pack(side="left", expand=True, fill="x")
        if browse:
            ttk.Button(row, text="Browse…", command=browse).pack(side="left", padx=(8, 0))

    def button(self, text, action):
        button = ttk.Button(self.body, text=text, command=action)
        button.pack(anchor="w", pady=(0, 6))
        return button

    def choose(self, variable, *, directory=False, **options):
        dialog = filedialog.askdirectory if directory else filedialog.askopenfilename
        value = dialog(parent=self.root, **options)
        if value:
            variable.set(value)
        return value

    def show(self, page):
        self.page = page
        self.heading.set(f"{page + 1} / {len(PAGES)}   {PAGES[page]}")
        self.status.set("")
        for widget in self.body.winfo_children():
            widget.destroy()
        self.back.configure(state="normal" if 0 < page < 4 else "disabled")
        builders = (self.release_page, self.modules_page, self.configure_page,
                    self.deploy_page, self.connect_page)
        label, action = builders[page]()
        self.next.configure(text=label, command=action, state="normal")

    def work(self, status, task, success):
        self.busy = True
        self.status.set(status)
        # Lock fields and navigation while the worker uses a snapshot of their values.
        widgets = [self.back, self.next]
        pending = list(self.body.winfo_children())
        while pending:
            widget = pending.pop()
            pending.extend(widget.winfo_children())
            if isinstance(widget, (ttk.Entry, ttk.Button, ttk.Combobox)):
                widgets.append(widget)
        states = [(widget, widget.cget("state")) for widget in widgets]
        for widget in widgets:
            widget.configure(state="disabled")

        def run():
            try:
                self.results.put((True, task()))
            except Exception as error:
                self.results.put((False, error))

        def poll():
            try:
                ok, result = self.results.get_nowait()
            except Empty:
                self.root.after(80, poll)
                return
            self.busy = False
            for widget, state in states:
                widget.configure(state=state)
            self.status.set("")
            if ok:
                success(result)
            else:
                self.error(result)

        Thread(target=run, daemon=True).start()
        self.root.after(80, poll)

    def error(self, error):
        messagebox.showerror(TITLE, str(error), parent=self.root)

    def release_page(self):
        self.note("Select the ZIP downloaded from OpenV821 and its published SHA-256. "
                  "Use a checksum obtained from the official release.")
        self.field("Release ZIP", self.release, self.choose_release, readonly=True)
        self.field("Expected SHA-256", self.checksum)
        self.button("Read checksum file…", self.choose_checksum)
        return "Verify ZIP", self.verify_release

    def choose_release(self):
        value = self.choose(self.release, filetypes=[("ZIP archives", "*.zip")])
        if value:
            self.checksum.set("")
            companion = Path(value + ".sha256")
            if companion.is_file():
                self.read_checksum(companion)

    def choose_checksum(self):
        value = filedialog.askopenfilename(parent=self.root, filetypes=[
            ("Checksums", "*.sha256"), ("All files", "*")])
        if value:
            self.read_checksum(Path(value))

    def read_checksum(self, path):
        try:
            with path.open(encoding="utf-8-sig") as source:
                line = source.readline(4096).strip()
            fields = line.split(maxsplit=1)
            if not fields or (len(fields) == 2 and self.release.get()
                              and fields[1].lstrip("*") != Path(self.release.get()).name):
                raise ValueError("The checksum file does not name the selected ZIP.")
            self.checksum.set(fields[0])
        except (OSError, ValueError) as error:
            self.error(error)

    def verify_release(self):
        if not self.release.get():
            self.error("Select a release ZIP.")
            return
        path, checksum = Path(self.release.get()), self.checksum.get()
        self.work("Verifying release ZIP and all member hashes…",
                  lambda: setup.release_files(path, checksum), self.release_ready)

    def release_ready(self, files):
        self.files = files
        self.show(1)

    def modules_page(self):
        self.note("Use files from your own matching stock firmware. Original firmware "
                  "requires unsquashfs. For patched modules, choose the folder containing both .ko files.")
        ttk.Label(self.body, text="Module source").pack(anchor="w")
        modes = ttk.Combobox(self.body, textvariable=self.module_mode, state="readonly",
                             values=("Stock modules", "Original firmware", "Patched modules"))
        modes.pack(anchor="w", pady=(2, 9))
        modes.bind("<<ComboboxSelected>>", lambda event: self.module_path.set(""))
        self.field("Source path", self.module_path, self.choose_modules, readonly=True)
        return "Prepare modules", self.verify_modules

    def choose_modules(self):
        self.choose(self.module_path, directory=self.module_mode.get() != "Original firmware")

    def verify_modules(self):
        if not self.module_path.get():
            self.error("Select a module source path.")
            return
        mode, path = self.module_mode.get(), Path(self.module_path.get())
        self.work("Validating and preparing both kernel modules…",
                  lambda: setup.prepare_modules(mode, path), self.modules_ready)

    def modules_ready(self, modules):
        self.modules = modules
        self.show(2)

    def configure_page(self):
        self.note("Select the root of a mounted spare FAT32 card. Use a card separate "
                  "from your running or stability-test camera.")
        self.field("Spare SD card root", self.card,
                   lambda: self.choose(self.card, directory=True), readonly=True)
        self.field("2.4 GHz Wi-Fi SSID", self.ssid)
        self.field("WPA2 passphrase", self.password, masked=True)
        ttk.Label(self.body, textvariable=self.key_label, wraplength=580).pack(anchor="w", pady=(0, 6))
        keys = ttk.Frame(self.body)
        keys.pack(anchor="w")
        ttk.Button(keys, text="Generate key…", command=lambda: self.choose_key(None)).pack(side="left")
        ttk.Button(keys, text="Use existing key…", command=self.select_key).pack(side="left", padx=8)
        return "Review", self.review

    def select_key(self):
        value = filedialog.askopenfilename(title="Select your Ed25519 private key",
                                           parent=self.root)
        if value:
            self.choose_key(Path(value))

    def choose_key(self, key):
        try:
            if self.card.get():
                card = Path(self.card.get()).resolve(strict=True)
                candidate = (key or Path.home()).resolve(strict=True)
                if candidate.is_relative_to(card):
                    raise ValueError("Keep the operator private key on the host computer.")
        except (OSError, ValueError) as error:
            self.error(error)
            return
        self.work("Use the launch terminal if OpenSSH prompts for a key passphrase.",
                  lambda: setup.operator_key(key), self.key_ready)

    def key_ready(self, result):
        self.key, self.public = result
        self.key_label.set(f"Operator key · {self.key}")

    def review(self):
        try:
            if not self.card.get() or self.key is None:
                raise ValueError("Select a spare card and an operator key.")
            card = Path(self.card.get())
            if self.key.is_relative_to(card):
                raise ValueError("Keep the operator private key on the host computer.")
            identity = setup.volume_identity(card)
            setup.wifi_files(self.ssid.get(), self.password.get())
        except (OSError, ValueError) as error:
            self.error(error)
            return
        self.destination = card, identity
        self.show(3)

    def deploy_page(self):
        card, (identifier, label) = self.destination
        self.note(f"Spare SD card\n{card}    {label}    [{identifier}]")
        self.note(f"Wi-Fi network\n{self.ssid.get()}")
        self.note(f"Operator key\n{self.key}")
        self.note("Deployment adds OpenV821 files to the existing filesystem and reads "
                  "every file back. The card must be free of OpenV821 deployment files.")
        return "Deploy to spare card…", self.confirm_deploy

    def confirm_deploy(self):
        card, (identifier, label) = self.destination
        if not messagebox.askyesno(
            TITLE, f"Deploy to this spare SD card?\n\n{card}\n{label} [{identifier}]\n\n"
                   "Confirm that this is the spare card you intend to use.",
            default="no", parent=self.root,
        ):
            return
        payload = self.files | self.modules | setup.wifi_files(self.ssid.get(), self.password.get())
        payload["authorized_keys"] = self.public
        self.work("Writing and verifying the spare card…",
                  lambda: setup.deploy(card, self.destination[1], payload),
                  lambda _: self.deploy_ready(len(payload)))

    def deploy_ready(self, count):
        self.password.set("")
        self.modules.clear()
        self.show(4)
        self.status.set(f"Verified all {count} deployed files.")

    def connect_page(self):
        self.note("Safely eject the card, insert it into the intended test camera while powered "
                  "off, then boot and allow time for Wi-Fi and DHCP.")
        self.field("Camera IP or private subnet (blank scans the active LAN)", self.target)
        ttk.Label(self.body, text="SSH host verification").pack(anchor="w")
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(2, 9))
        mode = ttk.Combobox(row, textvariable=self.verification, state="readonly", width=10,
                            values=("Standard", "Strict"))
        mode.pack(side="left")
        self.fingerprint_entry = ttk.Entry(row, textvariable=self.fingerprint)
        self.fingerprint_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.fingerprint_entry.configure(state="normal" if self.verification.get() == "Strict"
                                         else "disabled")
        ttk.Label(self.body, text="Strict mode requires a previously verified SHA256 fingerprint.",
                  wraplength=580).pack(anchor="w", pady=(0, 8))
        self.button("Discover cameras", self.discover)
        table = ttk.Frame(self.body)
        table.pack(fill="both", expand=True, pady=(2, 0))
        self.camera_list = ttk.Treeview(table, columns=("ip", "fingerprint", "trust"),
                                        show="headings", selectmode="browse", height=4)
        for column, label, width in (("ip", "IP address", 105),
                                     ("fingerprint", "Ed25519 host fingerprint", 350),
                                     ("trust", "Trust status", 120)):
            self.camera_list.heading(column, text=label)
            self.camera_list.column(column, width=width, stretch=column == "fingerprint")
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.camera_list.yview)
        self.camera_list.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.camera_list.pack(side="left", fill="both", expand=True)
        return "Open dashboard", self.connect

    def clear_camera(self, *_):
        self.cameras.clear()
        if self.page == 4:
            self.camera_list.delete(*self.camera_list.get_children())
            self.fingerprint_entry.configure(state="normal" if self.verification.get() == "Strict"
                                             else "disabled")
            self.status.set("Select Discover cameras to refresh the results.")

    def expected_fingerprint(self):
        return self.fingerprint.get() if self.verification.get() == "Strict" else None

    def discover(self):
        target, fingerprint = self.target.get(), self.expected_fingerprint()
        self.clear_camera()
        self.work("Looking for OpenV821 SSH services on ports 2222 and 2223…",
                  lambda: setup.discover(target, fingerprint), self.cameras_ready)

    def cameras_ready(self, cameras):
        for camera in cameras:
            self.cameras[camera.host] = camera
            self.camera_list.insert("", "end", iid=camera.host,
                                    values=(camera.host, camera.fingerprint, camera.status))
        if any(camera.status == setup.CHANGED_HOST for camera in cameras):
            self.status.set("Warning: a saved SSH host key changed. Connections to flagged addresses are blocked.")
        elif cameras:
            self.status.set("Select your camera, then open its dashboard.")
        elif self.expected_fingerprint() is not None:
            self.status.set("No OpenV821 camera matched the supplied fingerprint.")
        else:
            self.status.set("No OpenV821 SSH services found. Check Wi-Fi or enter the camera's DHCP address.")

    def connect(self):
        selected = self.camera_list.selection()
        if not selected or selected[0] not in self.cameras:
            self.error("Discover cameras and select the intended IP address first.")
            return
        camera = self.cameras[selected[0]]
        if camera.status == setup.CHANGED_HOST:
            self.error(f"The saved SSH host key for {camera.host} changed. Connection blocked.")
            return
        confirmed = camera.status == setup.NEW_HOST
        if confirmed and not messagebox.askyesno(
            TITLE, f"Trust this camera on first use?\n\nIP address: {camera.host}\n"
                   f"Ed25519 fingerprint:\n{camera.fingerprint}\n\n"
                   "Confirm this is the camera you intend to connect to. "
                   "The wizard will save this host key for future connections.",
            default="no", parent=self.root,
        ):
            return
        fingerprint = self.expected_fingerprint()

        def start_tunnel():
            host_key = setup.trust_camera(camera, fingerprint, confirmed=confirmed)
            if self.tunnel is not None:
                setup.stop_tunnel(self.tunnel)
                self.tunnel = None
            return setup.open_tunnel(camera.host, host_key, self.key, self.files[setup.DASHBOARD])

        self.work("Opening the SSH tunnel. Respond to any passphrase prompt in the launch terminal.",
                  start_tunnel, lambda result: self.tunnel_ready(result, camera))

    def tunnel_ready(self, result, camera):
        self.tunnel, url = result
        # Keep the trust result current if the user opens the dashboard again.
        if camera.host in self.cameras:
            self.cameras[camera.host] = setup.Camera(camera.host, camera.key, setup.TRUSTED_HOST)
            self.camera_list.set(camera.host, "trust", setup.TRUSTED_HOST)
        self.status.set(f"Dashboard ready at {url}   Keep the wizard open to retain the tunnel.")
        webbrowser.open(url)

    def close(self):
        if self.busy:
            messagebox.showinfo(TITLE, "Finish the current step before closing the wizard.",
                                parent=self.root)
            return
        if self.tunnel is not None:
            setup.stop_tunnel(self.tunnel)
        self.root.destroy()


def main():
    root = tk.Tk()
    Wizard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
