"""Generate extension/icons/icon{16,32,48,128}.png (blue rounded tile, white shield, check)."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "extension" / "icons"
N = 1024  # supersample


def tile():
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    grad = Image.new("RGBA", (N, N))
    px = grad.load()
    top, bot = (86, 170, 255), (0, 96, 220)
    for y in range(N):
        t = y / (N - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,)
        for x in range(N):
            px[x, y] = c
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, N - 1, N - 1), radius=int(N * 0.23), fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    cx = N / 2
    # shield outline polygon (top flat with soft shoulders, pointed bottom)
    pts = [
        (cx, N * 0.17),
        (N * 0.76, N * 0.28),
        (N * 0.76, N * 0.52),
        (N * 0.70, N * 0.68),
        (cx, N * 0.84),
        (N * 0.30, N * 0.68),
        (N * 0.24, N * 0.52),
        (N * 0.24, N * 0.28),
    ]
    d.polygon(pts, fill=(255, 255, 255, 255))
    # check mark in blue
    w = int(N * 0.07)
    chk = [(N * 0.39, N * 0.50), (N * 0.47, N * 0.59), (N * 0.62, N * 0.40)]
    d.line(chk, fill=(0, 100, 225, 255), width=w, joint="curve")
    for x, y in (chk[0], chk[2]):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=(0, 100, 225, 255))
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    base = tile()
    for size in (16, 32, 48, 128):
        base.resize((size, size), Image.LANCZOS).save(OUT / f"icon{size}.png")
        print("wrote", OUT / f"icon{size}.png")
