# nue std

an 8x8 pixel font drawn for nue by k1ily. every glyph is original and was drawn by hand in `/usr/local/share/nue/nue-std.txt`. `build/nue-font.py` turns that file into `NueStd.ttf`: each ink pixel becomes a square outline, so the font stays sharp at 8, 16, 24 and 32 pixels. rebuild it with `python3 build/nue-font.py` on a host that has fontTools.
