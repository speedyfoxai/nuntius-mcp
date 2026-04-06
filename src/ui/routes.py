from __future__ import annotations
import json
import os
import tempfile
import tomllib
import tomli_w
from pathlib import Path
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from src.config import Config

router = APIRouter()
TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")
CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "config.toml"
RUNS_LOG = Path(__file__).parent.parent.parent / "logs" / "runs.jsonl"


def _load_raw() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "rb") as f:
            return tomllib.load(f)
    return {}


def _save_raw(data: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write: write to temp file then rename to prevent partial reads
    with tempfile.NamedTemporaryFile("wb", dir=CONFIG_PATH.parent, delete=False, suffix=".tmp") as tmp:
        tomli_w.dump(data, tmp)
        tmp_path = tmp.name
    os.replace(tmp_path, CONFIG_PATH)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    runs = []
    if RUNS_LOG.exists():
        for line in RUNS_LOG.read_text().splitlines()[-50:]:
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    runs.reverse()
    return TEMPLATES.TemplateResponse("dashboard.html", {"request": request, "runs": runs})


@router.get("/models", response_class=HTMLResponse)
async def models_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    return TEMPLATES.TemplateResponse("models.html", {
        "request": request,
        "default": cfg.models.default,
        "aliases": cfg.models.aliases,
    })


@router.post("/models/save")
async def models_save(request: Request):
    form = await request.form()
    data = _load_raw()
    data.setdefault("models", {})
    data["models"]["default"] = form.get("default", "gpt")
    aliases = {}
    keys = [k for k in form.keys() if k.startswith("alias_name_")]
    for key in keys:
        idx = key.removeprefix("alias_name_")
        alias_name = form.get(key, "").strip()
        alias_value = form.get(f"alias_value_{idx}", "").strip()
        if alias_name and alias_value:
            aliases[alias_name] = alias_value
    data["models"]["aliases"] = aliases
    _save_raw(data)
    return RedirectResponse("/models", status_code=303)


@router.get("/tools", response_class=HTMLResponse)
async def tools_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    # Built-in tools only — MCP proxy tools are dynamic and not listed here
    all_tools = [
        "read_file", "write_file", "edit_file", "glob_files", "grep_content",
        "bash",
    ]
    return TEMPLATES.TemplateResponse("tools.html", {
        "request": request,
        "all_tools": all_tools,
        "enable_all": cfg.tools.enable_all,
        "allowed": cfg.tools.allowed,
    })


@router.post("/tools/save")
async def tools_save(request: Request):
    form = await request.form()
    data = _load_raw()
    enable_all = form.get("enable_all") == "on"
    allowed = [v for k, v in form.multi_items() if k == "allowed"]
    data["tools"] = {"enable_all": enable_all, "allowed": allowed}
    _save_raw(data)
    return RedirectResponse("/tools", status_code=303)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    cfg = Config.load(CONFIG_PATH)
    return TEMPLATES.TemplateResponse("settings.html", {"request": request, "cfg": cfg})


@router.post("/settings/save")
async def settings_save(
    ollama_url: str = Form(...),
    searxng_url: str = Form(...),
    max_iterations: int = Form(...),
    log_level: str = Form(...),
    ui_port: int = Form(...),
):
    data = _load_raw()
    data.setdefault("ollama", {})["base_url"] = ollama_url
    data.setdefault("searxng", {})["base_url"] = searxng_url
    data.setdefault("server", {})["max_iterations"] = max_iterations
    data["server"]["log_level"] = log_level
    data.setdefault("ui", {})["port"] = ui_port
    _save_raw(data)
    return RedirectResponse("/settings", status_code=303)
