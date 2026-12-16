import json
import os
import re
import sys
import time

from conftest import SIGN_PASS
from factory import DAY, T0
from tesseract_gate.alerts import pending, queue_alert, send_pending
from tesseract_gate.cli import EXIT_DENIED, EXIT_QUARANTINED, main
from tesseract_gate.gate import Gate
from tesseract_gate.report import daily_report
from tesseract_gate.schema import sha256_hex

REMOTE = "git@github.com:owner/gate-feed.git"
AWS = b"AKIAIOSFODNN7EXAMPLE"
MARK = b"CONTENT-MARK-7f3a"
EXE = b"MZ\x90\x00 " + MARK
KEY = "cd" * 32


def day_of(t: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def configure(home, **extra) -> None:
    lines = [f'feed_remote = "{REMOTE}"'] + [f"{k} = {v}" for k, v in extra.items()]
    home.config_file.write_text("\n".join(lines) + "\n")


def gh_calls(path) -> list[list[str]]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def titles(path) -> list[str]:
    return [argv[argv.index("--title") + 1] for argv in gh_calls(path)]


def bodies(path) -> list[str]:
    return [argv[argv.index("--body") + 1] for argv in gh_calls(path)]


def quarantine_exe(tmp_path, name="invoice.pdf.exe", data=EXE):
    f = tmp_path / name
    f.write_bytes(data)
    assert main(["in", str(f)]) == EXIT_QUARANTINED
    return f


def failing_gh(tmp_path, monkeypatch) -> None:
    bin_dir = tmp_path / "failing-bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\nimport sys\nsys.exit(1)\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")


def test_queued_without_gh(gate_home, tmp_path, monkeypatch, fake_gh):
    home = gate_home.home
    queue_alert(home, "quarantine", "ab" * 32, {"machine": "laptop", "name": "x.pdf"})
    config, _ = home.load_config()
    assert send_pending(home, config, None) == 0 and not fake_gh.exists()          # no GitHub repo to send to
    configure(home, alerts="false")
    config, _ = home.load_config()
    assert send_pending(home, config, None) == 0 and not fake_gh.exists()          # alerts switched off
    configure(home)
    config, _ = home.load_config()
    failing_gh(tmp_path, monkeypatch)
    assert send_pending(home, config, None) == 0                                    # gh fails
    monkeypatch.setenv("PATH", str(tmp_path / "no-gh-here"))
    assert send_pending(home, config, None) == 0                                    # no gh at all
    assert [a["kind"] for a in pending(home)] == ["quarantine"]


def test_sent_with_fake_gh_and_merged_within_24h(gate_home, fake_gh):
    home = gate_home.home
    configure(home)
    config, _ = home.load_config()
    summary = {"machine": "laptop", "name": "tool.py", "signer": "ef" * 8}
    queue_alert(home, "false_signature", KEY, summary)
    queue_alert(home, "false_signature", KEY, summary)
    assert send_pending(home, config, None) == 1
    (argv,) = gh_calls(fake_gh)
    assert argv[:4] == ["issue", "create", "-R", "owner/gate-feed"]
    assert titles(fake_gh) == [f"[gate] laptop: false_signature {KEY[:12]}"]
    body = bodies(fake_gh)[0]
    assert "name: tool.py" in body and "count: 2" in body and f"signer: {'ef' * 8}" in body
    assert pending(home) == []
    queue_alert(home, "false_signature", KEY, summary)
    gate_home.set_now(T0 + DAY - 1)
    assert send_pending(home, config, None) == 0 and len(gh_calls(fake_gh)) == 1 and pending(home) == []
    sent = json.loads((home.alerts / "sent.json").read_bytes())
    assert sent[f"false_signature/{KEY}"]["count"] == 3
    gate_home.set_now(T0 + DAY)
    queue_alert(home, "false_signature", KEY, summary)
    assert send_pending(home, config, "other/repo") == 1
    assert gh_calls(fake_gh)[-1][:4] == ["issue", "create", "-R", "other/repo"]


def test_alerts_never_carry_content_or_secret(gate_home, fake_gh, tmp_path, capsys):
    home = gate_home.home
    configure(home)
    quarantine_exe(tmp_path)
    secret = tmp_path / "config.txt"
    secret.write_bytes(b"one\nkey = " + AWS + b"\n")
    capsys.readouterr()
    assert main(["out", str(secret)]) == EXIT_DENIED
    display_id = re.search(r"\[id ([0-9a-f]{16})\]", "".join(capsys.readouterr())).group(1)
    gate_home.scripted.answers = ["a documentation example", SIGN_PASS]
    assert main(["out", "--override", display_id]) == 0
    kinds = {t.split(": ", 1)[1].split()[0] for t in titles(fake_gh)}
    assert {"quarantine", "override"} <= kinds
    blobs = [json.dumps(argv).encode() for argv in gh_calls(fake_gh)]
    blobs += [p.read_bytes() for p in home.alerts.rglob("*") if p.is_file()]
    assert blobs and all(AWS not in b and b"AKIA" not in b and MARK not in b for b in blobs)


def test_redact_names(gate_home, fake_gh, tmp_path):
    home = gate_home.home
    configure(home, redact_names="true")
    f = quarantine_exe(tmp_path, "secret-plans.pdf.exe")
    sha = sha256_hex(EXE)
    gate_home.scripted.answers = [sha, SIGN_PASS]
    assert main(["quarantine", "release", sha[:12]]) == 0 and f.exists()
    text = json.dumps(gh_calls(fake_gh))
    assert {"quarantine", "quarantine_release"} <= {t.split(": ", 1)[1].split()[0] for t in titles(fake_gh)}
    assert "secret-plans" not in text and sha in text
    report = daily_report(Gate.open(home, T0), day_of(T0))
    assert "secret-plans" not in report and sha in report


def test_daily_report_sections(gate_home, tmp_path, capsys):
    home = gate_home.home
    quarantine_exe(tmp_path, "yesterday.pdf.exe", b"MZ older")          # the day before: not in the report
    gate_home.set_now(T0 + DAY)
    clean = tmp_path / "notes.txt"
    clean.write_bytes(b"nothing here")
    assert main(["in", str(clean)]) == 0
    quarantine_exe(tmp_path)
    sha = sha256_hex(EXE)
    gate_home.scripted.answers = [sha, SIGN_PASS]
    assert main(["quarantine", "release", sha[:12]]) == 0
    secret = tmp_path / "config.txt"
    secret.write_bytes(b"one\nkey = " + AWS + b"\n")
    capsys.readouterr()
    assert main(["out", str(secret)]) == EXIT_DENIED
    display_id = re.search(r"\[id ([0-9a-f]{16})\]", "".join(capsys.readouterr())).group(1)
    gate_home.scripted.answers = ["reason kept on this machine", SIGN_PASS]
    assert main(["out", "--override", display_id]) == 0
    tool = tmp_path / "tool.py"
    tool.write_bytes(b"print('inspected')\n")
    gate_home.scripted.answers = [sha256_hex(tool.read_bytes())[:8], SIGN_PASS]
    assert main(["sign", "--inspect", str(tool)]) == 0
    gate_home.scripted.answers = ["phishing attachment name", SIGN_PASS]
    assert main(["advise", "name", "bad-invoice.pdf"]) == 0

    g = Gate.open(home, T0 + DAY)
    report = daily_report(g, day_of(T0 + DAY))
    sections = re.findall(r"^## (.+)$", report, re.M)
    assert sections == ["Decisions", "Inspected signatures", "Overrides", "Quarantine releases",
                        "Advisories issued", "Feed", "Keys"]
    assert "- quarantine: 1" in report and "- ask: 1" in report and re.search(r"^- allow: \d+$", report, re.M)
    assert "tool.py" in report and "aws-access-key-id" in report and display_id in report
    assert "invoice.pdf.exe" in report and "quarantine_name" in report
    until = day_of(g.state.trust.key(g.sign_kid).not_after)
    assert f"sign {g.sign_kid[:16]}: live, certified until {until}" in report
    assert f"service {g.service_kid[:16]}: live, certified until {until}" in report
    assert "yesterday" not in report and "reason kept" not in report and "phishing" not in report
    assert "AKIA" not in report and "inspected')" not in report and MARK.decode() not in report


def test_wide_match_after_10_files(gate_home, tmp_path):
    gate_home.scripted.answers = ["phishing attachment name", SIGN_PASS]
    assert main(["advise", "name", "bad-invoice.pdf"]) == 0

    def wide():
        return [a for a in pending(gate_home.home) if a["kind"] == "wide_match"]

    for i in range(11):
        folder = tmp_path / f"d{i}"
        folder.mkdir()
        f = folder / "bad-invoice.pdf"
        f.write_bytes(b"%PDF-1.7 copy " + str(i).encode())
        assert main(["in", str(f)]) == EXIT_QUARANTINED
        if i < 10:
            assert wide() == []
    (alert,) = wide()
    assert alert["summary"]["files"] == 11 and alert["summary"]["day"] == day_of(T0)
    assert len(alert["key"]) == 64


def test_cert_expiring_once_a_day(gate_home, fake_gh):
    home = gate_home.home
    configure(home)
    g = Gate.open(home, T0)
    until = g.state.trust.key(g.sign_kid).not_after

    def count(kind):
        return sum(1 for t in titles(fake_gh) if f": {kind} " in t)

    assert main(["status"]) == 0 and count("cert_expiring") == 0
    gate_home.set_now(until - 5 * DAY)
    assert main(["status"]) == 0 and main(["status"]) == 0
    assert count("cert_expiring") == 2                       # the sign and the service certificate, once each
    gate_home.set_now(until - 4 * DAY)
    assert main(["status"]) == 0 and main(["status"]) == 0
    assert count("cert_expiring") == 4
    gate_home.set_now(until + DAY)
    assert main(["status"]) == 0 and main(["status"]) == 0
    assert count("key_lapsed") == 2 and count("cert_expiring") == 4


def test_feed_push_report_publishes_todays_report(fleet):
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push", "--report"]) == 0
    rel = f"reports/laptop/{day_of(T0)}.md"
    assert (fleet.laptop.feed / rel).read_text().startswith(f"# tesseract-gate daily report: laptop, {day_of(T0)}")
    assert fleet.git("-C", str(fleet.remote), "show", f"main:{rel}").startswith("# tesseract-gate daily report")
    assert main(["feed", "push"]) == 0                       # without --report nothing new is written
    assert sorted(p.name for p in (fleet.laptop.feed / "reports" / "laptop").iterdir()) == [f"{day_of(T0)}.md"]


def test_wide_match_counts_machine_advisories_only():
    from factory import cert, chain_objs, fold_of, key, root_key, trust_of
    r, m = root_key(), key()
    trust = trust_of(r, cert(r, m))
    eff = fold_of(trust, (r, chain_objs(r, [("quarantine_name", {"name": "a.pdf"})], expires_at=None)),
                  (m, chain_objs(m, [("quarantine_name", {"name": "b.pdf"}),
                                     ("quarantine_literal", {"hex": "ab" * 16})])))
    assert set(eff.names) == {"a.pdf", "b.pdf"}
    assert set(eff.machine_names) == {"b.pdf"} and set(eff.machine_literals) == {bytes.fromhex("ab" * 16)}


def test_feed_push_report_with_an_unreachable_remote_is_refused(gate_home, tmp_path, capsys):
    gate_home.home.config_file.write_text(f'feed_remote = "{tmp_path / "missing.git"}"\n')
    assert main(["feed", "push", "--report"]) == EXIT_DENIED
    assert "feed push refused" in capsys.readouterr().err


def test_alerts_go_to_release_repo_when_the_feed_is_not_a_github_url(gate_home, fake_gh, tmp_path):
    home = gate_home.home
    home.config_file.write_text(f'feed_remote = "{tmp_path / "feed.git"}"\nrelease_repo = "owner/named-feed"\n')
    config, _ = home.load_config()
    queue_alert(home, "quarantine", "ab" * 32, {"machine": "laptop", "name": "x.pdf"})
    assert send_pending(home, config, None) == 1
    assert gh_calls(fake_gh)[0][:4] == ["issue", "create", "-R", "owner/named-feed"]
