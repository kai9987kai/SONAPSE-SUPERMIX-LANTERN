"""LANTERN 2 · offline lab, replay interchange and research checks."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter

from .design import ARMS, DEV, FITS, HELD, HOME, LOADS, ROOT


def serve(port):
    # Fixed assets only. Never serve a directory, local paths, uploads or a remote origin.
    content = {"/": (HOME/"web/index.html").read_bytes(),
               "/classic": (ROOT/"web/index.html").read_bytes()}

    class Local(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.respond(False)

        def do_GET(self):
            self.respond(True)

        def respond(self, send):
            path = self.path.split("?", 1)[0]
            if path not in content:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content[path])))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if send:
                self.wfile.write(content[path])

        def log_message(self, fmt, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Local) as server:
        print(f"http://127.0.0.1:{server.server_port}/  ·  Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    actions = cmd.add_subparsers(dest="command", required=True)
    lab = actions.add_parser("lab", help="serve the standalone lab on loopback")
    lab.add_argument("--port", type=int, default=8795)
    actions.add_parser("hashes", help="check the immutable artifacts")
    actions.add_parser("smoke", help="quick parity and offline bundle checks")
    full = actions.add_parser("full", help="regenerate and compare all v2 results")
    full.add_argument("--workers", type=int, default=3, choices=range(1, 5))
    full.add_argument("--out", type=Path, help="separate replay output directory")
    case = actions.add_parser("case", help="run and optionally export a pair of missions")
    case.add_argument("--panel", default="primary", choices=("primary", "confirmation", "valid",
                                                             "stress", "practice", "sensitivity"))
    case.add_argument("--family", default=None, choices=DEV+HELD)
    case.add_argument("--mode", help="mixed, a stress mode or mask00..mask15 for sensitivity")
    case.add_argument("--index", default=18, type=int)
    case.add_argument("--fit", default=113, choices=FITS, type=int)
    case.add_argument("--load", default=4, choices=LOADS, type=int)
    case.add_argument("--a", default="P4", choices=ARMS)
    case.add_argument("--b", default="S3", choices=ARMS)
    case.add_argument("--tick", default=12, type=int)
    case.add_argument("--export", type=Path)
    check = actions.add_parser("verify", help="validate a JSON replay against Python and C")
    check.add_argument("file", type=Path)
    omissions = actions.add_parser("omissions", help="try every one- and two-signal loss on a replay")
    omissions.add_argument("file", type=Path, help="a replay, or an omission report with --verify")
    omissions.add_argument("--side", choices=("A", "B"), help="controller to test (default A)")
    omissions.add_argument("--verify", action="store_true", help="recompute a complete omission report")
    omissions.add_argument("--out", type=Path, help="write a report with every trial")
    omissions.add_argument("--trial", type=int, help="one-based trial to open as a branch")
    omissions.add_argument("--export", type=Path, help="write the selected trial as a JSON replay")
    args = cmd.parse_args()
    started = perf_counter()
    if args.command == "lab":
        serve(args.port)
        return
    if args.command == "omissions":
        from .omissions import command
        command(args)
    elif args.command in ("hashes", "smoke", "full"):
        from .reproduce import full, integrity, smoke
        if args.command == "full":
            full(args.workers, args.out)
        else:
            (smoke if args.command == "smoke" else integrity)()
    else:
        from .io import dumps, save
        from .replay import LIMIT, replay, show, verify_replay
        if args.command == "verify":
            with args.file.open("rb") as f:
                result = verify_replay(f.read(LIMIT+1))
        else:
            family = args.family or {"valid": "relay", "sensitivity": "switchyard"}.get(
                args.panel, "turntable")
            mode = args.mode or ("mask00" if args.panel == "sensitivity" else "mixed")
            config = dict(panel=args.panel, family=family, mode=mode, index=args.index,
                          fit=args.fit, load=args.load, A=args.a, B=args.b)
            result = replay(config, [], args.tick)
            if args.export:
                save(args.export, dumps(result[0]))
        show(result)
    print(f"{args.command} passed in {perf_counter()-started:.2f} s")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error
