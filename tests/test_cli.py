"""CLI 端到端：默认只存草稿、--publish 才发布、退出码与提示语。"""

from __future__ import annotations

from helpers import cli_args, scan_when_qr_ready, write_inputs

from wechat_publisher import cli


def _common(settings, command: str, *rest: str) -> list[str]:
    return cli_args(
        settings,
        command,
        *rest,
        "--screenshot-dir",
        str(settings.screenshot_dir),
        "--log-dir",
        str(settings.log_dir),
    )


def test_cli_login_writes_qr(mock_mp, settings, tmp_path):
    qr_path = tmp_path / "artifacts" / "login_qr.png"
    args = _common(settings, "login", "--qr-path", str(qr_path), "--login-timeout", "20")

    scan_when_qr_ready(mock_mp, qr_path)
    code = cli.main(args)

    assert code == 0
    assert qr_path.is_file()
    assert settings.state_path.is_file()


def test_cli_default_mode_only_saves_draft(logged_in, mock_mp, inputs, capsys):
    article_path, meta_path = inputs
    code = cli.main(
        _common(logged_in, "publish", "--article", str(article_path), "--meta", str(meta_path))
    )

    assert code == 0
    assert len(mock_mp.drafts) == 1
    assert mock_mp.publishes == [], "未加 --publish 时不允许发布"
    assert "草稿" in capsys.readouterr().err


def test_cli_publish_flag_publishes(logged_in, mock_mp, inputs):
    article_path, meta_path = inputs
    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--article",
            str(article_path),
            "--meta",
            str(meta_path),
            "--publish",
        )
    )

    assert code == 0
    assert len(mock_mp.publishes) == 1
    assert mock_mp.drafts == []


def test_cli_publish_failure_exit_code_5(logged_in, mock_mp, inputs, capsys):
    article_path, meta_path = inputs
    mock_mp.set_publish_fail(True)

    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--article",
            str(article_path),
            "--meta",
            str(meta_path),
            "--publish",
        )
    )

    assert code == 5
    assert "发表失败" in capsys.readouterr().err
    assert mock_mp.publishes == []


def test_cli_expired_session_exit_code_3(logged_in, mock_mp, inputs, capsys):
    article_path, meta_path = inputs
    mock_mp.expire()

    code = cli.main(
        _common(logged_in, "publish", "--article", str(article_path), "--meta", str(meta_path))
    )

    assert code == 3
    output = capsys.readouterr().err
    assert "扫码" in output or "登录态" in output
    assert mock_mp.drafts == [] and mock_mp.publishes == []


def test_cli_missing_meta_exit_code_2(logged_in, tmp_path):
    article_path, _ = write_inputs(tmp_path / "input-cli")
    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--article",
            str(article_path),
            "--meta",
            str(tmp_path / "不存在.json"),
        )
    )
    assert code == 2


def test_cli_check_reports_valid_then_expired(logged_in, mock_mp):
    assert cli.main(_common(logged_in, "check")) == 0

    mock_mp.expire()
    assert cli.main(_common(logged_in, "check")) == 3
