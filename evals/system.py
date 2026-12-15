"""Memory probes for the Mac running the eval; each returns None where unsupported."""

import asyncio
import re
import subprocess

import httpx

MB = 1024 * 1024


def swap_used_mb() -> float | None:
    out = _run("sysctl", "-n", "vm.swapusage")
    match = re.search(r"used = ([\d.]+)M", out or "")
    return float(match.group(1)) if match else None


def memory_used_mb() -> float | None:
    """Active + wired + compressed memory, as Activity Monitor counts 'used'."""
    out = _run("vm_stat")
    if not out:
        return None
    page = re.search(r"page size of (\d+) bytes", out)
    pages = {
        k.strip(): int(v.strip().rstrip("."))
        for k, v in (line.split(":", 1) for line in out.splitlines()[1:] if ":" in line)
        if v.strip().rstrip(".").isdigit()
    }
    keys = ("Pages active", "Pages wired down", "Pages occupied by compressor")
    if not page or not all(k in pages for k in keys):
        return None
    return sum(pages[k] for k in keys) * int(page.group(1)) / MB


class PeakMemory:
    """Samples used memory in the background while a model runs."""

    def __init__(self, interval_seconds: float = 2) -> None:
        self.interval = interval_seconds
        self.peak_mb: float | None = None
        self._task: asyncio.Task | None = None

    async def __aenter__(self) -> "PeakMemory":
        self._task = asyncio.create_task(self._sample())
        return self

    async def __aexit__(self, *exc) -> None:
        assert self._task is not None
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)

    async def _sample(self) -> None:
        while True:
            used = await asyncio.to_thread(memory_used_mb)
            if used is not None:
                self.peak_mb = max(self.peak_mb or 0, used)
            await asyncio.sleep(self.interval)


async def loaded_model_mb(
    http: httpx.AsyncClient, model: str
) -> tuple[float | None, float | None]:
    """(total size, size in GPU memory) of a model Ollama has loaded."""
    try:
        response = await http.get("/api/ps")
        response.raise_for_status()
    except httpx.HTTPError:
        return None, None
    for entry in response.json().get("models", []):
        if entry.get("name") == model or entry.get("model") == model:
            return entry.get("size", 0) / MB, entry.get("size_vram", 0) / MB
    return None, None


async def model_exists(http: httpx.AsyncClient, model: str) -> bool:
    try:
        response = await http.post("/api/show", json={"model": model})
    except httpx.HTTPError:
        return False
    return response.status_code == 200


async def unload(http: httpx.AsyncClient, model: str) -> None:
    try:
        await http.post("/api/generate", json={"model": model, "keep_alive": 0})
    except httpx.HTTPError:
        pass


def _run(*cmd: str) -> str | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
