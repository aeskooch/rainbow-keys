"""Rainbow Keys helper.

Listens for YouTube links sent from the Rainbow Keys app (through ntfy.sh),
turns the song's audio into notes with Spotify's Basic Pitch, and uploads the
result to this GitHub repository so it appears in the app's song list.
Run it from inside a clone of the rainbow-keys repository.
"""
import json, re, subprocess, sys, time, traceback
from datetime import datetime, timezone
from pathlib import Path

import requests

TOPIC = "rk-04fb5cb740a469c774f1"
NTFY = "https://ntfy.sh"
MAX_SECONDS = 8 * 60
REPO = Path(__file__).resolve().parent.parent
SONGS = REPO / "songs"
INDEX = SONGS / "index.json"
WORK = Path(__file__).resolve().parent / "work"
STATE = Path(__file__).resolve().parent / "state.json"
YT_ID = re.compile(r"(?:youtu\.be/|v=|shorts/|embed/|live/)([\w-]{11})")


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def status(vid, state, text, **extra):
    body = {"id": vid, "state": state, "text": text, **extra}
    try:
        requests.post(f"{NTFY}/{TOPIC}-status", data=json.dumps(body).encode(), timeout=15)
    except Exception as e:
        log("status send failed:", e)
    log(vid, state, text)


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def load_index():
    try:
        return json.loads(INDEX.read_text(encoding="utf-8"))
    except Exception:
        return []


def download(vid):
    import imageio_ffmpeg, yt_dlp
    WORK.mkdir(exist_ok=True)
    for f in WORK.glob(f"{vid}.*"):
        f.unlink()
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(WORK / f"{vid}.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}],
        "match_filter": yt_dlp.utils.match_filter_func(f"duration <= {MAX_SECONDS}"),
    }
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
    wav = WORK / f"{vid}.wav"
    if not wav.exists():
        raise RuntimeError("Song is longer than 8 minutes or could not be downloaded")
    return wav, info.get("title") or vid


def transcribe(wav, out):
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict
    _, midi, _ = predict(str(wav), ICASSP_2022_MODEL_PATH, onset_threshold=0.6,
                         frame_threshold=0.35, minimum_note_length=110)
    midi.write(str(out))
    return sum(len(i.notes) for i in midi.instruments)


def clean_title(t):
    t = re.sub(r"[\(\[].*?[\)\]]", "", t)
    t = re.sub(r"(?i)\b(easy|piano|tutorial|cover|synthesia|slow|how to play|sheet music|official|video|lyrics)\b", "", t)
    t = re.sub(r"[|\-–—:]+", " ", t)
    return re.sub(r"\s+", " ", t).strip() or "My song"


def handle(vid):
    idx = load_index()
    if any(s["yt"] == vid for s in idx):
        status(vid, "ready", "Already in your songs!")
        return
    status(vid, "working", "Getting the song...")
    wav, title = download(vid)
    status(vid, "working", "Listening for the notes...", title=title)
    out = SONGS / f"{vid}.mid"
    n = transcribe(wav, out)
    if n < 8:
        out.unlink(missing_ok=True)
        raise RuntimeError("Could not hear clear piano notes in that video")
    status(vid, "working", "Adding it to your songs...", title=title)
    try:
        git("pull", "--rebase", "--autostash")
    except subprocess.CalledProcessError as e:
        log("pull failed:", e.stderr)
    idx = load_index()
    idx.append({"yt": vid, "title": clean_title(title), "fullTitle": title, "file": f"songs/{vid}.mid",
                "notes": n, "added": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    INDEX.write_text(json.dumps(idx, indent=1, ensure_ascii=False), encoding="utf-8")
    git("add", str(out), str(INDEX))
    git("commit", "-m", f"Add song: {clean_title(title)}")
    git("push")
    wav.unlink(missing_ok=True)
    status(vid, "ready", "Ready to play!", title=clean_title(title), file=f"songs/{vid}.mid")


def main():
    state = {}
    try:
        state = json.loads(STATE.read_text())
    except Exception:
        pass
    log(f"Rainbow Keys helper listening on {TOPIC}")
    while True:
        since = state.get("since", "10m")
        try:
            with requests.get(f"{NTFY}/{TOPIC}/json", params={"since": since}, stream=True, timeout=(15, 90)) as r:
                for line in r.iter_lines():
                    if not line:
                        continue
                    m = json.loads(line)
                    if m.get("event") != "message":
                        continue
                    state["since"] = m["id"]
                    STATE.write_text(json.dumps(state))
                    hit = YT_ID.search(m.get("message", ""))
                    if not hit:
                        continue
                    vid = hit.group(1)
                    try:
                        handle(vid)
                    except Exception as e:
                        traceback.print_exc()
                        status(vid, "error", str(e)[:200] or "Something went wrong")
        except requests.exceptions.RequestException as e:
            log("connection dropped, retrying:", type(e).__name__)
            time.sleep(5)
        except KeyboardInterrupt:
            sys.exit(0)


if __name__ == "__main__":
    if sys.stdout is None or sys.stderr is None:  # pythonw (Windows background task): log to a file
        sys.stdout = sys.stderr = open(Path(__file__).resolve().parent / "helper.log", "a",
                                       encoding="utf-8", buffering=1)
    if len(sys.argv) > 1:
        hit = YT_ID.search(sys.argv[1])
        handle(hit.group(1) if hit else sys.argv[1])
    else:
        main()
