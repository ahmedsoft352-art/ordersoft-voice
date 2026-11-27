# -*- coding: utf-8 -*-
import re
import urllib.parse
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

async def app(scope, receive, send):
    if scope["type"] != "http":
        return
    method = scope.get("method", "GET").upper()
    cors = [
        (b"access-control-allow-origin", b"*"),
        (b"access-control-allow-methods", b"GET, OPTIONS"),
        (b"access-control-allow-headers", b"Content-Type"),
    ]
    if method == "OPTIONS":
        await send({"type": "http.response.start", "status": 204, "headers": cors})
        await send({"type": "http.response.body", "body": b""})
        return

    qs = urllib.parse.parse_qs(scope.get("query_string", b"").decode("utf-8", errors="ignore"))
    text = polish_arabic_text((qs.get("text") or [""])[0])
    v = (qs.get("voice") or [DEFAULT_VOICE])[0].strip()
    r = (qs.get("rate") or ["-6%"])[0].strip()
    if v not in ALLOWED_VOICES:
        v = DEFAULT_VOICE
    if not re.match(r"^[+-]\d{1,2}%$", r):
        r = "-6%"

    if not text:
        html = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OrderSoft Voice</title>
<style>body{background:#060a14;color:#f8fafc;font-family:Segoe UI,Tahoma,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px}
.box{background:#0f172a;border:1.5px solid rgba(56,189,248,.6);border-radius:20px;padding:22px;width:100%;max-width:460px}
.row{display:flex;align-items:center;justify-content:space-between;background:#070c18;border:1px solid #1e293b;border-radius:12px;padding:11px 13px;margin-bottom:9px}
button{border:0;border-radius:9px;padding:7px 14px;font-weight:700;cursor:pointer;background:linear-gradient(90deg,#0ea5e9,#10b981);color:#fff}</style></head>
<body><div class="box"><h2 style="color:#38bdf8;margin-top:0">سيرفر صوت OrderSoft شغال بنجاح</h2>
<div class="row"><span>فاطمة — عربي فخم وواضح</span><button onclick="t('ar-AE-FatimaNeural')">▶ تجربة</button></div>
<div class="row"><span>سلمى — مصري</span><button onclick="t('ar-EG-SalmaNeural')">▶ تجربة</button></div>
<div class="row"><span>زارية — عربي ناعم</span><button onclick="t('ar-SA-ZariyahNeural')">▶ تجربة</button></div>
<div class="row"><span>سناء — نطق واضح</span><button onclick="t('ar-JO-SanaNeural')">▶ تجربة</button></div>
<div class="row"><span>ليلى — ناعم وهادي</span><button onclick="t('ar-LB-LaylaNeural')">▶ تجربة</button></div></div>
<script>let a=null;function t(v){if(a)a.pause();a=new Audio('/api/tts?voice='+encodeURIComponent(v)+'&text='+encodeURIComponent('العميل مصطفى قارب على موعد التسليم'));a.play();}</script></body></html>""".encode("utf-8")
        await send({"type": "http.response.start", "status": 200, "headers": cors + [(b"content-type", b"text/html; charset=utf-8")]})
        await send({"type": "http.response.body", "body": html})
        return

    try:
        mp3 = await _synth_mp3(text, v, r)
        if not mp3:
            raise RuntimeError("Empty audio")
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": cors + [
                (b"content-type", b"audio/mpeg"),
                (b"cache-control", b"public, max-age=86400, s-maxage=86400"),
                (b"content-length", str(len(mp3)).encode("ascii")),
            ],
        })
        await send({"type": "http.response.body", "body": mp3})
    except Exception as exc:
        body = str(exc).encode("utf-8")
        await send({"type": "http.response.start", "status": 500, "headers": cors + [(b"content-type", b"text/plain; charset=utf-8")]})
        await send({"type": "http.response.body", "body": body})

handler = app
