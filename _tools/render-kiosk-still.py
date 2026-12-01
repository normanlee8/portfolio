"""Renders the assembled Price Portal kiosk on its own, as a picture, for the Work page in Safari.

Safari (on Macs, iPhones and iPads alike) doesn't draw the kiosk's 3D panels in the right order: sides go missing or
show from inside, and the card reader disappears. So there the Work page shows this picture of the assembled kiosk,
drawn by Chrome, in the exact place of the live one (style.css, "Safari: the kiosk as a picture"). It's the kiosk
alone, on nothing, so the page's own drafting grid and pool of light still show around it.

Writes images/price-portal/kiosk-still-{light,dark}-{1000,2000}.webp (the number: the picture's height in pixels) and
prints where each sits, in cqh (the cover's height), for style.css. Run it again after changing the kiosk.
"""
import base64, functools, importlib.util, json, os, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("render_covers", os.path.join(ROOT, "_tools", "render-covers.py"))
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

COVER_H = 1000  # CSS px: the cover's height while drawing (sizes come out in cqh, so any height works)
COVER_W = 1600
PAD = 4  # CSS px of room around the kiosk's outline, for its soft edges

# Only the kiosk: the cover's background, drafting grid and pool of light stay live on the page; its frame back to
# the plain box (the Work page's own shift and scale apply to the picture just as they do to the live kiosk)
PREPARE_JS = """
(async (dark) => {
    const root = document.documentElement;
    root.classList.remove("low-gfx", "flat-kiosk");
    root.classList.toggle("dark-theme", dark);
    const cover = document.querySelector(".work-cinema .cover-kiosk");
    const slide = cover.closest(".cinema-slide");
    const style = document.createElement("style");
    style.textContent = `
        html, body, .work-cinema { background: transparent !important; }
        body *:not(.render-slide, .render-slide *) { visibility: hidden !important; }
        .render-slide, .render-slide * { visibility: visible !important; }
        .render-slide { transform: none !important; transition: none !important; z-index: 99 !important; }
        .render-slide :is(.cinema-scrim-bottom, .cinema-slide-ui, .kiosk-still) { display: none !important; }
        .render-slide .cover-kiosk { background: none !important; }
        .render-slide .cover-kiosk::before, .render-slide .cover-kiosk::after { content: none !important; }
        .render-slide .kiosk-viewport { inset: 0 !important; transform: none !important; translate: none !important; }
        .render-slide *, .render-slide *::before, .render-slide *::after { transition: none !important; will-change: auto !important; }
    `;
    document.head.append(style);
    slide.classList.add("render-slide");
    cover.classList.remove("is-flat", "is-warm");
    cover.classList.add("is-live", "is-assembled");
    await document.fonts.ready;
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    const box = cover.querySelector(".kiosk-viewport").getBoundingClientRect();
    let l = Infinity, t = Infinity, r = -Infinity, b = -Infinity;
    cover.querySelectorAll(".kiosk-rig *").forEach((el) => {
        const q = el.getBoundingClientRect();
        if (!q.width || !q.height) return;
        l = Math.min(l, q.left); t = Math.min(t, q.top); r = Math.max(r, q.right); b = Math.max(b, q.bottom);
    });
    return { box: [box.left, box.top, box.width, box.height], rect: [l, t, r, b] };
})
"""


def main():
    port = rc.free_port()
    server = rc.QuietServer(("127.0.0.1", port), functools.partial(rc.Handler, directory=ROOT))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = rc.Browser()
    try:
        browser.send("Page.enable")
        browser.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
        browser.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference"}]})
        for theme in ("light", "dark"):
            for height in (1000, 2000):
                # drawn at a density that makes the kiosk about `height` pixels tall, then cropped to it
                browser.send("Emulation.setDeviceMetricsOverride", {"width": COVER_W, "height": COVER_H, "deviceScaleFactor": 1, "mobile": False})
                browser.send("Page.navigate", {"url": f"http://127.0.0.1:{port}/work/"})
                browser.wait_for_load()
                time.sleep(0.5)
                m = browser.send("Runtime.evaluate", {"expression": f"({PREPARE_JS})({json.dumps(theme == 'dark')})",
                                                      "awaitPromise": True, "returnByValue": True})["result"]["value"]
                l, t, r, b = m["rect"]
                l, t, r, b = l - PAD, t - PAD, r + PAD, b + PAD
                scale = height / (b - t)
                browser.send("Emulation.setDeviceMetricsOverride", {"width": COVER_W, "height": COVER_H, "deviceScaleFactor": scale, "mobile": False})
                time.sleep(0.6)
                shot = browser.send("Page.captureScreenshot", {"format": "webp", "quality": 90, "fromSurface": True,
                                                               "clip": {"x": l, "y": t, "width": r - l, "height": b - t, "scale": 1}})
                out = os.path.join(ROOT, "images", "price-portal", f"kiosk-still-{theme}-{height}.webp")
                with open(out, "wb") as fh:
                    fh.write(base64.b64decode(shot["data"]))
                bx, by, bw, bh = m["box"]
                cq = lambda px: px / bh * 100
                print(f"{os.path.relpath(out, ROOT)}  {os.path.getsize(out) // 1024} KB")
        print(f"place (cqh of the cover, from the frame's top center): left {cq(l - (bx + bw / 2)):.3f}  top {cq(t - by):.3f}  "
              f"width {cq(r - l):.3f}  height {cq(b - t):.3f}")
    finally:
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
