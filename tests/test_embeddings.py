from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.agent import embeddings


def _write_model(path: Path, *, weights: bytes = b"weights-v1", config: str = "{}") -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "model.safetensors").write_bytes(weights)
    (path / "config.json").write_text(config, encoding="utf-8")
    (path / "tokenizer.json").write_text("{\"vocab\": []}", encoding="utf-8")


def _model_id(monkeypatch, root: Path, model_path: str) -> str:
    monkeypatch.setattr(embeddings, "settings", SimpleNamespace(
        EMBEDDING_PROVIDER="local",
        LOCAL_EMBEDDING_MODEL_PATH=model_path,
        EMBEDDING_OPENROUTER_MODEL="example/embed-model",
    ))
    monkeypatch.setattr(embeddings, "executable_root", lambda: root)
    embeddings._local_model_content_id.cache_clear()
    return embeddings.get_embedding_model_id()


def test_local_model_id_is_independent_of_folder_location_and_name(tmp_path, monkeypatch):
    first_root = tmp_path / "first"
    second_root = tmp_path / "moved"
    _write_model(first_root / "embed_model")
    _write_model(second_root / "renamed-model")

    first_id = _model_id(monkeypatch, first_root, "embed_model")
    second_id = _model_id(monkeypatch, second_root, "renamed-model")

    assert first_id.startswith("local:sha256:")
    assert first_id == second_id


def test_local_model_id_changes_when_same_size_weight_content_changes(tmp_path, monkeypatch):
    first_root = tmp_path / "one"
    second_root = tmp_path / "two"
    _write_model(first_root / "embed_model", weights=b"AAAA")
    _write_model(second_root / "embed_model", weights=b"BBBB")

    first_id = _model_id(monkeypatch, first_root, "embed_model")
    second_id = _model_id(monkeypatch, second_root, "embed_model")

    assert len((first_root / "embed_model" / "model.safetensors").read_bytes()) == len(
        (second_root / "embed_model" / "model.safetensors").read_bytes()
    )
    assert first_id != second_id


def test_relative_model_path_is_resolved_from_executable_root(tmp_path, monkeypatch):
    root = tmp_path / "portable-app"
    _write_model(root / "embed_model")

    result = _model_id(monkeypatch, root, "embed_model")

    assert result.startswith("local:sha256:")


def test_openrouter_model_id_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(embeddings, "settings", SimpleNamespace(
        EMBEDDING_PROVIDER="openrouter",
        EMBEDDING_OPENROUTER_MODEL="example/embed-model",
    ))
    monkeypatch.setattr(embeddings, "executable_root", lambda: tmp_path)

    assert embeddings.get_embedding_model_id() == "example/embed-model"
