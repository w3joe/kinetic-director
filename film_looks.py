"""Art direction for Story's Blender stage, applied before rendering.

The set palette lives on mesh corners. Skies and halos are generated and packed
into the Blender file. A change of style never alters shot transforms or time.
"""

import numpy as np


def color(hex_string):
    return np.asarray(list(bytes.fromhex(hex_string)), np.float32) / 255


def luminance(colors):
    return np.sum(colors * np.array([0.25, 0.64, 0.11], np.float32), axis=-1)


def gradient(values, stops, colors):
    palette = np.array([color(c) for c in colors])
    return np.stack(
        [np.interp(values, stops, channel) for channel in palette.T], axis=-1
    ).astype(np.float32)


def paint(style, name, colors, normals):
    y = luminance(colors)
    set_mesh = name.endswith(" | set")
    warm = colors[:, 0] > colors[:, 2] * 1.22
    if style == "noir":
        # Deep ink against the silver backlight. Bias silhouettes into shadow.
        y = np.clip((y - 0.075) * 1.55, 0, 1.12)
        y += (np.abs(normals[:, 0]) ** 9) * (0.045 if set_mesh else 0.17)
        return np.repeat(y[:, None], 3, axis=1)
    if style == "paper":
        steps = [0.061, 0.105, 0.16, 0.24, 0.35, 0.48, 0.63, 0.85]
        chips = [
            "192D36",
            "25444B",
            "306066",
            "448484",
            "79B3A3",
            "ACCAAA",
            "EBC683",
            "FAE7B6",
            "FFF4D8",
        ]
        palette = np.array([color(c) for c in chips])
        out = palette[np.digitize(y, steps)]
        out[warm] = np.array(
            [
                color(c)
                for c in ("792E29", "B44C31", "E46A39", "F59C52", "FFDE91", "FFF4C4")
            ]
        )[np.digitize(y[warm], [0.12, 0.24, 0.44, 0.68, 0.94])]
        if name == "Pulse":
            out = np.where((y > 0.91)[:, None], color("FFF8D6"), color("FF6C28"))
        return out
    if style == "neon":
        out = gradient(
            y,
            [0, 0.055, 0.13, 0.27, 0.48, 0.73, 1.16],
            ["060520", "10092D", "2E1466", "5327BC", "1471F0", "00EAFF", "F2FFFF"],
        )
        out[warm] = gradient(
            y[warm],
            [0, 0.16, 0.45, 0.8, 1.1],
            ["1B0536", "6B1156", "F01598", "FF59C2", "FCECEC"],
        )
        if not set_mesh:
            edge = np.maximum(0, np.abs(normals[:, 0]) - 0.68)[:, None] ** 2
            out += edge * color("00D9FF") * 4.7
        return out
    return colors


def texture(style, name, pixels):
    if style not in ("paper", "neon", "noir"):
        return pixels
    y = luminance(pixels)
    if name == "Halo":
        if style == "paper":
            return (
                (np.floor(np.minimum(y, 1) * 5)[:, :, None] / 5)
                * color("F78C36")
                * 0.48
            )
        return y[:, :, None] * (
            color("FF24C9") * 1.9 if style == "neon" else np.ones(3)
        )
    if style == "noir":
        grain = np.random.default_rng(77).normal(0, 0.015, y.shape)
        tone = np.clip((y - 0.042) * 1.48 + grain, 0, 1)
        return np.repeat(tone[:, :, None], 3, axis=2)
    # Replacement sky art uses the stage UVs. The sky retains the camera drift.
    h, w = y.shape
    u = np.arange(w, dtype=np.float32)[None, :] / w - 0.5
    v = (np.arange(h, dtype=np.float32)[:, None] - h * 0.5) / w
    disc = np.hypot(u - 0.212, v - 0.069)
    celestial = name != "Cyclorama" and "space" not in name
    if style == "neon":
        fade = np.exp(-np.square((v + 0.018) * 8))
        sky = color("080521") + fade[:, :, None] * color("841174")
        sky = sky + np.exp(-disc * 8)[:, :, None] * color("6F1280")
        sky += np.maximum(0, y - 0.42)[:, :, None] * color("77ADFF") * 0.56
        if celestial:
            sun = gradient(v, [-0.04, 0.08, 0.16], ["FE138C", "FF7154", "FFF38B"])
            stripes = (v > 0.09) | (
                np.mod(v, 0.012) < np.clip((v + 0.072) * 0.10, 0, 0.012)
            )
            sky = np.where(((disc < 0.092) & stripes)[:, :, None], sun, sky)
        return sky
    rng = np.random.default_rng(571)
    sky = np.full_like(pixels, color("F6DAAB"))
    # Layered paper theatre with a printed disc, scalloped edges and grain.
    for i, ink in enumerate(["E6B376", "E98C55", "CE6342", "AF4939"]):
        edge = (
            0.10
            - 0.045 * i
            + 0.018 * np.sin(u * 12 + i * 2)
            + 0.009 * np.cos(u * 21 - i)
        )
        edge += rng.normal(0, 0.00063, edge.shape)
        sky[v < edge] = color(ink)
        sky[(v < edge) & (v > edge - 0.0035)] *= 0.91
    if celestial:
        sky[disc < 0.077] = color("FFF4C9")
        sky[(disc > 0.081) & (disc < 0.082)] = color("FFF2C3")
    else:
        sky = gradient(y, [0, 0.15, 0.42, 1], ["253D49", "458283", "F3B66D", "FFF8CB"])
    return sky + rng.normal(0, 0.018, (h, w, 1))
