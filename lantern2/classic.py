"""Check every v1.0.0 blob, allowing only the two documented navigation/build additions."""
from .design import ROOT, HOME
from .io import digest, read

REVISION = "7dcc5c18b1aa2abe5f643ab247ca7e52cdecec5c"


def classic():
    inventory = read(HOME/"classic.json")
    if inventory["revision"] != REVISION or len(inventory["files"]) != 262:
        raise ValueError("unexpected v1 release")
    for path, expected in inventory["files"].items():
        raw = (ROOT/path).read_bytes()
        if path == "README.md":
            start, end = b"<!-- LANTERN2 BEGIN -->\n", b"<!-- LANTERN2 END -->\n"
            if raw.count(start) != 1 or raw.count(end) != 1 or raw.index(end) < raw.index(start):
                raise ValueError("unrecognized navigation addition")
            raw = raw[:raw.index(start)]+raw[raw.index(end)+len(end):]
        if path == ".gitignore":
            raw = raw.replace(b"/v2/native/build/\n", b"", 1)
        if path == "native/conformance.json":
            # The v1 Windows writer used CRLF. Its committed Git blob uses LF.
            raw = raw.replace(b"\r\n", b"\n")
        if digest(raw) != expected:
            raise ValueError("classic drift "+path)
    return len(inventory["files"])
