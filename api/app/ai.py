"""AI provider layer: one ChatClient over the OpenAI Chat Completions API for every provider (brief §28, issue #47).

Switching between a cloud API and the local Ollama model changes only config (ai_models.yaml). Every call:
secrets masked before the request (#49), JSON mode, Pydantic validation, one retry with the error fed back,
and a result that becomes one ai_run row (provider, model, prompt hash, usage, latency, cost; brief §29).
"""

import hashlib
import json
import os
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import httpx
import yaml
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.evidence import mask_secrets
from app.models import AiRun

__all__ = ["BaseModel", "ValidationError"]  # re-exported so callers define schemas against one import

REGISTRY_FILE = Path(__file__).with_name("ai_models.yaml")
RETRY = "Your reply was not valid: {error}. Reply again with one JSON object that follows the schema, nothing else."


class AIError(Exception):
    pass


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    pricing_url: str
    api_key_env: str | None = None
    base_url_env: str | None = None
    max_tokens_field: str = "max_tokens"  # OpenAI's current models take max_completion_tokens only
    on_machine: bool = False  # the model runs here: secrets keep their first characters; anywhere else, none
    extra: dict = field(default_factory=dict)

    def url(self) -> str:
        return (self.base_url_env and os.environ.get(self.base_url_env)) or self.base_url

    def key(self) -> str | None:
        if not self.api_key_env:
            return None
        if not (k := os.environ.get(self.api_key_env)):
            raise AIError(f"{self.api_key_env} is not set")
        return k


@dataclass(frozen=True)
class Model:
    id: str  # "provider/model"
    provider: str
    name: str  # what the provider calls it
    input_per_mtok: float
    output_per_mtok: float

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.input_per_mtok + completion_tokens * self.output_per_mtok) / 1_000_000


@dataclass(frozen=True)
class Registry:
    prices_as_of: str
    providers: dict[str, Provider]
    models: dict[str, Model]
    tiers: dict[str, str]

    def model(self, model_id: str) -> Model:
        return self.models[model_id]


@cache
def registry(path: Path = REGISTRY_FILE) -> Registry:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    providers = {n: Provider(name=n, **p) for n, p in raw["providers"].items()}
    models = {}
    for mid, m in raw["models"].items():
        prov, name = mid.split("/", 1)
        assert prov in providers, f"{mid}: unknown provider"
        models[mid] = Model(mid, prov, name, float(m["input"]), float(m["output"]))
    return Registry(str(raw["prices_as_of"]), providers, models, dict(raw["tiers"]))


def prompt_hash(messages: list[dict]) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def redact(messages: list[dict], full: bool = True) -> list[dict]:
    return [{**m, "content": mask_secrets(m["content"], full)[0]} for m in messages]


@dataclass
class Result[T]:
    task: str
    model: Model
    prompt_hash: str
    status: str = "error"  # ok | invalid (no valid output after the retry) | error (HTTP, timeout, refusal)
    output: T | None = None
    raw: str | None = None
    error: str | None = None
    attempts: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0

    @property
    def cost_usd(self) -> float:
        return self.model.cost(self.prompt_tokens, self.completion_tokens)


class ChatClient:
    def __init__(self, model: Model, http: httpx.Client | None = None, max_tokens: int = 400, timeout: float = 120):
        self.model = model
        self.provider = registry().providers[model.provider]
        self.http = http or httpx.Client(timeout=timeout)
        self.max_tokens = max_tokens

    def _post(self, messages: list[dict]) -> dict:
        headers = {"Authorization": f"Bearer {k}"} if (k := self.provider.key()) else {}
        body = {
            "model": self.model.name,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "temperature": 0,
            self.provider.max_tokens_field: self.max_tokens,
            **self.provider.extra,
        }
        r = self.http.post(f"{self.provider.url().rstrip('/')}/chat/completions", json=body, headers=headers)
        if r.status_code != 200:
            raise AIError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    def complete[T: BaseModel](
        self, messages: list[dict], schema: type[T], task: str, check: Callable[[T], None] | None = None
    ) -> Result[T]:
        messages = redact(messages, full=not self.provider.on_machine)
        res = Result[T](task=task, model=self.model, prompt_hash=prompt_hash(messages))
        self.provider.key()  # a missing key is a config error, not a failed call
        start = time.monotonic()
        try:
            for res.attempts in (1, 2):
                data = self._post(messages)
                usage = data.get("usage") or {}
                res.prompt_tokens += int(usage.get("prompt_tokens") or 0)
                res.completion_tokens += int(usage.get("completion_tokens") or 0)
                res.raw = (data["choices"][0]["message"].get("content") or "").strip()
                try:
                    out = schema.model_validate_json(res.raw)
                    if check:
                        check(out)
                except ValueError as e:  # ValidationError is a ValueError
                    res.status, res.error = "invalid", str(e)[:500]
                    messages = [
                        *messages,
                        {"role": "assistant", "content": res.raw},
                        {"role": "user", "content": RETRY.format(error=str(e)[:300])},
                    ]
                    continue
                res.status, res.output, res.error = "ok", out, None
                break
        except (AIError, httpx.HTTPError, KeyError, IndexError, TypeError) as e:
            res.status, res.error = "error", f"{type(e).__name__}: {e}"[:500]
        res.latency_ms = int((time.monotonic() - start) * 1000)
        return res


class FakeProvider(httpx.BaseTransport):
    """An httpx transport that answers chat completions from a queue (dicts are JSON bodies) and keeps the requests."""

    def __init__(self, replies: list):
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        r = self.replies.pop(0)
        return r if isinstance(r, httpx.Response) else httpx.Response(200, json=r)


def record(db: Session, res: Result, scan_id: uuid.UUID | None = None, finding_id: uuid.UUID | None = None) -> AiRun:
    row = AiRun(
        task=res.task,
        provider=res.model.provider,
        model=res.model.name,
        prompt_hash=res.prompt_hash,
        status=res.status,
        error=res.error,
        attempts=res.attempts,
        prompt_tokens=res.prompt_tokens,
        completion_tokens=res.completion_tokens,
        latency_ms=res.latency_ms,
        cost_usd=res.cost_usd,
        output=res.output.model_dump(mode="json") if res.output else None,
        scan_id=scan_id,
        finding_id=finding_id,
    )
    db.add(row)
    return row
