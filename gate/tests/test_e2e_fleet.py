"""The fleet end to end (spec §14): two machines, one root, one feed, every case through the command line.

A third machine, spare, exists only to have a signer the root can revoke. Files move between machines the way a
courier or an attacker would move them: copied, with or without a .gsig, or with another file's .gsig.
"""

import io
import json
import re
import shutil
import sys
import time
from pathlib import Path

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, file_sig, key
from tesseract_gate.cli import EXIT_DENIED, EXIT_OWNER_NEEDED, EXIT_QUARANTINED, main
from tesseract_gate.enroll import request_fingerprint
from tesseract_gate.home import Home
from tesseract_gate.keys import kid_in_file, read_pin
from tesseract_gate.schema import canonical, sha256_hex

BACKUP_PASS = "backup passphrase that is long enough too"
REPO = "owner/gate-feed"
BODY = b"BODY-7f3a"
AWS = b"AKIAIOSFODNN7EXAMPLE"
AWS_2 = b"AKIAI44QH8DHBEXAMPLE"


def script(text: str) -> bytes:
    return b"# " + BODY + b"\nprint(" + repr(text).encode() + b")\n"


def test_fleet_end_to_end(fleet, fake_gh, tmp_path, monkeypatch, capsys):
    lap_home, desk_home = fleet.laptop, fleet.desktop
    for home in (lap_home, desk_home):
        with open(home.config_file, "a", encoding="utf-8") as fh:
            fh.write(f'release_repo = "{REPO}"\n')
    work = tmp_path / "work"

    def folder(name: str) -> Path:
        path = work / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    lap, desk, inbox, outbox = folder("lap"), folder("desk"), folder("inbox"), folder("outbox")

    def on(home) -> None:
        fleet.use(home if isinstance(home, Path) else home.root)

    def cli(*args, answers=()) -> int:
        fleet.scripted.answers = list(answers)
        return main([str(a) for a in args])

    def run(path: Path) -> int:
        return cli("run", "--with", sys.executable, path)

    def denied(path: Path, reason: str) -> bool:
        """run is refused (20) and says why."""
        capsys.readouterr()
        code = run(path)
        return code == EXIT_DENIED and reason in capsys.readouterr().err

    def put(where: Path, name: str, data: bytes) -> Path:
        path = where / name
        path.write_bytes(data)
        return path

    def carry(src: Path, where: Path, name: str | None = None, gsig_from: Path | None = None) -> Path:
        """Copy a file into another folder with its own .gsig, another file's .gsig, or none."""
        dst = where / (name or src.name)
        shutil.copyfile(src, dst)
        gsig = Path(f"{gsig_from or src}.gsig")
        if gsig_from is not False and gsig.exists():
            shutil.copyfile(gsig, f"{dst}.gsig")
        return dst

    def bare(src: Path, where: Path, name: str | None = None) -> Path:
        dst = where / (name or src.name)
        shutil.copyfile(src, dst)
        return dst

    def automatic(home) -> list[Path]:
        issuer = home.feed / "advisories" / kid_in_file(home.keys / "service.key")
        return sorted(issuer.glob("*.json")) if issuer.is_dir() else []

    def until(t: int) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(t))

    # 1. Setup: both machines publish their certificates; the laptop signs code and a report.
    on(desk_home)
    assert cli("feed", "push") == 0
    on(lap_home)
    assert cli("feed", "pull") == 0
    tool, m_py, blocked = (put(lap, f"{n}.py", script(f"{n} ran")) for n in ("tool", "m", "blocked"))
    for f in (tool, m_py, blocked):
        assert cli("sign", f, answers=[SIGN_PASS]) == 0
    report = put(lap, "report.txt", BODY + b" quarterly numbers\n")
    assert cli("out", report, answers=[SIGN_PASS]) == 0
    prov = folder("lap/prov")
    assert cli("out", m_py, "--to", prov, answers=[SIGN_PASS]) == 0       # the same code under provenance only
    assert cli("feed", "push") == 0
    on(desk_home)
    assert cli("feed", "pull") == 0

    # 2. run on the desktop: signed, unsigned, tampered (E1, pushed), revoked signer, blocked.
    assert run(carry(tool, desk)) == 0
    fleet.scripted.tty = False
    assert run(put(desk, "unsigned.py", script("unsigned"))) == EXIT_OWNER_NEEDED
    fleet.scripted.tty = True
    tampered = carry(tool, desk, "tampered.py")
    tampered.write_bytes(script("EVIL"))
    assert denied(tampered, "false_signature") and len(automatic(desk_home)) == 1
    pushed = fleet.git("-C", str(fleet.remote), "ls-tree", "-r", "--name-only", "main").splitlines()
    assert automatic(desk_home)[0].relative_to(desk_home.feed).as_posix() in pushed
    on(lap_home)
    assert cli("feed", "pull") == 0
    assert denied(bare(tampered, lap), "blocked_auto")                       # the block reached the laptop

    spare = tmp_path / "spare"
    spare.mkdir()
    (spare / "config.toml").write_text(f'machine = "spare"\nfeed_remote = "{fleet.remote}"\nrelease_repo = "{REPO}"\n')
    on(spare)
    root_kid = read_pin(lap_home.pin_file)[0].kid
    assert cli("enroll", "--machine", "spare", "--root-dir", fleet.root_dir, "--force",
               answers=[root_kid[:16], SIGN_PASS, SIGN_PASS, ROOT_PASS]) == 0
    spare_py = put(folder("spare"), "spare.py", script("spare ran"))
    assert cli("sign", spare_py, answers=[SIGN_PASS]) == 0
    spare_doc = put(folder("spare"), "spare-doc.txt", BODY + b" from spare\n")
    assert cli("out", spare_doc, answers=[SIGN_PASS]) == 0
    assert cli("feed", "push") == 0
    on(lap_home)
    assert cli("root", "advise", "revoke-key", kid_in_file(spare / "keys" / "sign.key"), "--root-dir",
               fleet.root_dir, answers=["", ROOT_PASS]) == 0
    assert cli("root", "advise", "block", sha256_hex(blocked.read_bytes()), "--root-dir", fleet.root_dir,
               answers=[ROOT_PASS]) == 0
    on(desk_home)
    assert cli("feed", "pull") == 0
    assert denied(carry(spare_py, desk), "revoked_signature")
    assert denied(carry(blocked, desk), "blocked_root")

    # 3. in on the desktop: clean, blocked, suspicious, then each .gsig case.
    assert cli("in", put(inbox, "notes.txt", BODY + b" notes\n")) == 0
    assert cli("in", carry(blocked, inbox, "blocked-copy.py")) == EXIT_QUARANTINED
    exe_bytes = b"MZ\x90\x00 " + BODY
    assert cli("in", put(inbox, "invoice.pdf.exe", exe_bytes)) == EXIT_QUARANTINED
    assert cli("in", carry(report, inbox)) == 0                                  # accepted provenance
    before = len(automatic(desk_home))
    altered = put(inbox, "altered.txt", BODY + b" altered numbers\n")
    shutil.copyfile(f"{report}.gsig", f"{altered}.gsig")
    assert cli("in", altered) == EXIT_QUARANTINED and len(automatic(desk_home)) == before    # false: no E1
    claims_code = put(inbox, "claims-code.txt", BODY + b" a plain note\n")
    shutil.copyfile(f"{tool}.gsig", f"{claims_code}.gsig")
    assert cli("in", claims_code) == EXIT_QUARANTINED and len(automatic(desk_home)) == before + 1   # E1
    stranger = put(inbox, "stranger.txt", BODY + b" from a stranger\n")
    Path(f"{stranger}.gsig").write_bytes(canonical(file_sig(key(), stranger.read_bytes(), name="stranger.txt",
                                                            purpose="provenance")))
    assert cli("in", stranger) == 0                                              # unknown key: unsigned
    assert cli("in", carry(spare_doc, inbox)) == EXIT_QUARANTINED               # revoked key

    # 4. out on the desktop: clean, secret, override.
    assert cli("out", put(outbox, "summary.txt", BODY + b" summary\n"), answers=[SIGN_PASS]) == 0
    leak = put(outbox, "config.txt", b"one\nkey = " + AWS + b"\n")
    capsys.readouterr()
    assert cli("out", leak) == EXIT_DENIED
    display_id = re.search(r"\[id ([0-9a-f]{16})\]", "".join(capsys.readouterr())).group(1)
    assert cli("out", "--override", display_id, answers=["a documented example key", SIGN_PASS]) == 0
    assert cli("out", leak, answers=[SIGN_PASS]) == 0

    # 5. Advisories by hand: issue, then renew from the printed id.
    capsys.readouterr()
    assert cli("advise", "name", "bad-invoice.pdf", answers=["seen in a phishing mail", SIGN_PASS]) == 0
    issued = re.search(r"issued ([0-9a-f]{16})", capsys.readouterr().out).group(1)
    fleet.set_now(T0 + 25 * DAY)
    assert cli("advise", "--renew", issued, answers=[SIGN_PASS]) == 0

    # 6. Quarantine release: machine-held, root-held.
    exe_sha, blocked_sha = sha256_hex(exe_bytes), sha256_hex(blocked.read_bytes())
    assert cli("quarantine", "release", exe_sha[:12], answers=[exe_sha, SIGN_PASS]) == 0
    assert cli("quarantine", "release", blocked_sha[:12]) == EXIT_DENIED

    # 7. Retire the laptop: its listed signatures still run on the desktop; a later one does not.
    on(lap_home)
    assert cli("feed", "pull") == 0
    request_file = tmp_path / "retire.json"
    assert cli("retire", "--export", request_file) == 0
    request = json.loads(request_file.read_bytes())
    assert cli("root", "retire", request_file, "--root-dir", fleet.root_dir,
               answers=[request_fingerprint(request)[:16], ROOT_PASS]) == 0
    late = put(lap, "late.py", script("late"))
    assert cli("sign", late, answers=[SIGN_PASS]) == 0
    on(desk_home)
    assert cli("feed", "pull") == 0
    assert run(desk / "tool.py") == 0
    assert denied(carry(late, desk), "retired_unlisted")

    # 8. Certificate renewal, with the root device now at the desktop.
    desk_keys = [kid_in_file(desk_home.keys / name) for name in ("sign.key", "service.key")]
    assert cli("root", "certify", "--renew", *desk_keys, "--root-dir", fleet.root_dir, answers=[ROOT_PASS]) == 0
    capsys.readouterr()
    assert cli("status") == 0
    assert capsys.readouterr().out.count(f"certified until {until(T0 + 25 * DAY + 365 * DAY)}") == 2

    # 9. Root backup and check; the backup device signs the next renewal.
    backup = tmp_path / "backup-device"
    assert cli("root", "backup", "--root-dir", fleet.root_dir, "--to", backup, "--force",
               answers=[ROOT_PASS, BACKUP_PASS, BACKUP_PASS]) == 0
    assert cli("root", "check", "--root-dir", backup, answers=[BACKUP_PASS]) == 0
    fleet.set_now(T0 + 26 * DAY)
    assert cli("root", "certify", "--renew", desk_keys[0], "--root-dir", backup, answers=[BACKUP_PASS]) == 0
    capsys.readouterr()
    assert cli("status") == 0
    assert f"certified until {until(T0 + 26 * DAY + 365 * DAY)}" in capsys.readouterr().out

    # 10. Pre-push: clean, a secret, a secret added then removed, a deleted branch.
    code_remote, repo = tmp_path / "code.git", tmp_path / "code"
    fleet.git("init", "-q", "--bare", "-b", "main", str(code_remote))
    fleet.git("init", "-q", "-b", "main", str(repo))
    fleet.git("-C", str(repo), "remote", "add", "origin", str(code_remote))

    def commit(name: str, data: bytes) -> str:
        (repo / name).write_bytes(data)
        fleet.git("-C", str(repo), "add", name)
        fleet.git("-C", str(repo), "commit", "-q", "-m", f"change {name}")
        return fleet.git("-C", str(repo), "rev-parse", "HEAD")

    commit("README", b"hello\n")
    fleet.git("-C", str(repo), "push", "-q", "origin", "main")

    def pre_push(lines: str) -> int:
        monkeypatch.chdir(repo)
        monkeypatch.setattr("sys.stdin", io.StringIO(lines))
        return cli("hook", "pre-push", "origin", code_remote)

    def head_line() -> str:
        head = fleet.git("-C", str(repo), "rev-parse", "HEAD")
        return f"refs/heads/main {head} refs/heads/main {fleet.git('-C', str(repo), 'rev-parse', 'origin/main')}\n"

    commit("a.txt", b"fine\n")
    assert pre_push(head_line()) == 0
    fleet.git("-C", str(repo), "push", "-q", "origin", "main")
    commit("settings.py", b"KEY = '" + AWS_2 + b"'\n")
    assert pre_push(head_line()) == EXIT_DENIED
    commit("settings.py", b"KEY = None\n")
    assert pre_push(head_line()) == EXIT_DENIED
    assert pre_push(f"(delete) {'0' * 40} refs/heads/old {'1' * 40}\n") == 0

    # 11. Poisoning. The desktop's live key signs the scripts; the spare, which never stored their signatures and
    #     whose service key is still live, is the gate the poisoned files reach.
    s_py, t_py = put(folder("desk/signed"), "s.py", script("S ran")), put(folder("desk/signed"), "t.py", script("T ran"))
    for f in (s_py, t_py):
        assert cli("sign", f, answers=[SIGN_PASS]) == 0
    assert cli("out", s_py, "--to", folder("desk/prov"), answers=[SIGN_PASS]) == 0
    assert cli("feed", "push") == 0
    spare_home = Home(spare)
    on(spare)
    assert cli("feed", "pull") == 0
    # A signed script paired with another file's signature still runs on the laptop.
    before = len(automatic(spare_home))
    assert denied(carry(s_py, folder("spare/paired"), gsig_from=t_py), "false_signature")
    assert len(automatic(spare_home)) == before + 1
    on(lap_home)
    assert cli("feed", "pull") == 0
    assert run(carry(s_py, folder("lap/from-desk"))) == 0
    on(desk_home)
    assert cli("feed", "pull") == 0
    assert run(s_py) == 0
    # A copy of an unsigned document sent under a false signature is blocked nowhere else.
    plain = put(folder("lap/docs"), "plain.txt", BODY + b" a plain document\n")
    on(spare)
    assert cli("in", carry(plain, folder("spare/poisoned"), gsig_from=s_py)) == EXIT_QUARANTINED
    assert len(automatic(spare_home)) == before + 2
    for home, where in ((lap_home, "lap/inbox"), (desk_home, "inbox/plain")):
        on(home)
        assert cli("feed", "pull") == 0
        assert cli("in", bare(plain, folder(where))) == 0
    # An automatic block changes no document verdict, on the machine that issued it either.
    on(spare)
    assert cli("in", bare(plain, folder("spare/again"))) == 0
    # The bytes arriving alone never renew a block, even inside its renewal window.
    fleet.set_now(T0 + 26 * DAY + 25 * DAY)
    fleet.scripted.tty = False
    assert denied(bare(s_py, folder("spare/alone")), "blocked_auto")
    assert cli("in", bare(plain, folder("spare/alone"))) == 0
    fleet.scripted.tty = True
    assert len(automatic(spare_home)) == before + 2
    # A manual block gives way to another machine's code signature and not to its own.
    on(desk_home)
    assert cli("feed", "pull") == 0
    assert cli("advise", "block", m_py, answers=["a build I do not trust", SIGN_PASS]) == 0
    assert run(carry(m_py, folder("desk/m"))) == 0
    own = put(folder("desk/own"), "m.py", m_py.read_bytes())
    assert cli("sign", own, answers=[sha256_hex(m_py.read_bytes()), SIGN_PASS]) == 0
    assert denied(own, "blocked_manual")
    # No block gives way to a provenance signature: the desktop's on S, the laptop's on M. Shown on the spare,
    # which holds no code signature for those bytes (a gate that does uses that one instead).
    assert cli("feed", "push") == 0
    on(spare)
    assert cli("feed", "pull") == 0
    assert denied(carry(work / "desk" / "prov" / "s.py", folder("spare/prov-s")), "blocked_auto")
    assert denied(carry(prov / "m.py", folder("spare/prov-m")), "blocked_manual")

    # 12. Both logs verify; the alerts that went out name kinds and digests, never a secret or content.
    for home in (lap_home, desk_home):
        on(home)
        assert cli("log", "verify") == 0
    sent = fake_gh.read_bytes()
    titles = [json.loads(line)[json.loads(line).index("--title") + 1] for line in sent.decode().splitlines()]
    kinds = {t.split(": ", 1)[1].split()[0] for t in titles}
    assert {"false_signature", "quarantine", "advisory_issued", "override", "quarantine_release",
            "revoked_signature"} <= kinds
    assert b"AKIA" not in sent and BODY not in sent
