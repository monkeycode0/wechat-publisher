"""--auto-login：登录态缺失或已过期时当场重新扫码（本地 mock，不触真实后台）。"""

from __future__ import annotations

from helpers import cli_args, scan_when_qr_ready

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


def test_missing_state_without_auto_login_exit_3(settings, mock_mp, inputs):
    """没有登录态、也没加 --auto-login 时，必须失败退出（退出码 3）且不留草稿。"""
    article_path, meta_path = inputs

    code = cli.main(
        _common(settings, "publish", "--article", str(article_path), "--meta", str(meta_path))
    )

    assert code == 3
    assert mock_mp.drafts == [] and mock_mp.publishes == []


def test_missing_state_auto_login_logs_in_and_saves_draft(settings, mock_mp, inputs, tmp_path):
    """加了 --auto-login：缺失登录态时自动走扫码，然后继续存草稿。"""
    article_path, meta_path = inputs
    qr_path = tmp_path / "auto-login-qr.png"
    scan_when_qr_ready(mock_mp, qr_path)

    code = cli.main(
        _common(
            settings,
            "publish",
            "--article",
            str(article_path),
            "--meta",
            str(meta_path),
            "--auto-login",
            "--qr-path",
            str(qr_path),
        )
    )

    assert code == 0
    assert settings.state_path.is_file(), "自动登录后应保存登录态"
    assert qr_path.is_file(), "应留下二维码截图"
    assert len(mock_mp.drafts) == 1, "自动登录后应继续存草稿"
    assert mock_mp.publishes == [], "默认仍不发布"


def test_expired_state_auto_login_relogs_and_saves_draft(logged_in, mock_mp, inputs, tmp_path):
    """登录态被服务端作废后，--auto-login 应重新扫码并完成草稿保存。"""
    article_path, meta_path = inputs
    mock_mp.expire()  # 等价于真实后台登录超时
    qr_path = tmp_path / "relogin-qr.png"
    scan_when_qr_ready(mock_mp, qr_path)

    code = cli.main(
        _common(
            logged_in,
            "publish",
            "--article",
            str(article_path),
            "--meta",
            str(meta_path),
            "--auto-login",
            "--qr-path",
            str(qr_path),
        )
    )

    assert code == 0
    assert len(mock_mp.drafts) == 1
    assert mock_mp.publishes == []
