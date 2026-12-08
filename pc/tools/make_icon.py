"""Draws pc/sidedesk/sidedesk.ico (the icon next to the Windows clock) with no libraries.

    python pc/tools/make_icon.py
"""
import os, struct

BG, FG, ACC = (0x0D, 0x13, 0x20), (0xEE, 0xF2, 0xF8), (0xE9, 0xB1, 0x49)


def draw(n):
    """n x n pixels, RGBA, drawn in a 108-unit space like the Android icon."""
    px = [[(0, 0, 0, 0)] * n for _ in range(n)]
    k = n / 108

    def inside_round(x, y, x0, y0, x1, y1, r):
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        cx = min(max(x, x0 + r), x1 - r); cy = min(max(y, y0 + r), y1 - r)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

    S = 4                                   # 4x4 samples per pixel: smooth edges
    for j in range(n):
        for i in range(n):
            acc = [0, 0, 0, 0]
            for sj in range(S):
                for si in range(S):
                    x = (i + (si + .5) / S) / k; y = (j + (sj + .5) / S) / k
                    c = None
                    if inside_round(x, y, 2, 2, 106, 106, 24):
                        c = BG
                        mon_out = inside_round(x, y, 18, 30, 76, 72, 6)
                        mon_in = inside_round(x, y, 24.5, 36.5, 69.5, 65.5, 2)
                        if mon_out and not mon_in:
                            c = FG
                        if 44 <= x <= 50 and 72 <= y <= 82:
                            c = FG
                        if inside_round(x, y, 34, 80, 60, 86, 3):
                            c = FG
                        if inside_round(x, y, 80, 38, 94, 74, 3):
                            c = ACC
                    if c:
                        acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]; acc[3] += 255
            m = S * S
            a = acc[3] // m
            px[j][i] = ((acc[0] * 255 // acc[3]) if a else 0, (acc[1] * 255 // acc[3]) if a else 0, (acc[2] * 255 // acc[3]) if a else 0, a)
    return px


def bmp(px):
    n = len(px)
    head = struct.pack('<IiiHHIIiiII', 40, n, n * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    rows = b''.join(bytes(b for (r, g, bl, a) in px[y] for b in (bl, g, r, a)) for y in range(n - 1, -1, -1))
    mask = b'\0' * (((n + 31) // 32) * 4 * n)
    return head + rows + mask


def main():
    sizes = [16, 20, 24, 32, 48]
    imgs = [bmp(draw(n)) for n in sizes]
    out = struct.pack('<HHH', 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    for n, im in zip(sizes, imgs):
        out += struct.pack('<BBBBHHII', n % 256, n % 256, 0, 0, 1, 32, len(im), off); off += len(im)
    out += b''.join(imgs)
    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sidedesk', 'sidedesk.ico')
    with open(dest, 'wb') as f:
        f.write(out)
    print('written', os.path.normpath(dest), len(out), 'bytes')


if __name__ == '__main__':
    main()
