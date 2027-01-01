# -*- coding: utf-8 -*-
"""
faster-whisper 词级转写 + 定稿TXT强制对齐 -> SRT
不依赖 eSpeak / aeneas。

模型缓存：通过 HF_HOME 指向脚本同级 models/ 目录
          （必须在 import faster_whisper 之前设置）
产物输出：SRT 默认也落脚本同级目录

用法:
    python 打轴.py 音频 定稿.txt [-o 输出.srt] [--model small] [--lang zh]

外部依赖: ffmpeg / ffprobe 在 PATH
Python  : pip install faster-whisper
"""
import argparse
import os
import re
import sys

# ------------------------------------------------------------------
# 脚本自己的目录：模型缓存 + 产物都落这里
# 关键：HF_HOME 必须在 import faster_whisper 之前设置
# ------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(SCRIPT_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)
os.environ["HF_HOME"] = MODEL_DIR
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

from faster_whisper import WhisperModel  # noqa: E402


def read_script(path):
    """读定稿：一句一行，自动去 BOM、空行"""
    with open(path, encoding="utf-8-sig") as f:
        return [ln.strip() for ln in f if ln.strip()]


def norm(s):
    """归一化：去标点空白，便于和 Whisper 词序列比对"""
    s = s.lower()
    return re.sub(r"[\s，。！？、；：“”‘’（）《》—…·,.!?;:\"'\(\)<>\[\]/-]", "", s)


def to_srt_time(t):
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return "%02d:%02d:%03d" % (h, m, s, ms) if False else "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def write_srt(segs, out):
    with open(out, "w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(segs, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, to_srt_time(start), to_srt_time(end), text))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("script")
    ap.add_argument("-o", "--out")
    ap.add_argument("--model", default="small",
                    help="tiny/base/small/medium/large-v3，中文建议 small 起步")
    ap.add_argument("--lang", default="zh")
    args = ap.parse_args()

    out = args.out or os.path.join(
        SCRIPT_DIR, os.path.splitext(os.path.basename(args.audio))[0] + ".srt"
    )
    lines = read_script(args.script)

    print("[0/3] 模型缓存目录：%s" % MODEL_DIR)
    print("[1/3] 定稿 %d 行；加载模型 %s …" % (len(lines), args.model))

    # 关键：不传任何目录参数，只靠 HF_HOME 环境变量决定模型落点
    model = WhisperModel(args.model, device="cpu", compute_type="int8")

    print("[2/3] 词级转写中（首次会下载模型，之后走缓存）…")
    segments, info = model.transcribe(
        args.audio,
        language=args.lang,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5,
    )
    words = []
    for seg in segments:
        for w in (seg.words or []):
            words.append((w.word, w.start, w.end))
    print("      转写出 %d 个词，语言=%s" % (len(words), info.language))

    if not words:
        print("[错误] 没转出任何词，检查音频/语言设置")
        sys.exit(1)

    print("[3/3] 用定稿对齐时间轴 …")
    script_tokens = [norm(x) for x in lines]
    word_tokens = [norm(w[0]) for w in words]

    if not any(script_tokens):
        print("[警告] 定稿归一化后为空，直接用 Whisper 分段")
        segs = [(words[i][1], words[i][2], lines[min(i, len(lines) - 1)])
                for i in range(len(words))]
        write_srt(segs, out)
        print("完成 →", out)
        return

    # 贪心对齐：逐行消耗词，按字符数匹配
    segs = []
    wi = 0
    for li, target in enumerate(script_tokens):
        if not target:
            st = words[wi][1] if wi < len(words) else 0.0
            en = words[wi][2] if wi < len(words) else 0.0
            segs.append((st, en, lines[li]))
            continue
        need = len(target)
        got = ""
        start = words[wi][1] if wi < len(words) else None
        end = start
        while wi < len(words) and len(got) < need:
            got += word_tokens[wi]
            end = words[wi][2]
            wi += 1
            if len(got) >= need + 2:
                break
        if start is None:
            start = end = 0.0
        segs.append((start, end, lines[li]))

    if wi < len(words) and segs:
        segs[-1] = (segs[-1][0], words[-1][2], segs[-1][2])

    write_srt(segs, out)
    print("完成 →", out)


if __name__ == "__main__":
    main()