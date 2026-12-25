import pytest

from zlog import app as zlog_app


@pytest.fixture
def unstyled_app(qapp):
    previous = qapp.styleSheet()
    qapp.setStyleSheet("")
    yield qapp
    qapp.setStyle("Fusion")
    qapp.setStyleSheet(previous)


def test_apply_base_style_switches_to_fusion(unstyled_app):
    unstyled_app.setStyle("Windows")
    assert unstyled_app.style().name().lower() == "windows"
    zlog_app.apply_base_style(unstyled_app)
    assert unstyled_app.style().name().lower() == "fusion"


def test_qapp_fixture_uses_fusion(unstyled_app):
    assert unstyled_app.style().name().lower() == "fusion"


def test_main_sets_the_base_style_before_building_the_window(monkeypatch, tmp_path):
    calls = []

    class FakeApplication:
        def __init__(self, argv):
            pass

        def setApplicationName(self, name):
            pass

        def setOrganizationName(self, name):
            pass

        def setWindowIcon(self, icon):
            pass

        def setStyle(self, name):
            calls.append(name)

        def exec(self):
            return 0

    class FakeWindow:
        def __init__(self):
            calls.append("window")

        def show(self):
            pass

    monkeypatch.setattr(zlog_app, "QApplication", FakeApplication)
    monkeypatch.setattr(zlog_app, "MainWindow", FakeWindow)
    monkeypatch.setattr(zlog_app, "QIcon", lambda path: None)
    monkeypatch.setattr(zlog_app, "_config_dir", lambda: str(tmp_path))
    monkeypatch.setattr(zlog_app.applog, "configure", lambda path: None)
    monkeypatch.setattr(zlog_app, "_install_excepthook", lambda: None)
    monkeypatch.setattr(zlog_app, "_install_qt_message_handler", lambda: None)
    monkeypatch.setattr(zlog_app.sys, "argv", ["zlog"])
    assert zlog_app.main() == 0
    assert calls == ["Fusion", "window"]
