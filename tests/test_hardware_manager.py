from runner.hardware_manager import HardwareManager


def test_hardware_manager_prefers_cuda_when_available(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (True, 12.0))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 8)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 64.0)

    config = manager.get_config()

    assert config.device == "cuda"
    assert config.compute_type == "float16"
    assert config.batch_size == 16
    assert config.gpu_memory_gb == 12.0
    assert config.cpu_cores == 8
    assert config.ram_gb == 64.0


def test_hardware_manager_falls_back_to_cpu(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (False, None))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 4)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 16.0)

    config = manager.get_config()

    assert config.device == "cpu"
    assert config.compute_type == "float32"
    assert config.batch_size == 4
    assert config.gpu_memory_gb is None
