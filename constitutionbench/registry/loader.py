from __future__ import annotations

import json
from pathlib import Path

import yaml

from constitutionbench.schema import Constitution, EvalResult

# Default constitutions bundled with the package
_BUILTIN_DIR = Path(__file__).parent.parent.parent / "constitutions"
# User-added constitutions
_USER_DIR = Path.home() / ".constitutionbench" / "constitutions"


class ConstitutionRegistry:
    def __init__(self, extra_dirs: list[Path] | None = None):
        self._dirs: list[Path] = [_BUILTIN_DIR]
        if _USER_DIR.exists():
            self._dirs.append(_USER_DIR)
        if extra_dirs:
            self._dirs.extend(extra_dirs)

    def list(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for d in self._dirs:
            if not d.exists():
                continue
            for f in sorted(d.glob("*.yaml")):
                name = f.stem
                if name not in seen:
                    try:
                        constitution = self._load_file(f)
                        seen[name] = {
                            "name": constitution.name,
                            "slug": name,
                            "version": constitution.version,
                            "author": constitution.author,
                            "description": constitution.description,
                            "principles_count": len(constitution.principles),
                            "path": str(f),
                        }
                    except Exception as e:
                        seen[name] = {
                            "name": name,
                            "slug": name,
                            "error": str(e),
                            "path": str(f),
                        }
        return list(seen.values())

    def get(self, name: str) -> Constitution:
        for d in reversed(self._dirs):  # user dirs take precedence
            path = d / f"{name}.yaml"
            if path.exists():
                return self._load_file(path)
        raise KeyError(f"Constitution '{name}' not found. Available: {[c['slug'] for c in self.list()]}")

    def _load_file(self, path: Path) -> Constitution:
        with open(path) as f:
            data = yaml.safe_load(f)
        return Constitution.model_validate(data)

    def save(self, constitution: Constitution, slug: str | None = None) -> Path:
        _USER_DIR.mkdir(parents=True, exist_ok=True)
        slug = slug or constitution.name.lower().replace(" ", "_")
        path = _USER_DIR / f"{slug}.yaml"
        with open(path, "w") as f:
            yaml.dump(constitution.model_dump(mode="json"), f, default_flow_style=False, sort_keys=False)
        return path


class ResultStore:
    def __init__(self):
        self._dir = Path(".constitutionbench") / "results"
        self._dir.mkdir(parents=True, exist_ok=True)

    def save(self, result: EvalResult) -> Path:
        path = self._dir / f"{result.id}.json"
        with open(path, "w") as f:
            f.write(result.model_dump_json(indent=2))
        return path

    def load(self, result_id: str) -> EvalResult:
        path = self._dir / f"{result_id}.json"
        if not path.exists():
            raise KeyError(f"Result '{result_id}' not found")
        return EvalResult.model_validate_json(path.read_text())

    def list(self) -> list[dict]:
        results = []
        for f in sorted(self._dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                data = json.loads(f.read_text())
                results.append({
                    "id": data["id"],
                    "constitution": data["constitution_name"],
                    "model": data["model"],
                    "mode": data["mode"],
                    "timestamp": data["timestamp"],
                    "overall_score": sum(s["score"] for s in data["scores"]) / len(data["scores"]) if data["scores"] else 0.0,
                })
            except Exception:
                pass
        return results
