from app.model_recommender import _score_model, estimate_model_memory_gb


def test_estimated_memory_includes_runtime_headroom():
    assert estimate_model_memory_gb(7, 4) == 5.1


def test_model_is_ranked_for_available_gpu_memory():
    model = {
        "id": "community/Example-7B-Q4_K_M-GGUF",
        "tags": ["gguf"],
        "downloads": 1200,
        "likes": 25,
    }
    result = _score_model(model, ram_gb=16, vram_gb=8, cpu_cores=8)
    assert result is not None
    assert result["fit"] == "Good GPU fit"
    assert result["quantisation"] == "Q4"
    assert result["estimated_memory_gb"] == 5.1


def test_model_that_exceeds_memory_is_not_recommended_as_a_fit():
    model = {
        "id": "community/Example-32B-Q4_K_M-GGUF",
        "tags": ["gguf"],
        "downloads": 100,
    }
    result = _score_model(model, ram_gb=8, vram_gb=4, cpu_cores=4)
    assert result is not None
    assert result["fit"] == "Too large for detected RAM"
    assert result["score"] == 0


def test_non_gguf_repository_is_ignored():
    assert _score_model({"id": "org/Example-7B", "tags": []}, 16, None, 8) is None
