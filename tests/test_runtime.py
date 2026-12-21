import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest


REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "firmware/sd-card/FastIoT_factoryTest"
DEVICE_PATHS = re.compile(r"(?<![\w/])/(?:tmp|media|root|system|sys|var/run|dev/pts)(?=/|[\"\s]|$)")


@unittest.skipUnless(Path("/bin/sh").is_file(), "Requires a POSIX shell")
class RuntimeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = os.environ.copy()
        self.env["PATH"] = f"{self.root / 'bin'}:{self.env['PATH']}"
        self.env["TRACE"] = str(self.root / "trace")
        self.put("trace", "")
        for path in ("tmp", "media", "bin", "root", "dev/pts", "var/run"):
            (self.root / path).mkdir(parents=True, exist_ok=True)

    def put(self, name, text, executable=False):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        if executable:
            file.chmod(0o700)
        return file

    def mock(self, name, body):
        return self.put(name, "#!/bin/sh\n" + body + "\n", executable=True)

    def script(self, relative, target="command"):
        source = (SCRIPTS / relative).read_text()
        return self.put(target, DEVICE_PATHS.sub(lambda m: str(self.root) + m[0], source))

    def run_script(self, script, *args, env=None, body=None):
        return subprocess.run(
            ["/bin/sh", str(script), *args], input=body, text=True,
            env=self.env | (env or {}), capture_output=True, timeout=10,
        )

    def test_orientation_persistence_and_direction_only_remap(self):
        self.put("tmp/v821-www/token.txt", "fixture-token\n")
        self.mock("tmp/v821-ptzctl", 'printf "%s\\n" "$*" >> "$TRACE"')
        self.mock("bin/fsync", "exit 0")
        self.put("media/FastIoT_factoryTest/.fixture", "")
        script = self.script("www/cgi-bin/ptz")

        def send(command, token="fixture-token"):
            body = f"{token}\n{command}\n"
            return self.run_script(script, body=body, env={
                "REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(body)),
            })

        self.assertIn("normal,0,0", send("orientation:get").stdout)
        self.assertNotEqual(send("orientation:set:vertical,1,0", "wrong").returncode, 0)
        self.assertEqual(send("orientation:set:horizontal,1,0").returncode, 0)
        self.assertIn("horizontal,1,0", send("orientation:get").stdout)
        self.assertNotEqual(send("orientation:set:nope,1,0").returncode, 0)
        send("left")
        send("up")
        send("recall:home")
        self.assertEqual(send("orientation:set:normal,0,1").returncode, 0)
        send("left")
        send("up")
        self.assertEqual((self.root / "trace").read_text().splitlines(),
                         ["right", "up", "recall home", "left", "down"])
        settings = self.root / "media/FastIoT_factoryTest/image-orientation"
        self.assertEqual(settings.read_text(), "normal,0,1\n")
        self.mock("bin/fsync", "exit 1")
        self.assertNotEqual(send("orientation:set:rotate180,0,0").returncode, 0)
        self.assertEqual(settings.read_text(), "normal,0,1\n")

    def startup_fixture(self):
        dev = "media/FastIoT_factoryTest"
        for name in ("sp1405_mipi_30fps.ko", "vin_v4l2-wb.ko", "host_ed25519_key"):
            self.put(f"{dev}/{name}", "fixture")
        self.put(f"{dev}/wifi-ssid", "fixture-network\r\n")
        self.put(f"{dev}/wifi-passphrase", "local-fixture-only\r\n")
        self.put("media/authorized_keys", "fixture")
        self.mock("media/dropbear", """
printf '%s\n' "$*" >> "$TRACE"
if [ "${REBIND_FIXTURE:-0}" = 1 ]; then
    exec /bin/sleep 30
fi
kill -TERM "$PPID"
""")
        self.mock("media/dropbearkey", "exit 0")
        self.mock("media/scp", "exit 0")
        self.mock("bin/ifconfig",
                  'if [ "$1" = wlan0 ]; then printf "inet addr:192.0.2.7\n"; fi')
        for cmd in ("mount", "wifi", "ip", "rmmod"):
            self.mock(f"bin/{cmd}", "exit 0")
        for name in ("ptz-load.sh", "web-load.sh"):
            self.mock(f"{dev}/tools/{name}", "exit 0")
        self.mock("bin/insmod", """
case "$1:$SCENARIO" in
    */sp1405_mipi_30fps.ko:sensor-fails) exit 1 ;;
    */vin_v4l2-wb.ko:fallback|*/vin_v4l2-wb.ko:neither) exit 1 ;;
    */vin_v4l2.ko:neither|*/sunxi-ve.ko:video-fails) exit 1 ;;
esac
exit 0""")

    def test_module_provenance_and_scp_copy(self):
        self.startup_fixture()
        script = self.script("factory.sh")
        for scenario, expected in (
            ("patched", ("patched", "loaded")),
            ("fallback", ("stock-fallback", "loaded")),
            ("neither", ("unavailable", "unavailable")),
            ("sensor-fails", ("unavailable", "unavailable")),
            ("video-fails", ("patched", "unavailable")),
        ):
            with self.subTest(scenario=scenario):
                result = self.run_script(script, env={"SCENARIO": scenario})
                self.assertEqual(result.returncode, 0, result.stderr)
                isp, video = expected
                status = (self.root / "tmp/v821-module-status").read_text()
                self.assertEqual(status, f"isp={isp}\nvideo_engine={video}\n")
                self.assertIn(f"V821 ISP: {isp}", result.stdout)
                self.assertEqual((self.root / "tmp/scp").stat().st_mode & 0o777, 0o700)

    def test_ssh_listeners_rebind_after_dhcp_address_change(self):
        self.startup_fixture()
        self.mock("bin/ifconfig", r'''
[ "$1" = wlan0 ] || exit 0
count=0
if [ -f "$TRACE.ipcount" ]; then read count < "$TRACE.ipcount"; fi
count=$((count + 1))
printf '%s\n' "$count" > "$TRACE.ipcount"
case "$count" in
    1|2) printf 'inet addr:192.0.2.7\n' ;;
    3) ;;
    *) printf 'inet addr:192.0.2.8\n' ;;
esac''')
        self.mock("bin/sleep", r'''
if grep -q '192.0.2.7:2222' "$TRACE" && grep -q '192.0.2.7:2223' "$TRACE" &&
    grep -q '192.0.2.8:2222' "$TRACE" && grep -q '192.0.2.8:2223' "$TRACE"; then
    kill -TERM "$PPID"
fi
/bin/sleep .05''')
        result = self.run_script(self.script("factory.sh"), env={"SCENARIO": "patched", "REBIND_FIXTURE": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = (self.root / "trace").read_text()
        self.assertIn("-p 192.0.2.7:2222", trace)
        self.assertIn("-p 192.0.2.7:2223", trace)
        self.assertIn("-p 192.0.2.8:2222", trace)
        self.assertIn("-p 192.0.2.8:2223", trace)
        self.assertNotIn("0.0.0.0", trace)

    def test_ram_web_staging_and_token_regeneration(self):
        dev = "media/FastIoT_factoryTest"
        self.mock(f"{dev}/tools/v821-httpd", 'printf "%s\n" "$*" >> "$TRACE"')
        self.mock("tmp/dropbear", 'printf "%s\n" "$*" >> "$TRACE"')
        self.put(f"{dev}/www/index.html", "fixture dashboard")
        for name in ("ptz", "gpio", "mjpeg"):
            self.mock(f"{dev}/www/cgi-bin/{name}", "exit 0")
        script = self.script("tools/web-load.sh")
        for _ in range(2):
            result = self.run_script(script, "192.0.2.7")
            self.assertEqual(result.returncode, 0, result.stderr)
            web = self.root / "tmp/v821-www"
            token = (web / "token.txt").read_text()
            self.assertRegex(token.strip(), r"^[a-f0-9-]{36}$")
            if _ == 0:
                original = token
            else:
                self.assertNotEqual(token, original)
        self.assertTrue((web / "index.html").is_file())
        self.assertFalse((self.root / f"{dev}/www/token.txt").exists())
        for name in ("ptz", "gpio", "mjpeg"):
            self.assertEqual((web / f"cgi-bin/{name}").stat().st_mode & 0o777, 0o700)
        trace = (self.root / "trace").read_text()
        self.assertIn(f"-p 127.0.0.1:8080 -h {web}", trace)
        self.assertNotIn("2223", trace)

    def test_cgi_requires_a_readable_nonempty_token(self):
        self.mock("tmp/v821-ptzctl", 'printf "motion stub called\n" >> "$TRACE"')
        target = self.root / "tmp/v821-www/token.txt"
        target.parent.mkdir()
        gpio = self.script("www/cgi-bin/gpio", "gpio")
        ptz = self.script("www/cgi-bin/ptz", "ptz")
        for path in (gpio, ptz):
            with self.subTest(handler=path.name):
                target.unlink(missing_ok=True)
                for state in ("missing", "empty", "different", "valid"):
                    candidate = "fake-fixture"
                    if state == "empty":
                        target.write_text("")
                    elif state in ("different", "valid"):
                        target.write_text(candidate + "\n")
                    provided = {"missing": "", "empty": "", "different": "wrong", "valid": candidate}[state]
                    data = provided + "\nstatus\n"
                    result = self.run_script(path, env={
                        "REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(data)),
                    }, body=data)
                    if state == "valid":
                        self.assertEqual(result.returncode, 0, result.stderr)
                    else:
                        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual((self.root / "trace").read_text().count("motion stub called"), 1)

    def test_stop_request_reaches_active_worker_and_keeps_measured_position(self):
        self.put("tmp/v821-calibrate-origin", "2000 2000\n")
        self.put("media/FastIoT_factoryTest/tools/ptz-position", "ready 0 0\n")
        self.mock("tmp/v821-ptz", r'''
case "$1" in
    status)
        if [ -f "$TRACE.partial" ]; then
            printf 'X=2025 Y=2025 Flag=0\n'
        else
            printf 'X=2000 Y=2000 Flag=0\n'
        fi
        ;;
    move)
        : > "$TRACE.moving"
        while [ ! -f "$V821_PTZ_STOP_FILE" ]; do sleep .01; done
        : > "$TRACE.partial"
        exit 1
        ;;
    stop) exit 0 ;;
esac''')
        controller = self.script("tools/v821-ptzctl", "controller")
        core = self.script("tools/v821-ptzctl-core", "tmp/v821-ptzctl-core")
        core.chmod(0o700)
        move = subprocess.Popen(
            ["/bin/sh", str(controller), "goto", "50", "50"],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(100):
                if Path(self.env["TRACE"] + ".moving").exists():
                    break
                time.sleep(.01)
            else:
                self.fail("The motor fixture never started")
            stop = self.run_script(controller, "stop")
            self.assertEqual(stop.returncode, 0, stop.stderr)
            output, _ = move.communicate(timeout=5)
            self.assertNotEqual(move.returncode, 0)
            self.assertIn("STOPPED", output)
            state = self.root / "media/FastIoT_factoryTest/tools/ptz-position"
            self.assertEqual(state.read_text(), "ready 25 25\n")
            self.assertFalse((self.root / "tmp/v821-ptz-persist.lock").exists())
        finally:
            if move.poll() is None:
                move.kill()
                move.communicate(timeout=5)

    @unittest.skipUnless(shutil.which("cc"), "Requires a native C compiler")
    def test_motor_worker_stops_using_the_descriptor_it_already_holds(self):
        harness = self.put("motor-test.c", r'''
#define _DEFAULT_SOURCE
#define main ptz_main
#define open fixture_open
#define ioctl fixture_ioctl
#define close fixture_close
#include "v821-ptz.c"
#undef main
#undef open
#undef ioctl
#undef close

static int opened, moving, stopped;
static const char *request_path;

int fixture_open(const char *path, int flags, ...)
{
    if (strcmp(path, "/dev/motor") || flags != O_RDWR || opened++)
        abort();
    return 19;
}

int fixture_ioctl(int fd, unsigned long command, ...)
{
    if (fd != 19)
        abort();
    if (command == MOTOR_MOVE) {
        moving = 1;
        return 0;
    }
    if (command == MOTOR_STATUS && moving && !stopped) {
        FILE *request = fopen(request_path, "w");
        if (!request || fclose(request))
            abort();
        return 0;
    }
    if (command == MOTOR_STOP && moving && !stopped) {
        stopped = 1;
        return 0;
    }
    abort();
}

int fixture_close(int fd)
{
    if (fd != 19)
        abort();
    return 0;
}

int main(int argc, char **argv)
{
    char *command[] = {"v821-ptz", "move", "50", "50", NULL};
    if (argc != 2)
        return 1;
    request_path = argv[1];
    if (setenv("V821_PTZ_STOP_FILE", request_path, 1))
        return 1;
    return ptz_main(4, command) == 1 && opened == 1 && stopped == 1 ? 0 : 1;
}
''')
        program = self.root / "motor-test"
        subprocess.run(
            ["cc", "-Wall", "-Wextra", "-Werror", "-I", str(REPO / "src/ptz"),
             str(harness), "-o", str(program)], check=True, capture_output=True, text=True,
        )
        result = subprocess.run([str(program), str(self.root / "stop-file")],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ptz_bounds_and_preset_write_failures(self):
        self.mock("tmp/v821-ptz", """
case "$1" in
    status) printf 'X=2000 Y=2000 Flag=0\n' ;;
    *) printf '%s\n' "$*" >> "$TRACE" ;;
esac""")
        self.put("tmp/v821-calibrate-origin", "2000 2000\n")
        script = self.script("tools/v821-ptzctl-core")
        presets = self.root / "media/FastIoT_factoryTest/tools/ptz-presets"
        limits = self.run_script(script, "goto", "801", "0")
        self.assertNotEqual(limits.returncode, 0)
        self.assertEqual((self.root / "trace").read_text(), "")
        good = self.run_script(script, "save", "sample")
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual((presets / "sample").read_text(), "0 0\n")

        (presets / "directory").mkdir()
        bad = self.run_script(script, "save", "directory")
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn("Preset saved", bad.stdout)
        self.mock("bin/mv", "exit 1")
        failed = self.run_script(script, "save", "sample")
        self.assertNotEqual(failed.returncode, 0)
        self.assertNotIn("Preset saved", failed.stdout)
        self.assertEqual((presets / "sample").read_text(), "0 0\n")
        self.assertEqual(list(presets.glob(".preset.*")), [])


if __name__ == "__main__":
    unittest.main()
