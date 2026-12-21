"""Run the C++ model/reconnect/stream suite through the optional PC relay."""

from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import threading
import os
from unittest.mock import patch
from fixture import Handler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from boer_pc import Media, Service, serve
from bridge import Bridge

if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as upstream:
        upstream.fail = True
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        with patch.dict(os.environ, {"BOER_BRIDGE_KEY": ""}):
            bridge = Bridge(f"http://127.0.0.1:{upstream.server_port}/v1")
        with serve(
            "127.0.0.1", 0, {"127.0.0.1"}, Service(Media(), bridge=bridge)
        ) as relay:
            threading.Thread(target=relay.serve_forever, daemon=True).start()
            subprocess.run(
                [sys.argv[1], f"http://127.0.0.1:{relay.server_port}/v1"],
                check=True,
                timeout=35,
            )
            relay.shutdown()
        upstream.shutdown()
