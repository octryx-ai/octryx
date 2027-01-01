"""The public web context owns the templates and nothing about paths."""

from app.web import context


def test_the_web_context_renders_templates_and_holds_no_workspace_root(monkeypatch) -> None:
    assert context.templates.get_template("login.html").name == "login.html"
    assert not hasattr(context, "WORKSPACE_ROOT")
    monkeypatch.setenv("OCTRYX_DEMO_NOTICE", "1")
    assert context.templates.env.globals["local_demo"]() is True
    monkeypatch.delenv("OCTRYX_DEMO_NOTICE")
    assert context.templates.env.globals["local_demo"]() is False
