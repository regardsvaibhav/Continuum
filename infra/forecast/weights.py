from pathlib import Path

from huggingface_hub import snapshot_download

for name, version in {
    "amazon/chronos-3-base": "b65dbfd2bd25406babf520e5da5a13a5e94beca2",
    "Qwen/Qwen3-Embedding-0.6B": "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
}.items():
    path = Path(snapshot_download(name, revision=version, max_workers=2,
                                  allow_patterns=["*.json", "*.txt", "*.safetensors", "tokenizer.model"]))
    refs = path.parent.parent / "refs"
    refs.mkdir(exist_ok=True)
    (refs / "main").write_text(version)
    assert (path / "config.json").exists() and any(path.glob("*.safetensors"))
