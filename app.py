#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OrderSoft Cloud Arabic Female Voice Server (Hugging Face Spaces - Port 7860)
Works on ALL Android, iPhone, Chrome, and Edge browsers via HTTPS — 100% Free!
"""
import asyncio
import hashlib
import json
import os
import re
import urllib.parse
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import edge_tts

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "7860"))
CONFIG_FILE = "/tmp/voice_config.json"

VOICES = [
    ("ar-AE-FatimaNeural", "فاطمة — عربي فخم وواضح"),
    ("ar-EG-SalmaNeural", "سلمى — مصري"),
    ("ar-SA-ZariyahNeural", "زارية — عربي ناعم ورسمي"),
    ("ar-JO-SanaNeural", "سناء — نطق واضح جداً"),
    ("ar-LB-LaylaNeural", "ليلى — ناعم وهادي"),
]
ALLOWED_VOICES = {v[0] for v in VOICES}

CACHE_MAX = 250
_audio_cache = OrderedDict()


def load_config():
    cfg = {"voice": "ar-AE-FatimaNeural", "rate": "-6%"}
    try:
        if os.path.exists(CONFIG_FILE):
            data = json.load(open(CONFIG_FILE, "r", encoding="utf-8"))
            if data.get("voice") in ALLOWED_VOICES:
                cfg["voice"] = data["voice"]
            if isinstance(data.get("rate"), str) and re.match(r"^[+-]\d{1,2}%$", data["rate"]):
                cfg["rate"] = data["rate"]
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def polish_arabic_text(text: str) -> str:
    t = " ".join(str(text or "").strip().split())[:260]
    t = t.replace("قارب على موعد التسليم", "قارَبَ على مَوْعِدِ التسليم")
    t = t.replace("تجاوز موعده ولم يتم تسليمه بعد", "تَجاوَزَ مَوْعِدَهُ وَلَمْ يَتِمَّ تسليمُهُ بَعْد")
    return t


async def _synth_mp3(text: str, voice: str, rate: str) -> bytes:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch="+0Hz")
    chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def get_mp3_cached(text: str, voice_override: str = "", rate_override: str = "") -> bytes:
    cfg = load_config()
    voice = voice_override if voice_override in ALLOWED_VOICES else cfg["voice"]
    rate = rate_override if re.match(r"^[+-]\d{1,2}%$", rate_override or "") else cfg["rate"]
    clean = polish_arabic_text(text)
    if not clean:
        return b""
    key = hashlib.sha1(f"{voice}|{rate}|{clean}".encode("utf-8")).hexdigest()
    if key in _audio_cache:
        _audio_cache.move_to_end(key)
        return _audio_cache[key]
    mp3 = asyncio.run(_synth_mp3(clean, voice, rate))
    if mp3:
        _audio_cache[key] = mp3
        if len(_audio_cache) > CACHE_MAX:
            _audio_cache.popitem(last=False)
    return mp3


class CloudVoiceHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/health":
            cfg = load_config()
            body = json.dumps({"status": "ok", **cfg}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self._cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/set_voice":
            v = (qs.get("voice") or [""])[0].strip()
            r = (qs.get("rate") or [""])[0].strip()
            cfg = load_config()
            if v in ALLOWED_VOICES:
                cfg["voice"] = v
            if re.match(r"^[+-]\d{1,2}%$", r):
                cfg["rate"] = r
            save_config(cfg)
            body = json.dumps({"status": "ok", **cfg}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self._cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/tts":
            text = (qs.get("text") or [""])[0].strip()
            v = (qs.get("voice") or [""])[0].strip()
            r = (qs.get("rate") or [""])[0].strip()
            if not text:
                self.send_response(400)
                self._cors_headers()
                self.end_headers()
                return
            try:
                mp3 = get_mp3_cached(text, v, r)
                if not mp3:
                    raise RuntimeError("Empty audio")
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(mp3)))
                self.end_headers()
                self.wfile.write(mp3)
            except Exception as exc:
                err = str(exc).encode("utf-8")
                self.send_response(500)
                self._cors_headers()
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(err)
            return

        cfg = load_config()
        rows = []
        for vid, vlabel in VOICES:
            active_cls = " active" if vid == cfg["voice"] else ""
            rows.append(
                f'<div class="row{active_cls}" id="row_{vid}">'
                f'<div class="vname">{vlabel}</div>'
                f'<div class="btns">'
                f'<button class="b1" onclick="testV(\'{vid}\')">▶ تجربة</button>'
                f'<button class="b2" onclick="pickV(\'{vid}\')">✓ اعتماد</button>'
                f'</div></div>'
            )
        rows_html = "\n".join(rows)

        html = f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OrderSoft Cloud Voice</title>
<style>
body{{background:#060a14;color:#f8fafc;font-family:Segoe UI,Tahoma,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px}}
.box{{background:#0f172a;border:1.5px solid rgba(56,189,248,.6);border-radius:20px;padding:22px;width:100%;max-width:460px;box-shadow:0 0 36px rgba(56,189,248,.18)}}
h2{{margin:0 0 6px;font-size:19px;color:#38bdf8}}
p{{margin:0 0 16px;font-size:13px;color:#94a3b8}}
.row{{display:flex;align-items:center;justify-content:space-between;gap:10px;background:#070c18;border:1px solid #1e293b;border-radius:12px;padding:11px 13px;margin-bottom:9px}}
.row.active{{border-color:#10b981;background:rgba(16,185,129,.12)}}
.vname{{font-weight:700;font-size:14px}}
.btns{{display:flex;gap:6px}}
button{{border:0;border-radius:9px;padding:7px 12px;font-weight:700;cursor:pointer;font-size:12px}}
.b1{{background:#1e293b;color:#bae6fd}}
.b2{{background:linear-gradient(90deg,#0ea5e9,#10b981);color:#fff}}
#msg{{margin-top:12px;font-size:13px;color:#34d399;text-align:center;min-height:20px;font-weight:700}}
</style></head>
<body><div class="box">
<h2>سيرفر صوت OrderSoft السحابي شغال بنجاح</h2>
<p>يعمل على الموبايل (أندرويد وآيفون) والكمبيوتر مجاناً بدون Gemini.</p>
{rows_html}
<div id="msg">الصوت الافتراضي: {cfg['voice']}</div>
</div>
<script>
const sample="العميل مصطفى قارب على موعد التسليم";
let curAudio=null;
function testV(v){{if(curAudio)curAudio.pause();curAudio=new Audio('/tts?voice='+encodeURIComponent(v)+'&text='+encodeURIComponent(sample));curAudio.play();}}
async function pickV(v){{const r=await fetch('/set_voice?voice='+encodeURIComponent(v));if(r.ok){{document.querySelectorAll('.row').forEach(e=>e.classList.remove('active'));document.getElementById('row_'+v)?.classList.add('active');document.getElementById('msg').textContent='✅ تم اعتماد الصوت!';testV(v);}}}}
</script></body></html>""".encode("utf-8")

        self.send_response(200)
        self._cors_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)


if __name__ == "__main__":
    print(f"OrderSoft Cloud Voice Server running on http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), CloudVoiceHandler).serve_forever()
