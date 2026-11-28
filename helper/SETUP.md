# Set up the Rainbow Keys helper on an always-on server

Instructions for the Claude (or person) setting this up. The helper listens for YouTube links sent by the
Rainbow Keys app through ntfy.sh, turns the audio into notes with Basic Pitch, and pushes
`songs/<id>.mid` + `songs/index.json` to https://github.com/aeskooch/rainbow-keys.

**This server also runs Interactive Brokers software. The helper must never starve it:**
lowest CPU priority, one song at a time, and a hard memory cap of 2 GB.

## Steps

1. Report the OS, total and free RAM, and whether the server is on a home/office connection or a cloud provider.
2. Install git and Python **3.10 or 3.11** (Basic Pitch does not support 3.12+ yet).
   Linux: use the distro packages, or `uv python install 3.11`. Windows: `winget install Python.Python.3.11`.
3. Clone the repo: `git clone https://github.com/aeskooch/rainbow-keys ~/rainbow-keys` (or `%USERPROFILE%\rainbow-keys`).
4. Make a venv in `helper/.venv` and `pip install -r helper/requirements.txt`.
   If TensorFlow will not install, use `pip install basic-pitch[onnx]` or add `onnxruntime`; Basic Pitch picks whichever backend exists.
5. Give git push access to the repo, scoped as narrowly as possible: a fine-grained GitHub token limited to
   `aeskooch/rainbow-keys` with Contents read/write, stored in the git credential helper. Set `user.name`/`user.email` in the clone. Check with `git push --dry-run`.
   Ask the owner for the token; never print it or commit it.
6. Test once from the repo folder:
   `helper/.venv/bin/python helper/rainbow_helper.py "ytsearch-picked URL of a short 'easy piano tutorial' video"`
   It should push a new song commit. If YouTube refuses ("Sign in to confirm you're not a bot"), report it: the server's IP is blocked and the helper should run on a home PC instead.
7. Run it as a service that restarts on failure and starts at boot:
   - **Linux (systemd):** a unit running `helper/.venv/bin/python helper/rainbow_helper.py` with
     `WorkingDirectory=<repo>`, `Nice=19`, `IOSchedulingClass=idle`, `CPUQuota=100%`, `MemoryMax=2G`, `Restart=always`, `RestartSec=10`, as the normal (non-root) user.
   - **Windows:** a Task Scheduler task "At startup", run whether user is logged on or not, priority 10 (lowest),
     action `helper\.venv\Scripts\pythonw.exe helper\rainbow_helper.py` started in the repo folder, restart on failure.
8. Report: Python version, the test song's commit hash, service status, and the helper's idle and peak memory.

Do not change anything belonging to the Interactive Brokers setup.
