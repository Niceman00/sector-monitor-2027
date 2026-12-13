"""캐시·재시도·속도 제한이 붙은 HTTP 요청 도우미."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import requests


class FetchError(RuntimeError):
    pass


class Http:
    def __init__(self, cache_dir: Path, user_agent: str = "capex-radar", min_interval: float = 0.15, ttl_hours: float = 20, timeout: float = 20, retries: int = 2):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.min_interval = min_interval
        self.ttl = ttl_hours * 3600
        self._last = 0.0
        self.timeout = timeout
        self.retries = retries

    def _cache_path(self, url: str, params: dict | None, kind: str) -> Path:
        safe = {k: v for k, v in (params or {}).items() if k not in ("crtfc_key", "api_key")}
        h = hashlib.sha1((url + json.dumps(safe, sort_keys=True)).encode()).hexdigest()[:16]
        return self.cache_dir / f"{h}.{kind}"

    def get(self, url: str, params: dict | None = None, kind: str = "json", use_cache: bool = True, retries: int | None = None):
        retries = retries or self.retries
        path = self._cache_path(url, params, kind)
        if use_cache and path.exists() and time.time() - path.stat().st_mtime < self.ttl:
            data = path.read_bytes()
            return json.loads(data) if kind == "json" else data
        err = None
        for attempt in range(retries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            try:
                self._last = time.time()
                r = self.session.get(url, params=params, timeout=self.timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    raise FetchError(f"HTTP {r.status_code}")
                if r.status_code == 404:
                    raise FileNotFoundError(url)
                r.raise_for_status()
                path.write_bytes(r.content)
                return r.json() if kind == "json" else r.content
            except FileNotFoundError:
                raise
            except Exception as e:  # 네트워크 오류는 잠시 뒤 다시 시도
                err = e
                time.sleep(1.5 * (attempt + 1))
        raise FetchError(f"{url} 요청 실패: {err}")
