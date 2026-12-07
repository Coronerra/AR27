"""Talk to a running Blender through Blender Lab's "MCP" add-on (1.0.3, GPL-3.0-or-later; blender.org/lab/mcp-server).

The add-on runs a small server inside Blender on localhost:9876 that executes the Python code it is sent and answers
with JSON. This is the client for it: no MCP server or other install needed on our side, just this file (standard
library only). Used by Claude to work in Russ's open Blender (request, 2026-12-07: "Aren't there tools out there for
you to control my blender?").

  python bridge.py "result = {'version': bpy.app.version_string}"
  python bridge.py --file script.py
Code runs in Blender's main thread with bpy imported; put what you want back in the dict `result`.
"""
import argparse
import json
import socket
import sys

HOST, PORT = "localhost", 9876


def run(code, host=HOST, port=PORT, timeout=120.0):
    """Execute code in Blender; returns the response dict (status ok / error, result, stdout, stderr)."""
    if "import bpy" not in code:
        code = "import bpy\n" + code
    msg = (json.dumps({"type": "execute", "code": code, "strict_json": False}) + "\0").encode("utf-8")
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(msg)
        buf = b""
        while not buf.endswith(b"\0"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    return json.loads(buf.rstrip(b"\0").decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("code", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()
    code = open(a.file, encoding="utf-8").read() if a.file else (a.code or "result = {'blender': bpy.app.version_string}")
    try:
        r = run(code, port=a.port)
    except OSError as e:
        print(f"Blender isn't answering on {HOST}:{a.port} ({e}). Is Blender open, the MCP add-on enabled and its "
              "server running (Preferences > Add-ons > MCP)?")
        return 2
    for k in ("stdout", "stderr"):
        if r.get(k):
            print(r[k], end="" if r[k].endswith("\n") else "\n", file=sys.stderr if k == "stderr" else sys.stdout)
    if r.get("status") == "error":
        print(r.get("message", ""), file=sys.stderr)
        return 1
    print(json.dumps(r.get("result", {}), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
