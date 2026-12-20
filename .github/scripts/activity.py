"""Draw the last 12 calendar months from the profile's public contribution graph.

The graph includes anonymised private activity when enabled on GitHub. No personal
token or repository access is required. Run with Python 3.9 or later.
"""
import re
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ASSETS = Path(__file__).resolve().parents[2] / "assets"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PROFILE = "https://github.com/users/nailtheproblem/contributions"


def month_start(day, offset):
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


class Calendar(HTMLParser):
    """Match tooltip counts to dates by cell ID. GitHub groups cells by weekday."""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.labels = {}
        self.current = None
        self.heading = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and a.get("data-date"):
            key = a["id"]
            if key in self.dates:
                raise ValueError("Duplicate calendar cell")
            self.dates[key] = date.fromisoformat(a["data-date"])
        elif tag == "tool-tip":
            self.current = a.get("for")
        elif tag == "h2" and a.get("id") == "js-contribution-activity-description":
            self.current = "heading"

    def handle_data(self, text):
        if self.current == "heading":
            self.heading += text
        elif self.current:
            self.labels[self.current] = self.labels.get(self.current, "") + text

    def handle_endtag(self, tag):
        if tag in ("tool-tip", "h2"):
            self.current = None

    def counts(self, year):
        # Never replace the last good charts with an error page or a partial year.
        days = {}
        for key, day in self.dates.items():
            count = re.match(r"(No|[0-9,]+) contributions?\b", self.labels.get(key, "").strip())
            if day.year != year or day in days or not count:
                raise ValueError("Invalid contribution calendar entry")
            days[day] = 0 if count[1] == "No" else int(count[1].replace(",", ""))
        heading = re.fullmatch(rf"(No|[0-9,]+) contributions? in {year}", " ".join(self.heading.split()))
        if not heading or len(days) != (date(year + 1, 1, 1) - date(year, 1, 1)).days:
            raise ValueError("Incomplete contribution calendar")
        total = 0 if heading[1] == "No" else int(heading[1].replace(",", ""))
        if sum(days.values()) != total:
            raise ValueError("Daily contributions differ from the GitHub year total")
        return days


def fetch(year):
    request = Request(
        f"{PROFILE}?from={year}-01-01&to={year}-12-31",
        headers={"Accept-Language": "en-US", "User-Agent": "nailtheproblem-profile"},
    )
    calendar = Calendar()
    with urlopen(request, timeout=25) as response:
        calendar.feed(response.read().decode("utf-8"))
    calendar.close()
    return calendar.counts(year)


def aggregate(today):
    months = {month_start(today, i): 0 for i in range(-11, 1)}
    first = min(months)
    active_days = 0
    for year in range(first.year, today.year + 1):
        for day, count in fetch(year).items():
            if first <= day <= today and count:
                months[day.replace(day=1)] += count
                active_days += 1
    return months, active_days


def render(months, days, compact):
    first, last = min(months), max(months)
    start = MONTHS[first.month - 1]
    if first.year != last.year:
        start += f" {first.year}"
    period = f"{start} – {MONTHS[last.month - 1]} {last.year}"
    total = sum(months.values())
    label = "contribution" if total == 1 else "contributions"
    detail = f"{days:,} active day{'s' if days != 1 else ''}"
    description = ", ".join(f"{MONTHS[m.month - 1]} {v}" for m, v in months.items())
    if compact:
        w, h, left, edge, baseline, scale, bar = 380, 258, 13, 13, 218, 83, 15
        x, y, size = 22, 53, 40
    else:
        w, h, left, edge, baseline, scale, bar = 840, 184, 312, 23, 139, 94, 21
        x, y, size = 34, 72, 49

    svg = [f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="title desc">
<title id="title">{total:,} {label} · {period}</title>
<desc id="desc">{detail}. Monthly GitHub contributions. {description}.</desc>
<defs>
  <linearGradient id="sky" x2="1" y2=".4">
    <stop stop-color="#051029"/><stop offset="1" stop-color="#0a1e45"/>
  </linearGradient>
  <radialGradient id="light" cx=".75" cy="1" r=".72">
    <stop stop-color="#164083" stop-opacity=".62"/><stop offset="1" stop-color="#163770" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="bar" x2="0" y2="1">
    <stop stop-color="#ffdb8d"/><stop offset=".32" stop-color="#ffa55d"/><stop offset="1" stop-color="#ff7043"/>
  </linearGradient>
</defs>
<rect width="{w}" height="{h}" rx="14" fill="url(#sky)"/>
<rect width="{w}" height="{h}" rx="14" fill="url(#light)"/>
<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" fill="#f6f9ff">"""]

    def text(tx, ty, value, px, weight=500, colour="#f6f9ff", anchor="start"):
        svg.append(f'<text x="{tx:g}" y="{ty:g}" text-anchor="{anchor}" font-size="{px}" '
                   f'font-weight="{weight}" fill="{colour}">{value}</text>')

    number = f"{total:,}"
    # Keep the label next to the number even when the platform font changes.
    font = min(size, round(225 / len(number), 1))
    svg.append(f'<text x="{x}" y="{y}" font-size="{font}" font-weight="700">{number}'
               f'<tspan dx="11" dy="-2" font-size="18" font-weight="600">{label}</tspan></text>')
    text(x, y + (27 if compact else 34), detail, 15 if compact else 16, 500, "#d1ddf4")
    if compact:
        text(x, y + 48, period, 13, 500, "#a8bddf")
    else:
        text(x, y + 63, period, 15, 500, "#a8bddf")

    step = (w - left - edge) / 12
    peak = max(max(months.values()), 1)
    for i in range(3):
        line = baseline - scale * i / 2
        opacity = .28 if i == 0 else .1
        svg.append(f'<path d="M{left} {line:g}H{w-edge}" stroke="#a8c9ff" opacity="{opacity}"/>')
    for i, (month, count) in enumerate(months.items()):
        cx = round(left + step * (i + .5), 2)
        height = round(scale * count / peak, 2)
        if count:
            radius = min(3, height / 2)
            svg.append(f'<rect x="{cx-bar/2:g}" y="{baseline-height:g}" width="{bar}" '
                       f'height="{height:g}" rx="{radius:g}" fill="url(#bar)"/>')
        value = f"{count:,}"
        text(cx, baseline - height - 8, value,
             min(13 if compact else 14, round(step * 1.38 / len(value), 1)), 600,
             "#ffe1aa" if count else "#95aacb", "middle")
        text(cx, baseline + 23, MONTHS[month.month - 1], 12 if compact else 14,
             500, "#c2d2ee", "middle")
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    stats = aggregate(today)
    for compact in (False, True):
        name = "activity-compact.svg" if compact else "activity.svg"
        (ASSETS / name).write_text(render(*stats, compact), encoding="utf-8")
