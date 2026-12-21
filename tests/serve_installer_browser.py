"""Run the real installer fixture and bridge test HTTP over stdio when needed."""
import base64
from http.client import HTTPConnection
import json
import sys
from threading import Thread
import unittest

from test_installer_fixture import InstallerFixtureTest, PROFILE, SetupServer


def main():
    case = InstallerFixtureTest("test_health_rollback_and_older_version_rejection")
    case.setUp()
    try:
        case.build()
        if "--stage-failure" in sys.argv or "--rollback-history" in sys.argv:
            case.installer.stage()
            case.installer.resolve_pending(True, lambda slot: slot.is_dir())
            case.build("v0.2.1-alpha", corrupt="--stage-failure" in sys.argv)
            if "--rollback-history" in sys.argv:
                case.installer.stage()
                case.installer.resolve_pending(True, lambda slot: slot.is_dir())
                if "--invalid-rollback" in sys.argv:
                    previous = case.installer.read()["previous"]
                    slot = case.sd / previous["slot"]
                    next(path for path in slot.rglob("*") if path.is_file() and path.name not in ("manifest.json", "manifest.sig")).write_bytes(b"changed")
        supported = "--unsupported" not in sys.argv
        profile = PROFILE if supported else None
        state = "known-unqualified" if supported else "unknown-firmware"
        with SetupServer(0, case.installer, {"state": state, "profile": profile}) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            print(json.dumps({"origin": server.origin, "code": server.invite,
                              "public_key": case.key.with_suffix(".pub").read_text().strip()}),
                  flush=True)
            try:
                for line in sys.stdin:
                    request = json.loads(line)
                    headers = request["headers"]
                    if headers.pop("x-browser-fixture-origin", "") == "same":
                        headers["origin"] = server.origin
                    body = base64.b64decode(request["data"])
                    client = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                    try:
                        client.request(request["method"], request["path"], body, headers)
                        response = client.getresponse()
                        print(json.dumps({"id": request["id"], "status": response.status,
                                          "headers": dict(response.getheaders()),
                                          "data": base64.b64encode(response.read()).decode("ascii")}),
                              flush=True)
                    finally:
                        client.close()
            finally:
                server.shutdown()
                worker.join()
    finally:
        if not case.doCleanups():
            raise unittest.TestCase.failureException("Could not clean up test fixture")


if __name__ == "__main__":
    main()
