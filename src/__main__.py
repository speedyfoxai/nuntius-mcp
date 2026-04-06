import os
import sys


def main():
    mode = os.environ.get("NUNTIUS_MODE", "mcp").lower()

    if mode == "mcp":
        from src.server import serve
        serve()
    elif mode == "ui":
        import uvicorn
        from src.config import Config
        from src.ui.server import create_app
        cfg = Config.load()
        app = create_app()
        uvicorn.run(app, host=cfg.ui.host, port=cfg.ui.port)
    else:
        print(f"Unknown NUNTIUS_MODE={mode!r}. Use 'mcp' or 'ui'.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
