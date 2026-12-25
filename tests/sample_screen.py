"""Draws made-up screens for testing the AI's eyes, so tests never need the user's real screen."""
import io

from PIL import Image, ImageDraw, ImageFont

W, H = 2880, 1800
full = {}  # The screens before they are shrunk.
last = None


def _font(size):
    return ImageFont.truetype("segoeui.ttf", size)


def _png(image) -> bytes:
    """The same size and format as the app's own pictures of the screen."""
    from voicecontrol.screen import WIDTH
    data = io.BytesIO()
    image.reduce(image.width // WIDTH).resize((WIDTH, round(image.height * WIDTH / image.width)), Image.BILINEAR).save(data, "JPEG", quality=90)
    return data.getvalue()


def mail(notice: str = "") -> tuple[bytes, dict]:
    """A mail app. Returns the picture and where each thing is, as left, top, right, bottom."""
    screen, spots = Image.new("RGB", (W, H), "#f4f5f7"), {}
    draw = ImageDraw.Draw(screen)

    def button(name, box, fill, label, color="white"):
        draw.rounded_rectangle(box, 16, fill=fill)
        draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, fill=color, font=_font(34), anchor="mm")
        spots[name] = box

    draw.rectangle((0, 0, W, 110), fill="#202124")
    draw.text((60, 30), "My Mail", fill="white", font=_font(44))
    button("the search box", (700, 22, 1900, 88), "white", "Search mail", "#888888")
    draw.ellipse((2700, 20, 2770, 90), fill="#f28b82")
    spots["the round profile picture"] = (2700, 20, 2770, 90)
    button("the Compose button", (60, 160, 360, 260), "#1a73e8", "Compose")
    for i, (who, what) in enumerate([("Bank", "Your statement is ready"), ("Priya", "Trip photos from Sunday"),
                                     ("College", "Exam timetable released: first exam 12 January")]):
        top = 180 + i * 130
        draw.rectangle((460, top, 2820, top + 110), fill="white", outline="#dddddd")
        draw.text((500, top + 30), who, fill="black", font=_font(36))
        draw.text((820, top + 30), what, fill="#444444", font=_font(36))
        spots[f"the email from {who}"] = (460, top, 2820, top + 110)
    if notice:
        draw.text((500, 900), notice, fill="black", font=_font(40))
    button("the red Delete button", (2300, 1500, 2540, 1600), "#d93025", "Delete")
    button("the green Reply button", (2020, 1500, 2260, 1600), "#188038", "Reply")
    draw.polygon([(500, 1480), (500, 1620), (620, 1550)], fill="#5f6368")
    spots["the grey play triangle"] = (500, 1480, 620, 1620)
    full["mail"] = screen
    return _png(screen), spots


def videos() -> tuple[bytes, dict]:
    """A video site's search page, and where each video is."""
    screen = Image.new("RGB", (W, H), "white")
    spots = {name: (100, 160 + i * 500, 2400, 610 + i * 500) for i, name in enumerate(("first", "second", "third"))}
    draw = ImageDraw.Draw(screen)
    draw.text((60, 30), "VideoSite", fill="#cc0000", font=_font(48))
    for i, (title, by, color) in enumerate([("Python tutorial for beginners", "Code Class", "#4a6fa5"),
                                            ("Rainy night lofi song", "Quiet Room", "#6b4a8a"),
                                            ("How to cook perfect rice", "Home Kitchen", "#a5734a")]):
        top = 160 + i * 500
        draw.rectangle((100, top, 900, top + 450), fill=color)
        draw.text((960, top + 40), title, fill="black", font=_font(52))
        draw.text((960, top + 130), by, fill="#666666", font=_font(36))
    full["video"] = screen
    return _png(screen), spots
