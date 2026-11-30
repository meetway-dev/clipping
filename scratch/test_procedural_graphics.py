import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_IMPACT = "C:/Windows/Fonts/impact.ttf"
FONT_SEGOE_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_SEGOE_REG = "C:/Windows/Fonts/segoeui.ttf"

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def draw_heavy_stroked_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill_color: tuple,
    stroke_color: tuple = (0, 0, 0, 255),
    stroke_width: int = 10,
    shadow_offset: tuple = (8, 8)
):
    # 1. Drop Shadow
    sx, sy = shadow_offset
    draw.text((x + sx, y + sy), text, font=font, fill=(0, 0, 0, 180), stroke_width=stroke_width, stroke_fill=(0, 0, 0, 180))
    # 2. Heavy Circular Black Stroke
    draw.text((x, y), text, font=font, fill=fill_color, stroke_width=stroke_width, stroke_fill=stroke_color)

def draw_curved_red_arrow(
    canvas: Image.Image,
    start: tuple,
    end: tuple,
    control: tuple,
    width: int = 18,
    color: tuple = (245, 34, 45, 255)
):
    W, H = canvas.size
    arrow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_arrow = ImageDraw.Draw(arrow_layer)

    steps = 60
    pts = []
    for i in range(steps + 1):
        t = i / float(steps)
        bx = (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + (t ** 2) * end[0]
        by = (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + (t ** 2) * end[1]
        pts.append((bx, by))

    for i in range(len(pts) - 1):
        t = i / float(steps)
        seg_w = max(8, int(width * (1.1 - 0.25 * t)))
        p_a = pts[i]
        p_b = pts[i + 1]
        draw_arrow.line([p_a, p_b], fill=color, width=seg_w)
        draw_arrow.ellipse(
            [p_a[0] - seg_w // 2, p_a[1] - seg_w // 2, p_a[0] + seg_w // 2, p_a[1] + seg_w // 2],
            fill=color
        )

    dx = end[0] - control[0]
    dy = end[1] - control[1]
    angle = math.atan2(dy, dx)

    head_len = max(34, int(width * 2.2))
    head_w = max(24, int(width * 1.6))

    tip = (end[0], end[1])
    barb1 = (
        end[0] - head_len * math.cos(angle) + head_w * math.sin(angle),
        end[1] - head_len * math.sin(angle) - head_w * math.cos(angle)
    )
    barb2 = (
        end[0] - head_len * math.cos(angle) - head_w * math.sin(angle),
        end[1] - head_len * math.sin(angle) + head_w * math.cos(angle)
    )
    notch = (
        end[0] - (head_len * 0.72) * math.cos(angle),
        end[1] - (head_len * 0.72) * math.sin(angle)
    )
    draw_arrow.polygon([tip, barb1, notch, barb2], fill=color)

    shadow_layer = arrow_layer.filter(ImageFilter.GaussianBlur(radius=8))
    canvas.paste(shadow_layer, (4, 6), shadow_layer)
    canvas.alpha_composite(arrow_layer)

def render_cgm_phone_graphic(canvas: Image.Image, px: int = 580, py: int = 680, pw: int = 440, ph: int = 660):
    """
    Renders a realistic dark smartphone screen running a continuous glucose monitor (CGM) app,
    showing baseline glucose suddenly spiking to 215 mg/dL with a glowing red highlight.
    """
    W, H = canvas.size
    cgm_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(cgm_layer)

    # 1. Phone Body (Dark Slate Glass with drop shadow)
    # Shadow
    draw.rounded_rectangle([px + 12, py + 16, px + pw + 12, py + ph + 16], radius=44, fill=(0, 0, 0, 160))
    # Outer Bezel
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=44, fill=(24, 28, 36, 255), outline=(65, 75, 95, 255), width=4)
    # Inner OLED Screen
    screen_margin = 14
    sx, sy, sw, sh = px + screen_margin, py + screen_margin, pw - 2 * screen_margin, ph - 2 * screen_margin
    draw.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=32, fill=(10, 14, 20, 255))

    # Top Status Bar
    font_small = get_font(FONT_SEGOE_BOLD, 18)
    font_tiny = get_font(FONT_SEGOE_REG, 15)
    draw.text((sx + 24, sy + 18), "09:41", font=font_small, fill=(180, 190, 205, 240))
    draw.text((sx + sw - 85, sy + 18), "●●● 5G", font=font_tiny, fill=(150, 165, 185, 220))

    # App Header: SENSOR LIVE
    font_med = get_font(FONT_SEGOE_BOLD, 22)
    draw.text((sx + 24, sy + 58), "CGM SENSOR", font=font_med, fill=(0, 240, 255, 255))
    draw.rounded_rectangle([sx + sw - 95, sy + 58, sx + sw - 20, sy + 84], radius=6, fill=(0, 240, 255, 40), outline=(0, 240, 255, 180), width=1)
    draw.text((sx + sw - 85, sy + 62), "LIVE", font=get_font(FONT_SEGOE_BOLD, 14), fill=(0, 240, 255, 255))

    # Big Number Readout: 215 mg/dL
    font_giant = get_font(FONT_IMPACT, 72)
    draw.text((sx + 24, sy + 95), "215", font=font_giant, fill=(255, 59, 48, 255))
    draw.text((sx + 150, sy + 120), "mg/dL", font=font_med, fill=(220, 220, 225, 220))
    # Spike tag
    draw.rounded_rectangle([sx + 150, sy + 150, sx + 290, sy + 180], radius=8, fill=(255, 59, 48, 60), outline=(255, 59, 48, 200), width=1)
    draw.text((sx + 160, sy + 154), "▲ HIGH SPIKE", font=get_font(FONT_SEGOE_BOLD, 16), fill=(255, 80, 70, 255))

    # Grid Lines inside chart area
    chart_x = sx + 20
    chart_y = sy + 210
    chart_w = sw - 40
    chart_h = sh - 250

    levels = [(240, "240"), (180, "180"), (120, "120"), (70, "70")]
    for val, lbl in levels:
        rel_y = chart_y + int(chart_h * (1.0 - (val - 50) / 200.0))
        # Dotted line
        for dx in range(0, chart_w, 12):
            draw.line([(chart_x + dx, rel_y), (chart_x + dx + 6, rel_y)], fill=(45, 55, 75, 180), width=1)
        draw.text((chart_x + chart_w - 36, rel_y - 12), lbl, font=get_font(FONT_SEGOE_REG, 13), fill=(100, 115, 140, 200))

    # Glucose Curve Data (Spike shape)
    curve_pts = []
    num_pts = 40
    for i in range(num_pts):
        prog = i / float(num_pts - 1)
        cx = chart_x + int(prog * (chart_w - 45))
        if prog < 0.35:
            # Steady baseline at ~95 mg/dL with small noise
            glucose = 92 + math.sin(prog * 20) * 4
        elif prog < 0.72:
            # Rapid steep spike climbing up to 215 mg/dL
            sp_prog = (prog - 0.35) / 0.37
            glucose = 95 + (215 - 95) * (math.sin(sp_prog * math.pi * 0.5) ** 1.8)
        else:
            # Elevated plateau slowly tapering
            pl_prog = (prog - 0.72) / 0.28
            glucose = 215 - 35 * pl_prog

        cy = chart_y + int(chart_h * (1.0 - (glucose - 50) / 200.0))
        curve_pts.append((cx, cy))

    # Fill under curve
    base_y = chart_y + chart_h
    poly = [(curve_pts[0][0], base_y)] + curve_pts + [(curve_pts[-1][0], base_y)]
    draw.polygon(poly, fill=(255, 59, 48, 45))

    # Draw neon curve line
    for i in range(len(curve_pts) - 1):
        # Color transitions from green baseline to red spike
        prog = i / float(len(curve_pts) - 1)
        if prog < 0.35:
            c = (52, 199, 89, 255)
        elif prog < 0.5:
            c = (255, 204, 0, 255)
        else:
            c = (255, 59, 48, 255)
        draw.line([curve_pts[i], curve_pts[i + 1]], fill=c, width=5)

    # Highlight peak dot at (curve_pts[int(num_pts * 0.72)])
    peak_x, peak_y = curve_pts[int(num_pts * 0.72)]
    # Ripple circles
    draw.ellipse([peak_x - 18, peak_y - 18, peak_x + 18, peak_y + 18], outline=(255, 59, 48, 120), width=3)
    draw.ellipse([peak_x - 9, peak_y - 9, peak_x + 9, peak_y + 9], fill=(255, 255, 255, 255), outline=(255, 59, 48, 255), width=3)

    canvas.alpha_composite(cgm_layer)

    # Glowing curved red callout arrow pointing to peak
    arrow_start = (px - 60, py + 120)
    arrow_control = (px + 40, py + 220)
    arrow_end = (peak_x - 12, peak_y - 12)
    draw_curved_red_arrow(canvas, start=arrow_start, end=arrow_end, control=arrow_control, width=18)

def render_artery_plaque_graphic(canvas: Image.Image, cx: int = 760, cy: int = 920, r: int = 190):
    """
    Renders an authentic 3D biological artery cross-section showing severe plaque blockage,
    Apo-B/LDL circulating particles, and a glowing red callout arrow.
    """
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Drop shadow
    draw.ellipse([cx - r + 10, cy - r + 14, cx + r + 10, cy + r + 14], fill=(0, 0, 0, 170))

    # Outer Artery Wall (Tunica Adventitia / Media - Dark Crimson / Pink Muscular Ring)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(168, 28, 46, 255), outline=(220, 50, 70, 255), width=6)
    # Muscle Fibers ring
    r_med = int(r * 0.86)
    draw.ellipse([cx - r_med, cy - r_med, cx + r_med, cy + r_med], fill=(215, 45, 65, 255), outline=(140, 20, 35, 255), width=3)
    # Endothelium Inner Circle (Normal Lumen channel)
    r_lum = int(r * 0.72)
    draw.ellipse([cx - r_lum, cy - r_lum, cx + r_lum, cy + r_lum], fill=(20, 22, 30, 255))

    # Atherosclerotic Plaque Lesion (Large fatty yellow/ochre dome intruding into the lumen from bottom-right)
    # Polygon / Arc modeling the bulging plaque
    plaque_pts = []
    # Base arc along artery wall
    start_ang = math.radians(20)
    end_ang = math.radians(190)
    for a in np.linspace(start_ang, end_ang, 30):
        px = cx + int(r_lum * math.cos(a))
        py = cy + int(r_lum * math.sin(a))
        plaque_pts.append((px, py))
    # Bulging inner boundary pushing into the center
    apex_x = cx - int(r_lum * 0.25)
    apex_y = cy - int(r_lum * 0.15)
    # Smooth quadratic bulge
    for t in np.linspace(0, 1, 20):
        bx = (1 - t) ** 2 * plaque_pts[-1][0] + 2 * (1 - t) * t * apex_x + (t ** 2) * plaque_pts[0][0]
        by = (1 - t) ** 2 * plaque_pts[-1][1] + 2 * (1 - t) * t * apex_y + (t ** 2) * plaque_pts[0][1]
        plaque_pts.append((bx, by))

    draw.polygon(plaque_pts, fill=(245, 195, 35, 255), outline=(215, 160, 20, 255))
    # Fatty Lipid Core streak (lighter pale core)
    draw.ellipse([cx - 40, cy + 20, cx + 80, cy + 90], fill=(255, 235, 120, 220))

    # Circulating Apo-B / LDL Cyan Particle Spheres flowing through constricted opening
    particles = [
        (cx - int(r_lum * 0.45), cy - int(r_lum * 0.35), 11),
        (cx - int(r_lum * 0.15), cy - int(r_lum * 0.45), 9),
        (cx + int(r_lum * 0.25), cy - int(r_lum * 0.30), 12),
        (cx - int(r_lum * 0.20), cy - int(r_lum * 0.10), 10),
    ]
    for px, py, pr in particles:
        # Glow
        draw.ellipse([px - pr - 3, py - pr - 3, px + pr + 3, py + pr + 3], fill=(0, 240, 255, 90))
        # Sphere
        draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(0, 240, 255, 255))
        # Highlight glint
        draw.ellipse([px - pr // 2, py - pr // 2, px, py], fill=(255, 255, 255, 240))

    # Floating Callout Badge: "APO-B PLAQUE"
    font_badge = get_font(FONT_SEGOE_BOLD, 20)
    bx, by, bw, bh = cx - 110, cy + r + 18, 220, 42
    draw.rounded_rectangle([bx + 4, by + 4, bx + bw + 4, by + bh + 4], radius=10, fill=(0, 0, 0, 160))
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(245, 195, 35, 240), width=2)
    draw.text((bx + 20, by + 9), "⚠️ APO-B PLAQUE", font=font_badge, fill=(255, 230, 0, 255))

    canvas.alpha_composite(layer)

    # Curved red callout arrow pointing right into the plaque lesion
    arrow_start = (cx + r + 80, cy - 60)
    arrow_control = (cx + r + 20, cy + 40)
    arrow_end = (cx + 35, cy + 50)
    draw_curved_red_arrow(canvas, start=arrow_start, end=arrow_end, control=arrow_control, width=18)

def render_zone2_gauge_graphic(canvas: Image.Image, cx: int = 760, cy: int = 940, radius: int = 200):
    """
    Renders the Zone 2 Speedometer HUD Arc Gauge (Zones 1-5, neon cyan Zone 2 illuminated, 132 BPM).
    """
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Dark background plate
    draw.ellipse([cx - radius - 20, cy - radius - 20, cx + radius + 20, cy + radius + 20], fill=(16, 20, 28, 240), outline=(45, 55, 75, 220), width=3)

    # 5 Arc Segments from angle 140° to 400° (span 260°)
    zones = [
        ("Z1", 140, 190, (80, 95, 120, 255), "RECOVERY"),
        ("Z2", 192, 246, (0, 240, 255, 255), "FAT BURN"),   # HERO ZONE
        ("Z3", 248, 298, (52, 199, 89, 255), "AEROBIC"),
        ("Z4", 300, 350, (255, 149, 0, 255), "THRESHOLD"),
        ("Z5", 352, 400, (255, 59, 48, 255), "VO2 MAX"),
    ]

    for z_name, a_start, a_end, color, label in zones:
        thick = 26 if z_name == "Z2" else 16
        # Draw arc with PIL
        bbox = [cx - radius, cy - radius, cx + radius, cy + radius]
        draw.arc(bbox, start=a_start, end=a_end, fill=color, width=thick)

    # Big Readout in center: 132 BPM
    font_bpm_num = get_font(FONT_IMPACT, 78)
    font_bpm_lbl = get_font(FONT_SEGOE_BOLD, 24)
    draw.text((cx - 70, cy - 65), "132", font=font_bpm_num, fill=(255, 255, 255, 255))
    draw.text((cx - 28, cy + 18), "BPM", font=font_bpm_lbl, fill=(0, 240, 255, 255))

    # Zone 2 Status Pill
    font_status = get_font(FONT_SEGOE_BOLD, 18)
    bx, by, bw, bh = cx - 110, cy + 62, 220, 38
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=8, fill=(0, 240, 255, 45), outline=(0, 240, 255, 240), width=2)
    draw.text((cx - 82, by + 7), "★ ZONE 2 ACTIVE", font=font_status, fill=(0, 240, 255, 255))

    canvas.alpha_composite(layer)

    # Curved red pointer arrow pointing to Zone 2 arc segment
    # Angle 219° on circle
    ang = math.radians(219)
    target_x = cx + int(radius * math.cos(ang))
    target_y = cy + int(radius * math.sin(ang))
    draw_curved_red_arrow(canvas, start=(target_x - 120, target_y - 120), end=(target_x - 10, target_y - 10), control=(target_x - 100, target_y - 30), width=18)

print("All visual renderers defined successfully")

def render_fasting_plate_graphic(canvas: Image.Image, cx: int = 760, cy: int = 920, r: int = 180):
    """
    Renders dinner plate with stamped distressed red X and 16:8 fasting window badge.
    """
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Shadow
    draw.ellipse([cx - r + 8, cy - r + 12, cx + r + 8, cy + r + 12], fill=(0, 0, 0, 160))
    # Plate rim (porcelain)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(235, 238, 245, 255), outline=(195, 202, 215, 255), width=6)
    # Inner plate basin
    r_in = int(r * 0.78)
    draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=(255, 255, 255, 255), outline=(210, 218, 230, 255), width=2)

    # Big Stamped Distressed RED X across plate
    x_col = (235, 35, 45, 245)
    w_bar = 28
    draw.line([(cx - r_in + 20, cy - r_in + 20), (cx + r_in - 20, cy + r_in - 20)], fill=x_col, width=w_bar)
    draw.line([(cx + r_in - 20, cy - r_in + 20), (cx - r_in + 20, cy + r_in - 20)], fill=x_col, width=w_bar)

    # Floating 16:8 Timer Badge
    bx, by, bw, bh = cx - 110, cy + r + 16, 220, 42
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(235, 35, 45, 240), width=2)
    draw.text((bx + 28, by + 9), "⏳ 16 : 8 WINDOW", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 255, 255, 255))

    canvas.alpha_composite(layer)

def render_muscle_loss_graphic(canvas: Image.Image, cx: int = 760, cy: int = 920, r: int = 185):
    """
    Renders muscle cross-section MRI showing fatty marbling infiltration and downward loss arrow.
    """
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # MRI scan circular viewport
    draw.ellipse([cx - r + 8, cy - r + 12, cx + r + 8, cy + r + 12], fill=(0, 0, 0, 160))
    # Subcutaneous fat rim (outer light layer)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(60, 65, 80, 255), outline=(120, 130, 155, 255), width=4)
    # Muscle belly (darker red-grey core)
    r_m = int(r * 0.82)
    draw.ellipse([cx - r_m, cy - r_m, cx + r_m, cy + r_m], fill=(130, 32, 45, 255))

    # Intramuscular fatty infiltration streaks (yellow/white marbling)
    for a in np.linspace(0.4, 2.7, 7):
        mx = cx + int(r_m * 0.55 * math.cos(a))
        my = cy + int(r_m * 0.55 * math.sin(a))
        draw.ellipse([mx - 18, my - 8, mx + 18, my + 8], fill=(245, 210, 80, 220))

    # Central bone core (femur / humerus)
    r_bone = int(r * 0.28)
    draw.ellipse([cx - r_bone, cy - r_bone, cx + r_bone, cy + r_bone], fill=(235, 240, 250, 255), outline=(180, 190, 205, 255), width=3)

    # Warning Badge: MUSCLE LOSS ⚠️
    bx, by, bw, bh = cx - 110, cy + r + 16, 220, 42
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(255, 59, 48, 240), width=2)
    draw.text((bx + 16, by + 9), "⚠️ MUSCLE LOSS", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 75, 65, 255))

    canvas.alpha_composite(layer)

    # Downward red warning pointer arrow into the fatty marbling
    draw_curved_red_arrow(canvas, start=(cx + r + 60, cy - 80), end=(cx + 35, cy + 45), control=(cx + r + 10, cy + 10), width=18)

def render_brain_sleep_graphic(canvas: Image.Image, cx: int = 760, cy: int = 920, r: int = 185):
    """
    Renders Sleep EEG monitor with red circled spike at 8 PM bedtime.
    """
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Monitor card
    mw, mh = int(r * 2.2), int(r * 1.8)
    mx, my = cx - mw // 2, cy - mh // 2
    draw.rounded_rectangle([mx + 8, my + 10, mx + mw + 8, my + mh + 10], radius=24, fill=(0, 0, 0, 160))
    draw.rounded_rectangle([mx, my, mx + mw, my + mh], radius=24, fill=(18, 24, 34, 255), outline=(45, 65, 95, 255), width=3)

    # Header: SLEEP ARCHITECTURE
    draw.text((mx + 20, my + 16), "SLEEP EEG • REM/DEEP", font=get_font(FONT_SEGOE_BOLD, 17), fill=(0, 240, 255, 255))
    draw.text((mx + mw - 95, my + 16), "🌙 8:00 PM", font=get_font(FONT_SEGOE_BOLD, 16), fill=(255, 230, 0, 255))

    # Waveform (Sleep EEG wave)
    chart_y = my + 80
    eeg_pts = []
    num_pts = 35
    for i in range(num_pts):
        prog = i / float(num_pts - 1)
        px = mx + 20 + int(prog * (mw - 40))
        if 0.45 < prog < 0.65:
            # High amplitude arousal/disruption spike
            amp = math.sin((prog - 0.45) * math.pi / 0.2) * 55
        else:
            # Slow delta wave
            amp = math.sin(prog * 18) * 16
        py = chart_y + 40 - int(amp)
        eeg_pts.append((px, py))

    for i in range(len(eeg_pts) - 1):
        c = (255, 59, 48, 255) if (0.42 < i / float(num_pts) < 0.68) else (0, 240, 255, 220)
        draw.line([eeg_pts[i], eeg_pts[i + 1]], fill=c, width=4)

    # Red Circle around spike
    sp_x, sp_y = eeg_pts[int(num_pts * 0.55)]
    draw.ellipse([sp_x - 24, sp_y - 24, sp_x + 24, sp_y + 24], outline=(255, 59, 48, 255), width=4)

    # Callout Badge: STOP AT 8 PM
    bx, by, bw, bh = cx - 110, my + mh + 14, 220, 42
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(255, 230, 0, 240), width=2)
    draw.text((bx + 26, by + 9), "🛑 STOP AT 8 PM", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 230, 0, 255))

    canvas.alpha_composite(layer)

    # Curved red pointer arrow to circled spike
    draw_curved_red_arrow(canvas, start=(sp_x - 120, sp_y - 120), end=(sp_x - 18, sp_y - 18), control=(sp_x - 100, sp_y - 30), width=18)

print("Remaining renderers appended successfully")

def render_sample_top_infographic(
    output_path: str,
    concept: str = "glucose_spike",
    headline_1: str = "THIS SPIKES YOUR",
    headline_2: str = "INSULIN!",
    contra_badge: str = "NORMAL ≠ HEALTHY",
    speaker_color: tuple = (20, 24, 32)
):
    W, H = 1080, 1920
    canvas = Image.new("RGBA", (W, H), (*speaker_color, 255))
    draw = ImageDraw.Draw(canvas)

    # 1. Subtle moody studio background gradient / lighting
    # Top dark vignette
    for y in range(400):
        alpha = int(140 * (1.0 - y / 400.0))
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))

    # 2. Hero Punchy Headline at the TOP (Y=120..480)
    font_hl = get_font(FONT_IMPACT, 138)
    
    # Calculate centering
    bbox1 = font_hl.getbbox(headline_1)
    w1 = bbox1[2] - bbox1[0]
    x1 = (W - w1) // 2
    y1 = 140

    bbox2 = font_hl.getbbox(headline_2)
    w2 = bbox2[2] - bbox2[0]
    x2 = (W - w2) // 2
    y2 = y1 + 145

    # Draw Line 1 (White with heavy 3D stroke)
    draw_heavy_stroked_text(
        draw, x=x1, y=y1, text=headline_1, font=font_hl,
        fill_color=(255, 255, 255, 255), stroke_color=(0, 0, 0, 255),
        stroke_width=11, shadow_offset=(8, 8)
    )

    # Draw Line 2 (Neon Yellow with heavy 3D stroke)
    draw_heavy_stroked_text(
        draw, x=x2, y=y2, text=headline_2, font=font_hl,
        fill_color=(255, 230, 0, 255), stroke_color=(0, 0, 0, 255),
        stroke_width=11, shadow_offset=(8, 8)
    )

    # 3. Procedural Infographic Graphic Overlay
    if concept == "glucose_spike":
        render_cgm_phone_graphic(canvas, px=560, py=680, pw=440, ph=660)
    elif concept == "artery_plaque":
        render_artery_plaque_graphic(canvas, cx=740, cy=960, r=185)
    elif concept == "zone2_cardio":
        render_zone2_gauge_graphic(canvas, cx=740, cy=960, radius=195)
    elif concept == "fasting_plate":
        render_fasting_plate_graphic(canvas, cx=740, cy=960, r=180)
    elif concept == "muscle_loss":
        render_muscle_loss_graphic(canvas, cx=740, cy=960, r=180)
    elif concept == "brain_sleep":
        render_brain_sleep_graphic(canvas, cx=740, cy=960, r=180)

    # 4. Lower Contradiction Banner (Elevated safe from TikTok UI at Y=1460..1540)
    draw_contra = ImageDraw.Draw(canvas)
    font_contra = get_font(FONT_SEGOE_BOLD, 46)
    c_bbox = font_contra.getbbox(contra_badge)
    cw = c_bbox[2] - c_bbox[0]
    ch = c_bbox[3] - c_bbox[1]
    
    pad_x, pad_y = 36, 16
    pill_w = cw + pad_x * 2
    pill_h = ch + pad_y * 2
    pill_x = (W - pill_w) // 2
    pill_y = 1480

    # Drop shadow
    draw_contra.rounded_rectangle([pill_x + 6, pill_y + 8, pill_x + pill_w + 6, pill_y + pill_h + 8], radius=16, fill=(0, 0, 0, 180))
    # Bright White / Yellow High Contrast Banner
    draw_contra.rounded_rectangle([pill_x, pill_y, pill_x + pill_w, pill_y + pill_h], radius=16, fill=(245, 246, 250, 255), outline=(0, 0, 0, 255), width=4)
    # Text
    draw_contra.text((pill_x + pad_x, pill_y + pad_y - 4), contra_badge, font=font_contra, fill=(12, 14, 18, 255))

    canvas.convert("RGB").save(output_path, "JPEG", quality=95)
    print(f"Generated sample thumbnail: {output_path}")

render_sample_top_infographic("scratch/sample_glucose.jpg", concept="glucose_spike", headline_1="THIS SPIKES YOUR", headline_2="INSULIN!", contra_badge="NORMAL ≠ OPTIMAL")
render_sample_top_infographic("scratch/sample_artery.jpg", concept="artery_plaque", headline_1="LDL ISN'T", headline_2="WHAT YOU THINK", contra_badge="COMMON ≠ SAFE")
render_sample_top_infographic("scratch/sample_cardio.jpg", concept="zone2_cardio", headline_1="THE ONLY", headline_2="CARDIO YOU NEED", contra_badge="MORE CARDIO ≠ FAT LOSS")
render_sample_top_infographic("scratch/sample_sleep.jpg", concept="brain_sleep", headline_1="STOP DOING THIS", headline_2="AT 8 PM!", contra_badge="SLEEPING ≠ RESTING")
