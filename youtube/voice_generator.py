"""Generate English/Telugu narration audio using Edge TTS; no publishing is performed."""
from pathlib import Path
import argparse, asyncio, re, os
from dotenv import load_dotenv
load_dotenv()
def _spoken_text(script_path):
    text=script_path.read_text(encoding="utf-8")
    lines=[]
    for line in text.splitlines():
        line=line.strip()
        if not line: continue
        if line.startswith("#"): line=line.lstrip("#").strip()
        line=re.sub(r"[*`_]", "", line)
        if line.startswith("- "): line=line[2:]
        lines.append(line)
    return "\n".join(lines)
def _make_srt(text,out_path):
    # Approximate caption timing; retain SRT for manual correction before publication.
    words=text.split(); chunks=[" ".join(words[i:i+12]) for i in range(0,len(words),12)]
    def stamp(sec):
        ms=int(sec*1000); h=ms//3600000; m=(ms%3600000)//60000; s=(ms%60000)//1000; milli=ms%1000
        return f"{h:02}:{m:02}:{s:02},{milli:03}"
    blocks=[]
    for i,chunk in enumerate(chunks):
        start=i*4.5; end=start+max(3.5,len(chunk.split())/2.5)
        blocks.append(f"{i+1}\n{stamp(start)} --> {stamp(end)}\n{chunk}\n")
    out_path.write_text("\n".join(blocks),encoding="utf-8")
async def _synthesize(text,voice,out):
    try: import edge_tts
    except ImportError as exc: raise RuntimeError("Install TTS dependency: pip install edge-tts") from exc
    await edge_tts.Communicate(text,voice).save(str(out))
def generate_audio(script_path: Path) -> Path:
    script_path=Path(script_path)
    if not script_path.exists(): raise FileNotFoundError(script_path)
    text=_spoken_text(script_path)
    lang="_te_" in script_path.name
    voice=os.getenv("TTS_TE_VOICE","te-IN-ShrutiNeural") if lang else os.getenv("TTS_EN_VOICE","en-US-AriaNeural")
    audio=script_path.with_name(script_path.stem.replace("_script","_voice")+".mp3")
    asyncio.run(_synthesize(text,voice,audio))
    _make_srt(text,audio.with_suffix(".srt"))
    return audio
def prepare_narration(script_path: Path) -> Path:
    script_path=Path(script_path); out=script_path.with_name(script_path.stem.replace("_script","_narration")+".txt")
    out.write_text(_spoken_text(script_path),encoding="utf-8"); return out
def main():
    p=argparse.ArgumentParser(); p.add_argument("script",type=Path); p.add_argument("--audio",action="store_true")
    a=p.parse_args()
    print("Narration text:",prepare_narration(a.script))
    if a.audio: print("Audio:",generate_audio(a.script))
if __name__=="__main__": main()
