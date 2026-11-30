#!/usr/bin/env python3
"""R21-T042 check: cmd_status_branch. Compares libwyag.py with Git CLI in temp dirs."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
LIBWYAG = os.path.join(REPO, "libwyag.py")
OUT = os.path.join(REPO, "work", "R21-T042")
os.makedirs(OUT, exist_ok=True)

results = []   # (name, passed, detail)
log = []       # every command run, with its exit code and output

def clean_env(home):
    # Isolated HOME and global config so the user's Git setup is untouched.
    return {"PATH": os.environ["PATH"], "HOME": home,
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

def run(argv, cwd, home):
    p = subprocess.run(argv, cwd=cwd, env=clean_env(home),
                       capture_output=True, text=True)
    log.append(f"$ {' '.join(argv)}   (cwd={cwd})\nexit={p.returncode}\n{p.stdout}{p.stderr}")
    return p

def write(d, name, text):
    with open(os.path.join(d, name), "w") as f:
        f.write(text)

def check(name, passed, detail=""):
    results.append((name, bool(passed), detail))

with tempfile.TemporaryDirectory() as tmp:
    ref = os.path.join(tmp, "ref")
    wy = os.path.join(tmp, "wyag")
    os.makedirs(ref)
    os.makedirs(wy)

    # Reference state built with Git CLI.
    run(["git", "init", "-q"], ref, tmp)
    write(ref, "notes.txt", "alpha\n")
    write(ref, "my file.txt", "beta\n")
    run(["git", "add", "notes.txt"], ref, tmp)

    # Same state built with libwyag.py.
    init = run([sys.executable, LIBWYAG, "init"], wy, tmp)
    check("success: libwyag init exits 0 and creates .git",
          init.returncode == 0 and os.path.isdir(os.path.join(wy, ".git")),
          f"rc={init.returncode} err={init.stderr.strip()}")

    write(wy, "notes.txt", "alpha\n")
    write(wy, "my file.txt", "beta\n")
    add = run([sys.executable, LIBWYAG, "add", "notes.txt"], wy, tmp)
    check("success: libwyag add exits 0",
          add.returncode == 0, f"rc={add.returncode} err={add.stderr.strip()}")

    st = run([sys.executable, LIBWYAG, "status"], wy, tmp)
    check("success: libwyag status exits 0 inside a repo",
          st.returncode == 0, f"rc={st.returncode} err={st.stderr.strip()}")

    # Compare state with Git CLI.
    git_idx = run(["git", "ls-files", "--stage"], ref, tmp).stdout
    wy_idx = run(["git", "ls-files", "--stage"], wy, tmp).stdout
    check("state: index entries match Git CLI",
          git_idx == wy_idx and git_idx.strip() != "",
          f"git={git_idx.strip()!r} wyag={wy_idx.strip()!r}")

    git_hash = run(["git", "hash-object", "notes.txt"], ref, tmp).stdout.strip()
    wy_hash = run(["git", "hash-object", "notes.txt"], wy, tmp).stdout.strip()
    check("state: blob hash of notes.txt matches Git CLI",
          git_hash == wy_hash, f"git={git_hash} wyag={wy_hash}")

    staged = run(["git", "diff", "--cached", "--name-only"], wy, tmp).stdout.split()
    check("state: only notes.txt is staged",
          staged == ["notes.txt"], f"expected=['notes.txt'] actual={staged}")

    # Edge state: status outside any repository must fail.
    with tempfile.TemporaryDirectory() as outside:
        edge = run([sys.executable, LIBWYAG, "status"], outside, tmp)
        check("edge: libwyag status outside a repo exits non-zero",
              edge.returncode != 0,
              f"rc={edge.returncode} err={edge.stderr.strip()[-120:]}")

    # Native repository test.
    mt = run(["make", "test"], REPO, tmp)
    check("native: make test exits 0", mt.returncode == 0, f"rc={mt.returncode}")

# Zero-case guard.
check("guard: at least one check ran", len(results) > 0, f"count={len(results)}")

# Evidence files.
versions = subprocess.run(
    ["sh", "-c", "python3 --version; git --version; make --version | head -1; sw_vers 2>/dev/null"],
    capture_output=True, text=True).stdout
write(OUT, "tool-versions.txt", versions)
write(OUT, "commands-log.txt", "\n".join(log))

lines = [f"{'PASS' if ok else 'FAIL'}  {name}  {detail}" for name, ok, detail in results]
write(OUT, "check-results.txt", "\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if any(not ok for _, ok, _ in results) else 0)
