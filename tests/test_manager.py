import asyncio
from threading import Lock
from time import sleep

import pytest

from eke_sdk import (AllCoresFailedError, ConfigError, CoreKind, CoreManager, CoreNotFoundError, CoreRegistry,
                     InvalidImageError, ManagerConfig, OCRError, OCRResult, ProviderUnavailableError, TextRegion,
                     UnknownProviderError)
from eke_sdk.cli import main


class Echo:
    created = 0

    def __init__(self, label="echo", fail=None, delay=0.0):
        Echo.created += 1
        self.label, self.fail, self.delay, self.closed = label, fail, delay, False
        self.active = self.peak = 0
        self.guard = Lock()

    def recognize(self, image):
        with self.guard:
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            sleep(self.delay)
            if self.fail == "unavailable":
                raise ProviderUnavailableError("runtime missing")
            if self.fail == "error":
                raise OCRError("engine crashed")
            if self.fail == "bug":
                raise RuntimeError("unexpected")
            if self.fail == "input":
                raise InvalidImageError("bad image")
            return OCRResult(self.label, (TextRegion(f"{self.label}:{image}", 0.9),))
        finally:
            with self.guard:
                self.active -= 1

    def close(self):
        self.closed = True


def registry(check=None):
    reg = CoreRegistry(builtins=False, load_entry_points=False)
    reg.register(CoreKind("echo", lambda **options: Echo(**options), check))
    return reg


def manager(data):
    return CoreManager.from_dict(data, registry=registry())


def test_config_validation():
    with pytest.raises(ConfigError, match="Default"):
        ManagerConfig.from_dict({"default": "x", "cores": {"a": {"kind": "echo"}}})
    with pytest.raises(ConfigError, match="Fallback"):
        ManagerConfig.from_dict({"fallback": ["b"], "cores": {"a": {"kind": "echo"}, "b": {"kind": "echo", "enabled": False}}})
    with pytest.raises(ConfigError, match="kind"):
        ManagerConfig.from_dict({"cores": {"a": {"language": "en"}}})
    with pytest.raises(ConfigError, match="Unknown configuration keys"):
        ManagerConfig.from_dict({"core": {}})
    with pytest.raises(UnknownProviderError):
        manager({"cores": {"a": {"kind": "missing"}}})


def test_toml_options_reach_factory(tmp_path):
    path = tmp_path / "cores.toml"
    path.write_text('default = "a"\n[cores.a]\nkind = "echo"\nlabel = "first"\n')
    with CoreManager.from_toml(path, registry=registry()) as cores:
        assert cores.recognize("img").text == "first:img"


def test_lazy_creation_reuse_and_status():
    Echo.created = 0
    cores = manager({"default": "a", "cores": {"a": {"kind": "echo"}, "b": {"kind": "echo"}}})
    assert Echo.created == 0
    assert [s.state for s in cores.status()] == ["idle", "idle"]
    cores.recognize("x")
    cores.recognize("y")
    assert Echo.created == 1
    status = {s.name: s for s in cores.status()}
    assert status["a"].state == "ready" and status["a"].calls == 2 and status["a"].average_seconds is not None
    assert status["b"].state == "idle" and status["b"].calls == 0


def test_explicit_core_and_default_selection():
    cores = manager({"cores": {"a": {"kind": "echo", "label": "A"}, "b": {"kind": "echo", "label": "B"}}})
    assert cores.recognize("x").provider == "A"  # first enabled core when no default
    assert cores.recognize("x", core="b").provider == "B"
    cores.set_default("b")
    assert cores.recognize("x").provider == "B"
    with pytest.raises(CoreNotFoundError):
        cores.recognize("x", core="nope")


@pytest.mark.parametrize("failure", ["unavailable", "error", "bug"])
def test_fallback_moves_to_next_core(failure):
    cores = manager({"default": "a", "fallback": ["a", "b"],
                     "cores": {"a": {"kind": "echo", "fail": failure}, "b": {"kind": "echo", "label": "B"}}})
    assert cores.recognize("x").provider == "B"
    status = {s.name: s for s in cores.status()}
    assert status["a"].failures == 1
    assert status["a"].state == ("unavailable" if failure == "unavailable" else "failed")
    assert status["a"].last_error
    with pytest.raises(OCRError if failure != "bug" else RuntimeError):
        cores.recognize("x", fallback=False)


def test_all_cores_failed_and_invalid_input_not_retried():
    cores = manager({"default": "a", "fallback": ["a", "b"],
                     "cores": {"a": {"kind": "echo", "fail": "error"}, "b": {"kind": "echo", "fail": "unavailable"}}})
    with pytest.raises(AllCoresFailedError) as info:
        cores.recognize("x")
    assert set(info.value.errors) == {"a", "b"}
    cores = manager({"default": "a", "fallback": ["a", "b"],
                     "cores": {"a": {"kind": "echo", "fail": "input"}, "b": {"kind": "echo"}}})
    with pytest.raises(InvalidImageError):
        cores.recognize("x")
    assert {s.name: s.calls for s in cores.status()} == {"a": 0, "b": 0}


def test_add_remove_disable_enable():
    cores = CoreManager(registry=registry())
    injected = Echo("inj")
    cores.add("inj", provider=injected, default=True)
    cores.add("e", "echo", options={"label": "E"})
    cores.set_fallback(["inj", "e"])
    with pytest.raises(ValueError):
        cores.add("e", "echo")
    with pytest.raises(ValueError):
        cores.add("z")
    assert cores.recognize("x").provider == "inj"

    cores.disable("inj")
    assert cores.default is None and cores.fallback == ["e"]
    assert cores.recognize("x").provider == "E"
    with pytest.raises(ConfigError):
        cores.recognize("x", core="inj")
    cores.enable("inj")
    assert cores.recognize("x", core="inj").provider == "inj"

    engine = cores.provider("e")
    cores.remove("e")
    assert engine.closed and "e" not in cores and cores.fallback == []


def test_check_does_not_create_engines():
    def check(options):
        if options.get("label") == "missing":
            raise ProviderUnavailableError("not installed")
    Echo.created = 0
    reg = registry(check)
    cores = CoreManager.from_dict({"cores": {"ok": {"kind": "echo"}, "bad": {"kind": "echo", "label": "missing"},
                                             "off": {"kind": "echo", "enabled": False}}}, registry=reg)
    reports = {r.name: r for r in cores.check()}
    assert reports["ok"].available and not reports["bad"].available and reports["bad"].detail == "not installed"
    assert not reports["off"].available and reports["off"].detail == "disabled"
    assert Echo.created == 0


def test_close_releases_engines_and_rejects_calls():
    cores = manager({"cores": {"a": {"kind": "echo"}}})
    engine = cores.provider("a")
    with cores:
        pass
    assert engine.closed
    with pytest.raises(RuntimeError, match="closed"):
        cores.recognize("x")


async def test_same_core_serialized_different_cores_parallel():
    cores = CoreManager(registry=registry())
    a, b = Echo("a", delay=0.05), Echo("b", delay=0.05)
    cores.add("a", provider=a)
    cores.add("b", provider=b)
    await asyncio.gather(*(cores.recognize_async("x", core=name) for name in ["a", "a", "a", "b", "b"]))
    assert a.peak == 1 and b.peak == 1


def test_builtin_kinds_and_tesseract_check():
    reg = CoreRegistry(load_entry_points=False)
    assert reg.names() == ["marker", "paddleocr", "tesseract"]
    with pytest.raises(ProviderUnavailableError):
        reg.check("tesseract", {"executable": "/nonexistent/tesseract"})
    with pytest.raises(ValueError, match="cpu"):
        reg.create("tesseract", {"device": "gpu"})


def test_cli(tmp_path, capsys, monkeypatch):
    path = tmp_path / "cores.toml"
    path.write_text('[cores.t]\nkind = "tesseract"\nexecutable = "/nonexistent/tesseract"\n')
    assert main(["kinds"]) == 0
    assert "tesseract" in capsys.readouterr().out
    assert main(["check", "--config", str(path)]) == 1
    assert "unavailable" in capsys.readouterr().out
    image = tmp_path / "page.png"
    image.touch()
    assert main(["recognize", str(image), "--config", str(path)]) == 2
    assert "Tesseract" in capsys.readouterr().err
    assert main(["recognize", str(image), "--config", str(tmp_path / "missing.toml")]) == 2
