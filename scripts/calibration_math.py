"""Linear-light calibration and independent color-error measurements."""

import numpy as np

RGB_TO_XYZ = np.array([
    [.4124564, .3575761, .1804375],
    [.2126729, .7151522, .0721750],
    [.0193339, .1191920, .9503041],
])
D65 = np.array([.95047, 1.0, 1.08883])


def to_linear(rgb):
    value = np.asarray(rgb, dtype=float) / 255
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def encoded(value):
    value = np.clip(value, 0, 1)
    return 255 * np.where(value <= .0031308, value * 12.92, 1.055 * value ** (1/2.4) - .055)


def lab(rgb):
    xyz = to_linear(rgb) @ RGB_TO_XYZ.T / D65
    delta = 6/29
    f = np.where(xyz > delta**3, np.cbrt(xyz), xyz / (3 * delta**2) + 4/29)
    x, y, z = f.T
    return np.stack([116*y - 16, 500*(x-y), 200*(y-z)], axis=-1)


def delta_e(left, right):
    """CIEDE2000 with unit lightness, chroma and hue weighting."""
    l1, a1, b1 = np.asarray(left, dtype=float).T
    l2, a2, b2 = np.asarray(right, dtype=float).T
    c = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = .5 * (1 - np.sqrt(c**7 / (c**7 + 25**7)))
    a1, a2 = (1+g)*a1, (1+g)*a2
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    lh, ch = (l1+l2)/2, (c1+c2)/2
    diff = h2-h1
    gray = (c1*c2 == 0)
    dh = np.where(gray, 0, np.where(diff > 180, diff - 360,
                                   np.where(diff < -180, diff + 360, diff)))
    hsum = h1+h2
    h = np.where(gray, hsum, np.where(np.abs(diff) <= 180, hsum/2,
                 np.where(hsum < 360, (hsum+360)/2, (hsum-360)/2)))
    cos = lambda degrees: np.cos(np.radians(degrees))
    t = 1 - .17*cos(h-30) + .24*cos(2*h) + .32*cos(3*h+6) - .20*cos(4*h-63)
    s_l = 1 + .015*(lh-50)**2 / np.sqrt(20+(lh-50)**2)
    s_c = 1 + .045*ch
    s_h = 1 + .015*ch*t
    r_t = -2*np.sqrt(ch**7/(ch**7+25**7)) * np.sin(
        np.radians(60*np.exp(-((h-275)/25)**2)))
    light = (l2-l1)/s_l
    chroma = (c2-c1)/s_c
    hue = 2*np.sqrt(c1*c2)*np.sin(np.radians(dh/2))/s_h
    return np.sqrt(np.maximum(0, light**2 + chroma**2 + hue**2 + r_t*chroma*hue))


def measure_patch(rois):
    frames = np.asarray(rois, dtype=float)
    if (frames.ndim != 4 or frames.shape[-1] != 3 or len(frames) < 3
            or not frames.shape[1] or not frames.shape[2]
            or not np.all(np.isfinite(frames)) or frames.min() < 0 or frames.max() > 255):
        raise ValueError("Expected at least three nonempty RGB crops.")
    flat = frames.reshape(len(frames), -1, 3)
    medians = np.median(flat, axis=1)
    clipping = np.mean(np.any((flat <= 1) | (flat >= 254), axis=-1))
    luma = medians @ RGB_TO_XYZ[1]
    flicker = float(np.ptp(luma))
    change = float(np.max(np.ptp(medians, axis=0)))
    return {
        "observed": np.median(medians, axis=0).tolist(),
        "clipped_fraction": float(clipping), "luma_span": flicker, "channel_span": change,
        "valid": bool(clipping <= .02 and flicker <= 8 and change <= 10),
    }


def apply_profile(rgb, profile):
    gains = np.asarray(profile["gains"], dtype=float)
    matrix = np.asarray(profile["matrix"], dtype=float)
    gamma = float(profile["gamma"])
    if (gains.shape != (3,) or matrix.shape != (3,3) or not np.isfinite(gamma)
            or not np.all(np.isfinite(gains)) or not np.all(np.isfinite(matrix))
            or not .65 <= gamma <= 1.5 or np.any((gains < .5) | (gains > 2))
            or np.any((matrix < -.35) | (matrix > 1.5))):
        raise ValueError("Unsupported profile coefficients.")
    return encoded((to_linear(rgb) ** gamma * gains) @ matrix.T)


def fit_profile(rows, device):
    def group(name):
        return [row for row in rows if row["group"] == name and row["valid"]]

    neutral, fit, check = (group(name) for name in ("gray", "fit", "validation"))
    if len(neutral) < 3 or len(fit) < 9 or len(check) < 4:
        raise ValueError("Insufficient stable, unclipped grayscale, fit, or validation patches.")

    def colors(items, key):
        values = np.asarray([row[key] for row in items], dtype=float)
        if (values.ndim != 2 or values.shape[1] != 3 or np.any(~np.isfinite(values))
                or np.any((values < 0) | (values > 255))):
            raise ValueError("Invalid RGB observations.")
        return values

    gray_ref = to_linear(colors(neutral, "reference"))[:, 1]
    gray_obs = to_linear(colors(neutral, "observed"))
    if np.any(gray_ref <= 0) or np.any(gray_obs <= 0) or np.ptp(gray_ref) < .1:
        raise ValueError("Grayscale range is insufficient.")
    slopes = [np.polyfit(np.log(gray_obs[:, channel]), np.log(gray_ref), 1)[0]
              for channel in range(3)]
    gamma = float(np.clip(np.median(slopes), .65, 1.5))
    gains = np.clip(np.median(gray_ref[:, None] / gray_obs**gamma, axis=0), .5, 2)
    a = to_linear(colors(fit, "observed"))**gamma * gains
    b = to_linear(colors(fit, "reference"))
    if np.linalg.matrix_rank(a) < 3 or np.linalg.cond(a) > 30:
        raise ValueError("Color fit set does not span three independent channels.")
    ridge = .02 * np.eye(3)
    matrix = np.clip(np.linalg.solve(a.T @ a + ridge, a.T @ b + ridge).T, -.35, 1.5)
    diag = np.diag_indices(3)
    matrix[diag] = np.clip(matrix[diag], .65, 1.35)
    profile = {"schema_version": 1, "tool_version": "0.1", "device": device,
               "encoding": "sRGB", "gamma": gamma, "gains": gains.tolist(),
               "matrix": matrix.tolist()}
    reference = lab(colors(check, "reference"))
    observed = colors(check, "observed")
    before = delta_e(lab(observed), reference)
    after = delta_e(lab(apply_profile(observed, profile)), reference)
    def statistics(errors):
        return {key: float(value) for key, value in (
            ("mean", np.mean(errors)), ("p50", np.median(errors)),
            ("p95", np.percentile(errors, 95)), ("max", np.max(errors)))}
    profile["validation"] = {"patches": len(check), "before": statistics(before),
                             "after": statistics(after), "improved": bool(after.mean() < before.mean()),
                             "per_patch": [{"reference": row["reference"],
                                            "before": float(a), "after": float(b)}
                                           for row, a, b in zip(check, before, after)]}
    return profile
