from runner.hardware_manager import HardwareManager


def test_hardware_manager_prefers_cuda_when_available(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_environment_override", lambda: None)
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (True, 12.0, "RTX 4090", "cuda", "nvidia"))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 8)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 64.0)

    config = manager.get_config()

    assert config.device == "cuda"
    assert config.accelerator_kind == "nvidia"
    assert config.accelerator_backend == "cuda"
    assert config.accelerator_name == "RTX 4090"
    assert config.compute_type == "float16"
    assert config.batch_size == 16
    assert config.gpu_memory_gb == 12.0
    assert config.cpu_cores == 8
    assert config.ram_gb == 64.0


def test_hardware_manager_detects_amd_gpu_via_rocm(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_environment_override", lambda: None)
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (True, 20.0, "Radeon PRO", "rocm", "amd"))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 8)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 64.0)

    config = manager.get_config()

    assert config.device == "cuda"
    assert config.accelerator_kind == "amd"
    assert config.accelerator_backend == "rocm"
    assert config.accelerator_name == "Radeon PRO"
    assert config.compute_type == "float16"


def test_hardware_manager_detects_npu(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_environment_override", lambda: None)
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (False, None, None, None, None))
    monkeypatch.setattr(manager, "_detect_xpu", lambda: (False, None, None))
    monkeypatch.setattr(manager, "_detect_npu", lambda: (True, "Intel NPU", "openvino"))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 4)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 16.0)

    config = manager.get_config()

    assert config.device == "npu"
    assert config.accelerator_kind == "npu"
    assert config.accelerator_backend == "openvino"
    assert config.accelerator_name == "Intel NPU"
    assert config.compute_type == "float16"
    assert config.batch_size == 8


def test_hardware_manager_falls_back_to_cpu(monkeypatch):
    manager = HardwareManager()
    monkeypatch.setattr(manager, "_environment_override", lambda: None)
    monkeypatch.setattr(manager, "_detect_cuda", lambda: (False, None, None, None, None))
    monkeypatch.setattr(manager, "_detect_xpu", lambda: (False, None, None))
    monkeypatch.setattr(manager, "_detect_npu", lambda: (False, None, None))
    monkeypatch.setattr(manager, "_detect_cpu_cores", lambda: 4)
    monkeypatch.setattr(manager, "_detect_ram_gb", lambda: 16.0)

    config = manager.get_config()

    assert config.device == "cpu"
    assert config.accelerator_kind == "cpu"
    assert config.accelerator_backend == "cpu"
    assert config.accelerator_name == "CPU"
    assert config.compute_type == "float32"
    assert config.batch_size == 4
    assert config.gpu_memory_gb is None
