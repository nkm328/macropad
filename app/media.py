"""대기화면 이미지/GIF를 TFT(160x128)용 GIF로 변환한다 (Pillow)."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps, ImageSequence

SCREEN = (160, 128)
MAX_BYTES = 1_000_000   # 보드 파일 영역(약 1.3MB) 안에 여유 있게
MAX_FRAMES = 200
MIN_DURATION = 20       # ms


def _fit(img: Image.Image, mode: str) -> Image.Image:
    img = img.convert("RGB")
    if mode == "fill":   # 화면을 꽉 채우고 넘치는 부분은 가운데 기준으로 자름
        return ImageOps.fit(img, SCREEN, Image.LANCZOS, centering=(0.5, 0.5))
    # fit: 전체가 보이게 줄이고 남는 부분은 검은색
    img = ImageOps.contain(img, SCREEN, Image.LANCZOS)
    canvas = Image.new("RGB", SCREEN, (0, 0, 0))
    canvas.paste(img, ((SCREEN[0] - img.width) // 2, (SCREEN[1] - img.height) // 2))
    return canvas


def _encode(frames: list[Image.Image], durations: list[int], colors: int) -> bytes:
    pal = [f.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
           for f in frames]
    buf = io.BytesIO()
    pal[0].save(buf, format="GIF", save_all=True, append_images=pal[1:], duration=durations,
                loop=0, disposal=1, optimize=False)
    return buf.getvalue()


def convert(path: str | Path, mode: str = "fit") -> tuple[bytes, dict]:
    """이미지/GIF를 160x128 GIF로 바꾼다. 용량이 크면 프레임 수와 색 수를 줄인다.

    반환: (GIF 바이트, 정보 dict: frames, bytes, colors, skipped)
    """
    frames, durations = [], []
    with Image.open(path) as src:  # 닫지 않으면 원본 파일이 잠겨 지우거나 옮길 수 없다
        for fr in ImageSequence.Iterator(src):
            frames.append(_fit(fr.copy(), mode))
            durations.append(max(MIN_DURATION, int(fr.info.get("duration", src.info.get("duration", 100)) or 100)))
            if len(frames) >= MAX_FRAMES:
                break

    step, colors = 1, 256
    while True:
        fs = frames[::step]
        # 건너뛴 프레임의 시간을 남은 프레임에 더해 재생 속도 유지
        ds = [sum(durations[i:i + step]) for i in range(0, len(durations), step)]
        data = _encode(fs, ds, colors)
        if len(data) <= MAX_BYTES:
            return data, {"frames": len(fs), "bytes": len(data), "colors": colors, "step": step}
        if colors > 64:
            colors //= 2
        elif len(fs) > 1:
            step *= 2
        else:
            raise ValueError("이미지가 너무 큽니다.")
