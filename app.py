"""Save Me merge service: a still photo plus a song in, one MP4 out.

POST /merge  (multipart: photo, audio, optional seconds)  ->  video/mp4
GET  /health -> ok
"""
import os
import shutil
import subprocess
import tempfile

from flask import Flask, jsonify, request, send_file

app = Flask(__name__)

MAX_SECONDS = 30


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


@app.get("/")
@app.get("/health")
def health():
    return "saveme-merge ok"


@app.post("/merge")
def merge():
    photo = request.files.get("photo")
    audio = request.files.get("audio")
    if photo is None or audio is None:
        return jsonify(error="photo and audio are required"), 400
    try:
        seconds = float(request.form.get("seconds", MAX_SECONDS))
    except ValueError:
        seconds = MAX_SECONDS
    seconds = max(1.0, min(seconds, MAX_SECONDS))

    work = tempfile.mkdtemp(prefix="merge-")
    try:
        pext = os.path.splitext(photo.filename or "")[1] or ".jpg"
        aext = os.path.splitext(audio.filename or "")[1] or ".mp3"
        src_photo = os.path.join(work, "photo" + pext)
        src_audio = os.path.join(work, "audio" + aext)
        out = os.path.join(work, "out.mp4")
        photo.save(src_photo)
        audio.save(src_audio)

        cmd = [
            ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-i", src_photo,
            "-i", src_audio,
            "-t", ("%g" % seconds),
            "-r", "5",
            "-vf", "scale=720:720:force_original_aspect_ratio=decrease,"
                   "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart",
            out,
        ]
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=240)
        except subprocess.TimeoutExpired:
            return jsonify(error="encode timed out"), 504
        if done.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 2048:
            return jsonify(error="encode failed",
                           detail=done.stderr.decode("utf-8", "replace")[:600]), 500
        return send_file(out, mimetype="video/mp4", as_attachment=True,
                         download_name="saveme.mp4", max_age=0)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
