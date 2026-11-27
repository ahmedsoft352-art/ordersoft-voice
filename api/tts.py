# -*- coding: utf-8 -*-
import asyncio
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler
import edge_tts

ALLOWED_VOICES = {
    "ar-AE-FatimaNeural",
    "ar-EG-SalmaNeural",
    "ar-SA-ZariyahNeural",
    "ar-JO-SanaNeural",
    "ar-LB-LaylaNeural",
}
DEFAULT_VOICE = "ar-AE-FatimaNeural"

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

class handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        text = polish_arabic_text((qs.get("text") or [""])[0])
        v = (qs.get("voice") or [DEFAULT_VOICE])[0].strip()
        r = (qs.get("rate") or ["-6%"])[0].strip()
        if v not in ALLOWED_VOICES:
            v = DEFAULT_VOICE
        if not re.match(r"^[+-]\d{1,2}%$", r):
            r = "-6%"
        if not text:
            self.send_response(400)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(b'{"status":"error","message":"missing text"}')
            return
        try:
            mp3 = asyncio.run(_synth_mp3(text, v, r))
            if not mp3:
                raise RuntimeError("Empty audio")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "public, max-age=86400, s-maxage=86400")
            self.send_header("Content-Length", str(len(mp3)))
            self.end_headers()
            self.wfile.write(mp3)
        except Exception as exc:
            self.send_response(500)
            self._cors()
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(str(exc).encode("utf-8"))
