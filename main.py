#!/usr/bin/env python3
"""Render the 28 November 2026 world news as one 1024x1024 PNG.

Pure Python standard library. The program parses the subset TrueType
fonts shipped in fonts/, rasterises their glyphs, lays out a newspaper
page and writes a PNG. It makes no network requests and uses no
randomness, so repeated runs write identical bytes.

Layout: a dark header band with the date, a lead story, two columns of
stories, a short "also on" strip and a source footer.
"""

import math
import os
import struct
import zlib

WIDTH = 1024
HEIGHT = 1024
SUPERSAMPLE = 4

NAVY = (23, 32, 56)
GOLD = (198, 158, 43)
RED = (155, 27, 27)
INK = (26, 26, 26)
GRAY = (110, 110, 110)
RULE = (205, 205, 205)
SUBTITLE = (205, 210, 220)
WHITE = (255, 255, 255)

LEAD_HEADLINE = "Taiwan votes as Chinese warplanes circle the island"
LEAD_BODY = (
    "Taiwan held local elections across 22 cities and counties, with a "
    "referendum on reversing its nuclear-free energy policy, as China "
    "sent 33 warplanes and eight warships around the island."
)

LEFT_STORIES = [
    ("RUSSIA-UKRAINE", (139, 26, 26), "Record drone night over Russia",
     "Moscow says its defences downed 1,246 Ukrainian drones overnight, "
     "over 400 bound for Moscow, a record claim. Kyiv proposed a Black "
     "Sea ceasefire for food exports."),
    ("GAZA", (31, 58, 110), "Israeli strike kills two MSF staff",
     "A strike outside a clinic in Gaza City killed two staff of the "
     "medical charity Médecins Sans Frontières. It says 17 of its staff "
     "have now been killed in Gaza."),
    ("GERMANY", (107, 45, 143), "Germany passes record EUR 556bn budget",
     "The Bundestag passed a record 2027 budget by 317 votes to 260, with "
     "EUR 210.4bn in new borrowing and EUR 12bn in aid for Ukraine."),
]

RIGHT_STORIES = [
    ("AFGHANISTAN", (31, 58, 110), "Blast by Afghan school kills 7 pupils",
     "An explosion at a depot storing mining explosives beside a middle "
     "school in Kunar killed seven students and injured up to 99 people, "
     "officials said."),
    ("AUSTRALIA", (138, 109, 27), "Conservatives sweep Victoria",
     "Australia\u2019s conservatives won a landslide in Victoria\u2019s state "
     "election, ending 12 years of Labor government in the state."),
    ("KENYA", (30, 122, 52), "Cult leader guilty of 123 deaths",
     "A court found doomsday cult leader Paul Mackenzie guilty of the "
     "manslaughter of 123 followers he told to fast to death in Shakahola "
     "forest."),
]

STRIP = ("Argentina bars its central bank from printing money  |  Saudi "
         "defences down Houthi missile aimed at Riyadh  |  Spain votes "
         "Sunday in snap election")

FOOTER = ("Sources: AP, Reuters, RFE/RL  |  28 November 2026  |  "
          "One image, one day")


# ------------------------------------------------------------------ PNG

def _chunk(kind, payload):
    out = struct.pack(">I", len(payload)) + kind + payload
    return out + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def write_png(path, width, height, rgb):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + _chunk(b"IEND", b""))
    with open(path, "wb") as handle:
        handle.write(data)
    return len(data)


# ------------------------------------------------------------------ TTF

def _u16(buf, off):
    return struct.unpack_from(">H", buf, off)[0]


def _i16(buf, off):
    return struct.unpack_from(">h", buf, off)[0]


def _u32(buf, off):
    return struct.unpack_from(">I", buf, off)[0]


def _f2dot14(raw):
    value = raw if raw < 0x8000 else raw - 0x10000
    return value / 16384.0


def _cmap4(buf, off):
    mapping = {}
    seg_count = _u16(buf, off + 6) // 2
    end_base = off + 14
    start_base = end_base + 2 * seg_count + 2
    delta_base = start_base + 2 * seg_count
    range_base = delta_base + 2 * seg_count
    for i in range(seg_count):
        end = _u16(buf, end_base + 2 * i)
        start = _u16(buf, start_base + 2 * i)
        delta = _i16(buf, delta_base + 2 * i)
        roff = _u16(buf, range_base + 2 * i)
        if start == 0xFFFF and end == 0xFFFF:
            continue
        for code in range(start, end + 1):
            if roff == 0:
                glyph = (code + delta) & 0xFFFF
            else:
                addr = range_base + 2 * i + roff + 2 * (code - start)
                glyph = _u16(buf, addr)
                if glyph:
                    glyph = (glyph + delta) & 0xFFFF
            if glyph:
                mapping[code] = glyph
    return mapping


def _cmap12(buf, off):
    mapping = {}
    count = _u32(buf, off + 12)
    for i in range(count):
        go = off + 16 + i * 12
        start = _u32(buf, go)
        end = _u32(buf, go + 4)
        glyph = _u32(buf, go + 8)
        for code in range(start, end + 1):
            if glyph + (code - start):
                mapping[code] = glyph + (code - start)
    return mapping


class Font:
    """A TrueType font: cmap, glyph outlines, advances, rasterisation."""

    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.tables = {}
        count = _u16(self.data, 4)
        for i in range(count):
            off = 12 + i * 16
            tag = self.data[off:off + 4].decode("latin-1")
            self.tables[tag] = (_u32(self.data, off + 8),
                                _u32(self.data, off + 12))
        head, _ = self.tables["head"]
        self.units_per_em = _u16(self.data, head + 18)
        self.loc_format = _i16(self.data, head + 50)
        maxp, _ = self.tables["maxp"]
        self.glyph_count = _u16(self.data, maxp + 4)
        hhea, _ = self.tables["hhea"]
        self.ascent = _i16(self.data, hhea + 4)
        self.descent = _i16(self.data, hhea + 6)
        self.hmetric_count = _u16(self.data, hhea + 34)
        self.charmap = self._read_cmap()
        self._outline_cache = {}
        self._bitmap_cache = {}

    def _read_cmap(self):
        cmap_off, _ = self.tables["cmap"]
        mapping = {}
        for i in range(_u16(self.data, cmap_off + 2)):
            sub = cmap_off + 4 + i * 8
            fmt = _u16(self.data, cmap_off + _u32(self.data, sub + 4))
            if fmt == 4:
                mapping.update(_cmap4(self.data, cmap_off
                                      + _u32(self.data, sub + 4)))
            elif fmt == 12:
                mapping.update(_cmap12(self.data, cmap_off
                                       + _u32(self.data, sub + 4)))
        return mapping

    def advance(self, glyph):
        hmtx, _ = self.tables["hmtx"]
        if glyph < self.hmetric_count:
            return _u16(self.data, hmtx + 4 * glyph)
        return _u16(self.data, hmtx + 4 * (self.hmetric_count - 1))

    def _glyph_range(self, glyph):
        loca, _ = self.tables["loca"]
        if self.loc_format == 0:
            start = _u16(self.data, loca + 2 * glyph) * 2
            end = _u16(self.data, loca + 2 * (glyph + 1)) * 2
        else:
            start = _u32(self.data, loca + 4 * glyph)
            end = _u32(self.data, loca + 4 * (glyph + 1))
        glyf, _ = self.tables["glyf"]
        return glyf + start, glyf + end

    def outline(self, glyph):
        """Return (contours, x_min, y_min, x_max, y_max) in font units."""
        if glyph in self._outline_cache:
            return self._outline_cache[glyph]
        start, end = self._glyph_range(glyph)
        result = self._outline_at(start, end)
        self._outline_cache[glyph] = result
        return result

    def _outline_at(self, start, end):
        data = self.data
        if end - start < 10:
            return ([], 0, 0, 0, 0)
        n_contours = _i16(data, start)
        x_min = _i16(data, start + 2)
        y_min = _i16(data, start + 4)
        x_max = _i16(data, start + 6)
        y_max = _i16(data, start + 8)
        if n_contours < 0:
            return self._composite(start, x_min, y_min, x_max, y_max)
        if n_contours == 0:
            return ([], x_min, y_min, x_max, y_max)
        pos = start + 10
        ends = [_u16(data, pos + 2 * i) for i in range(n_contours)]
        pos += 2 * n_contours
        instr_len = _u16(data, pos)
        pos += 2 + instr_len
        total = ends[-1] + 1
        flags = []
        while len(flags) < total:
            flag = data[pos]
            pos += 1
            flags.append(flag)
            if flag & 0x08:
                rep = data[pos]
                pos += 1
                flags.extend([flag] * rep)
        xs = []
        x = 0
        for flag in flags:
            if flag & 0x02:
                step = data[pos]
                pos += 1
                x += step if flag & 0x10 else -step
            elif flag & 0x10:
                pass
            else:
                x += _i16(data, pos)
                pos += 2
            xs.append(x)
        ys = []
        y = 0
        for flag in flags:
            if flag & 0x04:
                step = data[pos]
                pos += 1
                y += step if flag & 0x20 else -step
            elif flag & 0x20:
                pass
            else:
                y += _i16(data, pos)
                pos += 2
            ys.append(y)
        contours = []
        first = 0
        for last in ends:
            contour = [(xs[i], ys[i], bool(flags[i] & 0x01))
                       for i in range(first, last + 1)]
            contours.append(contour)
            first = last + 1
        return (contours, x_min, y_min, x_max, y_max)

    def _composite(self, start, x_min, y_min, x_max, y_max):
        data = self.data
        pos = start + 10
        contours = []
        while True:
            flags = _u16(data, pos)
            comp = _u16(data, pos + 2)
            pos += 4
            if flags & 0x0001:
                arg1 = _i16(data, pos)
                arg2 = _i16(data, pos + 2)
                pos += 4
            else:
                arg1 = data[pos] if data[pos] < 128 else data[pos] - 256
                arg2 = data[pos + 1] if data[pos + 1] < 128 else data[pos + 1] - 256
                pos += 2
            if flags & 0x0002:
                dx, dy = arg1, arg2
            else:
                dx, dy = 0, 0
            if flags & 0x0008:
                sx = sy = _f2dot14(_u16(data, pos))
                s01 = s10 = 0.0
                pos += 2
            elif flags & 0x0040:
                sx = _f2dot14(_u16(data, pos))
                sy = _f2dot14(_u16(data, pos + 2))
                s01 = s10 = 0.0
                pos += 4
            elif flags & 0x0080:
                sx = _f2dot14(_u16(data, pos))
                s01 = _f2dot14(_u16(data, pos + 2))
                s10 = _f2dot14(_u16(data, pos + 4))
                sy = _f2dot14(_u16(data, pos + 6))
                pos += 8
            else:
                sx = sy = 1.0
                s01 = s10 = 0.0
            sub, _, _, _, _ = self.outline(comp)
            for contour in sub:
                moved = []
                for (px, py, on) in contour:
                    nx = px * sx + py * s10 + dx
                    ny = px * s01 + py * sy + dy
                    moved.append((nx, ny, on))
                contours.append(moved)
            if not (flags & 0x0020):
                break
        return (contours, x_min, y_min, x_max, y_max)

    def render_glyph(self, glyph, size):
        """Return (ink, width, height, off_x, off_y, advance_px).

        ink is a list of (pixel_index, alpha) pairs for the glyph bitmap,
        which covers off_x..off_x+width horizontally from the pen and
        off_y..off_y+height vertically from the baseline.
        """
        key = (glyph, size)
        hit = self._bitmap_cache.get(key)
        if hit is not None:
            return hit
        contours, x_min, y_min, x_max, y_max = self.outline(glyph)
        scale = size / self.units_per_em
        adv = self.advance(glyph) * scale
        if not contours:
            result = ([], 0, 0, 0, 0, adv)
            self._bitmap_cache[key] = result
            return result
        segments = _flatten(contours)
        ss = SUPERSAMPLE
        px0 = math.floor(x_min * scale)
        px1 = math.ceil(x_max * scale)
        py0 = math.floor(-y_max * scale)
        py1 = math.ceil(-y_min * scale)
        width = px1 - px0
        height = py1 - py0
        if width <= 0 or height <= 0:
            result = ([], 0, 0, 0, 0, adv)
            self._bitmap_cache[key] = result
            return result
        scaled = []
        for (ax, ay, bx, by) in segments:
            scaled.append(((ax * scale - px0) * ss, (-ay * scale - py0) * ss,
                           (bx * scale - px0) * ss, (-by * scale - py0) * ss))
        coverage = _fill(scaled, width, height, ss)
        ink = [(i, a) for i, a in enumerate(coverage) if a]
        result = (ink, width, height, px0, py0, adv)
        self._bitmap_cache[key] = result
        return result


def _add_quadratic(segments, p0, p1, p2):
    span = (abs(p0[0] - p1[0]) + abs(p1[0] - p2[0])
            + abs(p0[1] - p1[1]) + abs(p1[1] - p2[1]))
    steps = int(span / 24.0) + 4
    if steps > 32:
        steps = 32
    prev = p0
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
        segments.append((prev[0], prev[1], x, y))
        prev = (x, y)


def _flatten(contours):
    """Turn contours of (x, y, on_curve) points into line segments."""
    segments = []
    for contour in contours:
        if not contour:
            continue
        n = len(contour)
        on_curve = [i for i in range(n) if contour[i][2]]
        if not on_curve:
            mids = []
            for i in range(n):
                x0, y0, _ = contour[i]
                x1, y1, _ = contour[(i + 1) % n]
                mids.append(((x0 + x1) / 2.0, (y0 + y1) / 2.0))
            for i in range(n):
                _add_quadratic(segments, mids[i - 1], contour[i][:2],
                               mids[i])
            continue
        start_idx = on_curve[0]
        start = (contour[start_idx][0], contour[start_idx][1])
        cur = start
        idx = (start_idx + 1) % n
        remaining = n - 1
        count = 0
        while count < remaining:
            x, y, on = contour[idx]
            if on:
                segments.append((cur[0], cur[1], x, y))
                cur = (x, y)
                idx = (idx + 1) % n
                count += 1
            else:
                if count + 1 >= remaining:
                    _add_quadratic(segments, cur, (x, y), start)
                    cur = start
                    count += 1
                    idx = (idx + 1) % n
                else:
                    nidx = (idx + 1) % n
                    nx, ny, non = contour[nidx]
                    if non:
                        _add_quadratic(segments, cur, (x, y), (nx, ny))
                        cur = (nx, ny)
                        idx = (nidx + 1) % n
                        count += 2
                    else:
                        end = ((x + nx) / 2.0, (y + ny) / 2.0)
                        _add_quadratic(segments, cur, (x, y), end)
                        cur = end
                        idx = nidx
                        count += 1
        if cur != start:
            segments.append((cur[0], cur[1], start[0], start[1]))
    return segments


def _fill(segments, width, height, ss):
    """Non-zero winding scanline fill at ss supersampling, downsampled."""
    rows = [[] for _ in range(height * ss)]
    for (x0, y0, x1, y1) in segments:
        if y0 == y1:
            continue
        lo = y0 if y0 < y1 else y1
        hi = y1 if y0 < y1 else y0
        direction = 1 if y1 > y0 else -1
        r_first = int(math.ceil(lo - 0.5))
        r_last = int(math.ceil(hi - 0.5)) - 1
        if r_first < 0:
            r_first = 0
        if r_last > height * ss - 1:
            r_last = height * ss - 1
        if r_first > r_last:
            continue
        slope = (x1 - x0) / (y1 - y0)
        for r in range(r_first, r_last + 1):
            x = x0 + (r + 0.5 - y0) * slope
            rows[r].append((x, direction))
    buf = bytearray(width * ss * height * ss)
    for r, spans in enumerate(rows):
        if not spans:
            continue
        spans.sort(key=lambda item: item[0])
        winding = 0
        prev = None
        base = r * width * ss
        for (x, d) in spans:
            if winding != 0 and prev is not None and x > prev:
                p0 = int(math.ceil(prev - 0.5))
                p1 = int(math.ceil(x - 0.5)) - 1
                if p0 < 0:
                    p0 = 0
                if p1 > width * ss - 1:
                    p1 = width * ss - 1
                if p0 <= p1:
                    buf[base + p0:base + p1 + 1] = b"\x01" * (p1 - p0 + 1)
            winding += d
            prev = x
    out = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            total = 0
            for dy in range(ss):
                srow = (y * ss + dy) * width * ss + x * ss
                total += sum(buf[srow:srow + ss])
            out[y * width + x] = (total * 255) // (ss * ss)
    return bytes(out)


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, width, height, color=(255, 255, 255)):
        self.width = width
        self.height = height
        self.pixels = bytearray(bytes(color) * (width * height))

    def fill_rect(self, x, y, width, height, color):
        red, green, blue = color
        row = bytes((red, green, blue)) * width
        for yy in range(y, y + height):
            base = (yy * self.width + x) * 3
            self.pixels[base:base + width * 3] = row

    def blit(self, ink, width, x, y, color):
        red, green, blue = color
        canvas_w = self.width
        canvas_h = self.height
        pixels = self.pixels
        for pos, alpha in ink:
            row, col = divmod(pos, width)
            xx = x + col
            yy = y + row
            if xx < 0 or xx >= canvas_w or yy < 0 or yy >= canvas_h:
                continue
            idx = (yy * canvas_w + xx) * 3
            if alpha == 255:
                pixels[idx] = red
                pixels[idx + 1] = green
                pixels[idx + 2] = blue
            else:
                inv = 255 - alpha
                pixels[idx] = (red * alpha + pixels[idx] * inv) // 255
                pixels[idx + 1] = (green * alpha
                                   + pixels[idx + 1] * inv) // 255
                pixels[idx + 2] = (blue * alpha
                                   + pixels[idx + 2] * inv) // 255


# ------------------------------------------------------------------- text

def text_width(font, size, text, tracking=0.0):
    total = 0.0
    for ch in text:
        glyph = font.charmap.get(ord(ch), 0)
        total += font.advance(glyph) * size / font.units_per_em
    if len(text) > 1:
        total += tracking * (len(text) - 1)
    return total


def draw_text(canvas, font, size, x, baseline, text, color, tracking=0.0):
    pen = float(x)
    for i, ch in enumerate(text):
        glyph = font.charmap.get(ord(ch), 0)
        if glyph:
            ink, width, _height, off_x, off_y, adv = font.render_glyph(
                glyph, size)
            if ink:
                canvas.blit(ink, width, int(round(pen + off_x)),
                            int(round(baseline + off_y)), color)
            pen += adv
        else:
            space = font.charmap.get(32, 0)
            pen += font.advance(space) * size / font.units_per_em
        if i < len(text) - 1:
            pen += tracking
    return pen


def wrap_text(font, size, text, max_width):
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        trial = word if not current else current + " " + word
        if text_width(font, size, trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_lines(canvas, font, size, x, y, lines, line_height, color):
    for line in lines:
        draw_text(canvas, font, size, x, y, line, color)
        y += line_height
    return y


def draw_story(canvas, fonts, x, width, y, kicker, kicker_color,
               headline, body):
    serif_bold, sans, sans_bold = fonts
    draw_text(canvas, sans_bold, 15, x, y, kicker, kicker_color)
    y += 26
    y = draw_lines(canvas, serif_bold, 25, x, y,
                   wrap_text(serif_bold, 25, headline, width), 28, INK)
    y += 4
    y = draw_lines(canvas, sans, 16, x, y,
                   wrap_text(sans, 16, body, width), 20, INK)
    return y


# ------------------------------------------------------------------ page

def render_page(fonts):
    serif_bold, sans, sans_bold = fonts
    canvas = Canvas(WIDTH, HEIGHT)
    # header band
    canvas.fill_rect(0, 0, WIDTH, 150, NAVY)
    draw_text(canvas, sans_bold, 21, 48, 42, "THE WORLD IN ONE PAGE",
              GOLD, tracking=5.0)
    draw_text(canvas, serif_bold, 62, 48, 106, "28 NOVEMBER 2026", WHITE)
    draw_text(canvas, sans, 20, 48, 136,
              "The day\u2019s world news, at a glance  |  Saturday", SUBTITLE)
    canvas.fill_rect(48, 147, 928, 3, GOLD)
    # lead story
    y = 170
    draw_text(canvas, sans_bold, 17, 48, y, "LEAD STORY", RED)
    y += 40
    y = draw_lines(canvas, serif_bold, 44, 48, y,
                   wrap_text(serif_bold, 44, LEAD_HEADLINE, 928), 50, INK)
    y += 4
    y = draw_lines(canvas, sans, 19, 48, y,
                   wrap_text(sans, 19, LEAD_BODY, 928), 25, INK)
    y += 10
    canvas.fill_rect(48, y, 928, 1, RULE)
    col_top = y + 20
    # two columns of stories
    left_y = col_top
    for story in LEFT_STORIES:
        left_y = draw_story(canvas, fonts, 48, 448, left_y, *story)
        left_y += 14
    right_y = col_top
    for story in RIGHT_STORIES:
        right_y = draw_story(canvas, fonts, 528, 448, right_y, *story)
        right_y += 14
    y = max(left_y, right_y) + 6
    canvas.fill_rect(48, y, 928, 1, RULE)
    y += 22
    draw_text(canvas, sans_bold, 15, 48, y, "ALSO ON 28 NOVEMBER", INK)
    y += 24
    y = draw_lines(canvas, sans, 16, 48, y,
                   wrap_text(sans, 16, STRIP, 928), 21, INK)
    y += 10
    canvas.fill_rect(48, y, 928, 1, RULE)
    y += 18
    draw_text(canvas, sans, 13, 48, y, FOOTER, GRAY)
    return canvas.pixels


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    fonts_dir = os.path.join(here, "fonts")
    serif_bold = Font(os.path.join(fonts_dir, "DejaVuSerif-Bold.subset.ttf"))
    sans = Font(os.path.join(fonts_dir, "DejaVuSans.subset.ttf"))
    sans_bold = Font(os.path.join(fonts_dir, "DejaVuSans-Bold.subset.ttf"))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "entry.png")
    rgb = render_page((serif_bold, sans, sans_bold))
    size = write_png(out_path, WIDTH, HEIGHT, rgb)
    print("wrote", out_path, size, "bytes")


if __name__ == "__main__":
    main()
