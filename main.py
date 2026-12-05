"""Root web server entrypoint for cloud deployments (Railway / Railpack / Docker)."""

from __future__ import annotations

import os

from factory.server import serve_workbench


def main() -> None:
    port = int(os.environ.get("PORT", "8420"))
    serve_workbench(host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
