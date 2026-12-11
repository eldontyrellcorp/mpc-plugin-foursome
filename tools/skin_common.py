"""skin_common.py - drawing and TUI.json helpers shared by make_skin.py.

The JSON builders follow docs/ui-reference.md of the MPC Plugin SDK: an object is an ordered list of
(key, value) pairs because the overlay widgets need two "version" keys.
"""

import json
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 3                                    # supersampling of everything drawn here
W, H = 1280, 628

# ------------------------------------------------------------------------------------------ colours
PANEL = (21, 21, 23)
PANEL_HI = (30, 30, 33)
SILK = (240, 240, 238)
SILK_DIM = (150, 150, 154)
RED = (226, 38, 42)
LED_ON = (255, 54, 44)
LED_OFF = (74, 18, 18)
WINDOW = (14, 4, 4)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


# ------------------------------------------------------------------------------------------ fonts
FONTS = {
    "bold": "/usr/share/fonts/truetype/roboto/unhinted/RobotoCondensed-Bold.ttf",
    "medium": "/usr/share/fonts/truetype/roboto/unhinted/RobotoCondensed-Medium.ttf",
}
for _k, _p in FONTS.items():
    if not os.path.isfile(_p):
        FONTS[_k] = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_fonts = {}


def font(size, kind="bold"):
    key = (size, kind)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONTS[kind], size)
    return _fonts[key]


def text(d, xy, s, size, fill, kind="bold", anchor="la", spacing=0.0):
    f = font(int(size * SS), kind)
    x, y = xy[0] * SS, xy[1] * SS
    if not spacing:
        d.text((x, y), s, font=f, fill=fill, anchor=anchor)
        return
    widths = [d.textlength(c, font=f) for c in s]
    total = sum(widths) + spacing * SS * (len(s) - 1)
    if anchor[0] == "m":
        x -= total / 2
    elif anchor[0] == "r":
        x -= total
    for c, w in zip(s, widths):
        d.text((x, y), c, font=f, fill=fill, anchor="l" + anchor[1])
        x += w + spacing * SS


def text_width(d, s, size, kind="bold", spacing=0.0):
    f = font(int(size * SS), kind)
    return d.textlength(s, font=f) / SS + spacing * max(0, len(s) - 1)


def canvas(w, h, fill=(0, 0, 0, 0)):
    return Image.new("RGBA", (int(w * SS), int(h * SS)), fill)


def down(img):
    return img.resize((img.width // SS, img.height // SS), Image.LANCZOS)


def rr(d, box, r, fill=None, outline=None, width=1):
    x0, y0, x1, y1 = [v * SS for v in box]
    d.rounded_rectangle((x0, y0, x1, y1), radius=r * SS, fill=fill, outline=outline, width=max(1, int(width * SS)))


def vgrad(w, h, top, bottom):
    g = Image.new("RGBA", (1, int(h)))
    for y in range(int(h)):
        g.putpixel((0, y), mix(top, bottom, y / max(1, h - 1)) + (255,))
    return g.resize((int(w), int(h)))


def line(d, p0, p1, fill, width=1.0):
    d.line((p0[0] * SS, p0[1] * SS, p1[0] * SS, p1[1] * SS), fill=fill, width=max(1, int(width * SS)))


def disc(d, cx, cy, r, fill=None, outline=None, width=1):
    d.ellipse(((cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS), fill=fill, outline=outline, width=max(1, int(width * SS)))


# ------------------------------------------------------------------------------------------ TUI JSON
class O(list):
    """An object as an ordered list of (key, value) pairs."""


def obj(*pairs):
    return O(pairs)


def dumps(o):
    if isinstance(o, O):
        return "{" + ", ".join(json.dumps(k) + ": " + dumps(v) for k, v in o) + "}"
    if isinstance(o, (list, tuple)):
        return "[" + ", ".join(dumps(v) for v in o) + "]"
    return json.dumps(o)


TRANSPARENT = obj(("version", 1), ("focussed", obj(("version", 1), ("colour", "0"), ("image", ""))),
                  ("unfocussed", obj(("version", 1), ("colour", "0"), ("image", ""))))


def bounds(rect, focus="No", invalid="Show", when="Always", enabling=None):
    pairs = [("version", 2 if enabling else 1), ("acceptsHWFocus", focus), ("showWhenDataModelInvalid", invalid),
             ("whenVisible", when), ("boundsType", "Absolute"), ("bounds", "%g %g %g %g" % tuple(rect))]
    if enabling:
        pairs.append(("additionalInvalidatingHandles", list(enabling)))
    return obj(*pairs)


def entry(name, typ, data, rect, remap=None, enabling=None, **kw):
    return obj(("version", 2),
               ("componentData", obj(("version", 1), ("name", name), ("type", typ), ("data", data))),
               ("handle remapping", obj(("version", 1), ("map", [obj(("key", k), ("value", v)) for k, v in (remap or [])]))),
               ("bounds", bounds(rect, enabling=enabling, **kw)))


def action(on, handler, extra=""):
    return obj(("version", 1), ("onAction", on), ("handler", handler), ("handleName", "Data"), ("additionalData", extra))


def component(children, overlay, double_click=True):
    acts = [action("Mouse Down", "Q-Link")]
    if double_click:
        acts.append(action("Double Click", "Show Overlay", overlay))
    acts.append(action("Enter Pressed", "Show Overlay", overlay))
    return obj(("version", 2), ("actions", acts), ("backgroundData", TRANSPARENT), ("ignoreMousePresses", False),
               ("disableCoarseDataWheel", False), ("componentsData", children))


def text_style(height, colour, just, style="SemiBold", case="Original", name="Titillium Web"):
    return obj(("version", 1), ("font", obj(("version", 1), ("name", name), ("style", style), ("height", float(height)))),
               ("colour", colour), ("justification", just), ("case", case))


def label(kind, rect, height, colour, just, style="SemiBold", case="Original", handle="Data", remap=None, enabling=None, txt=None, font_name="Titillium Web"):
    data = [("version", 1), ("textStyle", text_style(height, colour, just, style, case, font_name)), ("type", kind), ("handleName", handle)]
    if txt is not None:
        data.append(("text", txt))
    return entry(kind.lower(), "Label", obj(*data), rect, remap=remap, enabling=enabling)


def focus_ring(w, h, inset=3.0, colour="ffff4030"):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "14ff4030"), ("outlineColour", colour),
                                       ("backgroundInset", inset), ("outlineThickness", 2.0)),
                 (0, 0, w, h), when="WhenFocussed")


def button(name, on, off, bid, n, rect, gesture="Instant", handle="Data"):
    return entry(name, "Button", obj(("version", 2), ("onImage", on), ("offImage", off), ("buttonId", bid),
                                     ("numButtonsInGroup", n), ("handleName", handle), ("gestureBehaviour", gesture)), rect)


def overlay_component(typ, data_pairs):
    focus_lost = [obj(("version", 1), ("onAction", "Focus Lost"), ("handler", "Focus Lost"), ("handleName", "Focus Lost"), ("additionalData", ""))]
    data = O([data_pairs[0], ("version", 1), ("actions", focus_lost)] + data_pairs[1:])
    dark = obj(("version", 1), ("focussed", obj(("version", 1), ("colour", "ff141416"), ("image", ""))),
               ("unfocussed", obj(("version", 1), ("colour", "ff141416"), ("image", ""))))
    return obj(("version", 2), ("actions", []), ("backgroundData", dark), ("ignoreMousePresses", True), ("disableCoarseDataWheel", False),
               ("componentsData", [entry("overlay", typ, data, (0, 0, 1280, 800))]))


def knob_overlay(polarity):
    return overlay_component("KnobOverlay", [("version", 2), ("overlayType", "Knob With Header"), ("scaleType", "Linear"),
                                             ("polarityType", polarity), ("showMinusSign", True), ("handleName", "Data")])


def menu_overlay():
    return overlay_component("MenuOverlay", [("version", 1), ("withNumbers", False), ("handleName", "Data")])
