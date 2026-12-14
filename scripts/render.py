import datetime as dt
import html
import hashlib
import json
from pathlib import Path
import re
from collections import Counter
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from functools import lru_cache
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen

from PIL import Image, ImageOps
from profile_stats import summarize_activity

ROOT = Path(__file__).resolve().parents[1]
USER = 'ahmadsyahani'
CARDS = ROOT / 'cards'
ASSETS = ROOT / 'assets'
DATA = ROOT / 'data'
for folder in (CARDS, ASSETS, DATA):
    folder.mkdir(exist_ok=True)
for folder in (CARDS / 'versions', CARDS / 'static' / 'versions'):
    folder.mkdir(parents=True, exist_ok=True)
    assert folder.resolve().is_relative_to(CARDS.resolve())
    for previous in folder.glob('*.svg'):
        previous.unlink()


def fetch(url):
    request = Request(url, headers={'User-Agent': 'ahmadsyahani-profile'})
    with urlopen(request, timeout=30) as response:
        return response.read()


if '--refresh' in __import__('sys').argv:
    profile = json.loads(fetch(f'https://api.github.com/users/{USER}'))
    (DATA / 'profile.json').write_text(json.dumps(profile), encoding='utf-8')
    (DATA / 'repos.json').write_bytes(fetch(f'https://api.github.com/users/{USER}/repos?sort=pushed&per_page=100'))
    (DATA / 'contributions.html').write_bytes(fetch(f'https://github.com/users/{USER}/contributions'))
    (ASSETS / 'avatar.png').write_bytes(fetch(profile['avatar_url']))

profile = json.loads((DATA / 'profile.json').read_text(encoding='utf-8-sig'))
repos = json.loads((DATA / 'repos.json').read_text(encoding='utf-8-sig'))
calendar = (DATA / 'contributions.html').read_text(encoding='utf-8-sig')
PAPER, INK, BLUE = '#f3f4f7', '#192234', '#234dc4'
MUTED = '#526075'
FONT = ROOT / 'fonts' / 'GoogleSansFlex.ttf'
MOTION_CSS = '''
@keyframes scan{from{opacity:.12;clip-path:inset(0 100% 0 0)}to{opacity:1;clip-path:inset(0)}}
@keyframes rise{from{opacity:0;transform:translateY(16px)}}
@keyframes count-frame{from{visibility:visible}to{visibility:hidden}}
@keyframes count-final{from{visibility:hidden}to{visibility:visible}}
.ascii-row{animation:scan .28s ease-out both;transform-box:fill-box}
@media(prefers-reduced-motion:reduce){.ascii-row{animation:none!important}}
@media(prefers-reduced-motion:no-preference){
    .rise{animation:rise .8s cubic-bezier(.2,.7,.2,1) both}
    .count-frame{animation:count-frame steps(1,end)}
    .count-final{animation:count-final steps(1,end) both}
}
'''

CHART_CSS = '''
@keyframes fade{from{opacity:0}}
@keyframes cell{
  0%{opacity:0;transform:scale(.3)}
  4%{opacity:1;transform:scale(1.15)}
  5.72%,100%{opacity:1;transform:none}
}
@keyframes bar{0%{transform:scaleY(0)}11.43%,100%{transform:scaleY(1)}}
@keyframes peak{0%{opacity:0;transform:scale(.5)}6%,100%{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){
  .fade{animation:fade .9s ease-out both}
  .cell,.peak{transform-box:fill-box;transform-origin:center;animation:cell 7s ease-out infinite both}
  .bar{transform-box:fill-box;transform-origin:center bottom;animation:bar 7s cubic-bezier(.2,.7,.2,1) infinite both}
  .peak{animation-name:peak}
}
'''

# Timing follows AVIVASHISHTA29's three tiles, heading and project row.
ROW_CSS = '''
@keyframes bounce{
  0%{opacity:0;transform:translateY(90px) scale(.6) rotate(-9deg)}
  55%{opacity:1;transform:translateY(-10px) scale(1.05) rotate(2deg)}
  75%{transform:translateY(3px) scale(.98) rotate(-.8deg)}
  90%{transform:translateY(-1px) scale(1.01) rotate(.2deg)}
  100%{opacity:1;transform:none}
}
@keyframes slide{from{opacity:0;transform:translateX(-26px)}}
@keyframes arrow{0%{opacity:0;transform:translateX(-30px)}60%{opacity:1;transform:translateX(6px)}}
@keyframes nudge{50%{transform:translateX(4px)}}
@keyframes roll{from{transform:translateY(60px)}}
@keyframes shine{0%{transform:translateX(-260px) skewX(-20deg)}22%,100%{transform:translateX(420px) skewX(-20deg)}}
@keyframes ripple{from{opacity:.7;transform:scale(.2)}to{opacity:0;transform:scale(2.4)}}
@media(prefers-reduced-motion:no-preference){
  .tile{transform-box:fill-box;transform-origin:50% 60%;animation:bounce 1.1s cubic-bezier(.2,.8,.2,1) both}
  .slide{animation:slide .6s cubic-bezier(.2,.7,.2,1) both}
  .arrow{animation:arrow .7s cubic-bezier(.2,.7,.2,1) both}
  .nudge{animation:nudge 1.8s ease-in-out infinite}
  .roll{animation:roll .8s cubic-bezier(.15,.8,.2,1) both}
  .shine{animation:shine 5s ease-in-out infinite both}
  .ripple{transform-box:fill-box;transform-origin:center;animation:ripple 1s ease-out both}
}
'''


def motion(content, kind, delay):
    return f'<g class="{kind}" style="animation-delay:{delay:.3f}s">{content}</g>'


@lru_cache(maxsize=8)
def font_instance(weight, family=None):
    if family in ('serif', 'serif-italic'):
        style = 'Italic' if family == 'serif-italic' else 'Regular'
        return TTFont(FONT.parent / 'InstrumentSerif' / f'InstrumentSerif-{style}.ttf')
    font = TTFont(FONT)
    return instantiateVariableFont(font, {'wght': weight, 'wdth': 100, 'opsz': 24, 'slnt': 0, 'ROND': 25})


@lru_cache(maxsize=4096)
def glyph_path(weight, character, family=None):
    font = font_instance(weight, family)
    name = font.getBestCmap().get(ord(character), '.notdef')
    glyphs = font.getGlyphSet()
    pen = SVGPathPen(glyphs)
    glyphs[name].draw(pen)
    return pen.getCommands(), font['hmtx'][name][0]


def text(x, y, value, size=16, color=INK, family=None, extra='', weight=400):
    if family == 'monospace':
        return f'<text x="{x}" y="{y}" font-family="Consolas, monospace" font-size="{size}" fill="{color}" {extra}>{html.escape(str(value))}</text>'
    scale = size / font_instance(weight, family)['head'].unitsPerEm
    cursor, parts = 0, []
    for character in str(value):
        path, advance = glyph_path(weight, character, family)
        if path:
            parts.append(f'<path transform="translate({cursor} 0)" d="{path}"/>')
        cursor += advance
    return f'<g aria-label="{html.escape(str(value), quote=True)}" fill="{color}" transform="translate({x} {y}) scale({scale} {-scale})">{"".join(parts)}</g>'


def advance(value, size, weight=400, family=None):
    units = font_instance(weight, family)['head'].unitsPerEm
    return sum(glyph_path(weight, char, family)[1] for char in value) * size / units


def count_up(x, y, values, size, color=INK, weight=400, suffix='', delay=.4, tile=False, family='serif'):
    unit = ''
    if tile:
        suffix = 'repo' if values[0] == 1 else 'repos'
    if suffix:
        unit = f'<defs><g id="unit-{suffix}">{text(0, y, suffix, size, color, family="serif-italic")}</g></defs>'

    def label(numbers):
        value = ' / '.join(f'{number:,}' for number in numbers)
        result = text(x, y, value, size, color, family=family, weight=weight)
        if suffix:
            offset = advance(value+' ', size, weight, family)
            result += f'<use href="#unit-{suffix}" x="{x+offset}"/>'
        return result

    final = label(values)
    if not any(values):
        return unit + final
    frames = [unit]
    steps, duration = (18, 1100) if tile else (12, 960)
    for step in range(steps):
        progress = 1 - (1 - step / steps) ** 3 if tile else step / steps
        numbers = [round(value * progress) for value in values]
        frame = label(numbers)
        start = round(step * duration / steps)
        length = round((step + 1) * duration / steps) - start
        frames.append(f'<g class="count-frame" aria-hidden="true" visibility="hidden" style="animation-delay:{round(delay*1000)+start}ms;animation-duration:{length}ms">{frame}</g>')
    return ''.join(frames) + f'<g class="count-final" style="animation-delay:{delay:.3f}s;animation-duration:{duration}ms">{final}</g>'


def card(name, height, body, width=880, background=PAPER, left=0, right=0, bottom=20, css=""):
    panel = f'<rect width="{width-left-right}" height="{height-bottom}" rx="14" fill="{background}"/>' if background else ''
    content = f'<g transform="translate({left} 0)">{panel}{body}</g>'
    css = MOTION_CSS + css
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">'
           f'<title>{html.escape(name.replace("-", " "))} | Ahmad Syahani</title>'
           f'<style>{css}</style>{content}</svg>')
    ET.fromstring(svg)
    (CARDS / f'{name}.svg').write_text(svg, encoding='utf-8', newline='\n')
    static = CARDS / 'static'
    static.mkdir(exist_ok=True)
    still = svg.replace(f'<style>{css}</style>', '')
    (static / f'{name}.svg').write_text(still, encoding='utf-8', newline='\n')
    version = hashlib.sha256(svg.encode('utf-8')).hexdigest()[:10]
    (CARDS / 'versions' / f'{name}-{version}.svg').write_text(svg, encoding='utf-8', newline='\n')
    (static / 'versions' / f'{name}-{version}.svg').write_text(still, encoding='utf-8', newline='\n')


# Trim white avatar margins while preserving the entire illustrated subject.
image = Image.open(ASSETS / 'avatar.png').convert('L')
bounds = image.point(lambda value: 255 if value < 240 else 0).getbbox()
if bounds:
    image = ImageOps.expand(image.crop(bounds), border=24, fill=255)
image = ImageOps.autocontrast(image)
cols, rows = 100, 53
image = image.resize((cols, rows), Image.Resampling.LANCZOS)
ramp = '@%#*+=-:. '
pixels = list(image.get_flattened_data()) if hasattr(image, 'get_flattened_data') else list(image.getdata())
lines = [''.join(ramp[min(9, p*10//256)] for p in pixels[r*cols:(r+1)*cols]) for r in range(rows)]
(ASSETS / 'portrait.txt').write_text('\n'.join(lines), encoding='utf-8')
portrait = ''.join(motion(text(0, 6+r*6.5, line, 6.5, INK, 'monospace', 'xml:space="preserve" textLength="320" lengthAdjust="spacing"'), 'ascii-row', .15+r*.032) for r, line in enumerate(lines))
card('portrait', 380, f'<g transform="translate(20 10)">{portrait}</g>', 360)

tooltips = {}
for attrs, content in re.findall(r'<tool-tip\b([^>]*)>(.*?)</tool-tip>', calendar, re.S):
    match = re.search(r'for="([^"]+)"', attrs)
    if match:
        tooltips[match[1]] = html.unescape(re.sub('<[^>]+>', '', content)).strip()
days = []
for attrs in re.findall(r'<td\b([^>]*)>', calendar):
    values = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
    if not values.get('data-date') or 'data-level' not in values:
        continue
    tooltip = tooltips.get(values.get('id'))
    if not tooltip:
        raise ValueError('Missing contribution tooltip; refusing to publish guessed counts')
    count = re.match(r'([\d,]+) contribution', tooltip)
    if count:
        count = int(count[1].replace(',', ''))
    elif tooltip.lower().startswith('no contributions'):
        count = 0
    else:
        raise ValueError(f'Unknown contribution format: {tooltip}')
    days.append((values['data-date'], count, int(values['data-level'])))
days.sort()
assert len(days) >= 350 and len({d[0] for d in days}) == len(days), 'Incomplete calendar'
stats = summarize_activity(days, dt.datetime.now(dt.timezone.utc).date())
days = [day for day in days if stats['start'] <= day[0] <= stats['end']]
total, active = stats['total'], stats['active']
assert len(days) == (dt.date.fromisoformat(stats['end']) - dt.date.fromisoformat(stats['start'])).days + 1, 'Missing contribution days'
assert sum(day[1] for day in days) == total == sum(n for _, n in stats['months'])
lead = (dt.date.fromisoformat(days[0][0]).weekday()+1)%7
by_name = {r['name']: r for r in repos}
selected = {
    'ShipX-Delivery': ('ShipX', ['Customers order from their phones.', 'ShipX plans a route for each round', 'of deliveries.'], ['Orders and', 'delivery routes']),
    'Nexa': ('Nexa', ['Open campus portals and keep', 'class notes offline in one', 'Flutter app.'], ['Campus portals', 'and offline notes']),
    'ahmadsyahani.app': ('Website', ['My personal website, built with', 'Next.js and TypeScript.'], ['My personal', 'Next.js site']),
}
colors = ['#dfe4ed', '#b9c9ff', '#819dff', '#4267ff', '#1839c6']
months = stats['months']
best = stats['best_day']
languages = Counter(repo['language'] for repo in repos if repo['language'])
web_repos = languages['PHP'] + languages['TypeScript']
dart_repos = languages['Dart']
accents = ['#2f55ff', '#d42f24', '#ffc81a']
tiles = [
    ('build', 'BUILD', web_repos, [f"{languages['PHP']} use PHP and {languages['TypeScript']} use TypeScript", 'as their main language.'], [f"{languages['PHP']} PHP and", f"{languages['TypeScript']} TypeScript"]),
    ('mobile', 'MOBILE', dart_repos, ['Dart projects include Nexa, my', 'Flutter app for campus life.'], ['Dart projects,', 'including Nexa']),
    ('code', 'EXPLORE', profile['public_repos'], [f'My public projects span {len(languages)}', 'languages on GitHub.'], ['Public projects in', f'{len(languages)} languages']),
]
for width, suffix in [(880, ''), (440, '-mobile')]:
    mobile = bool(suffix)
    pad = 28 if mobile else 44
    if mobile:
        hero = text(pad, 90, 'Ahmad', 59, family='serif')
        hero += text(pad, 148, 'Syahani.', 59, BLUE, family='serif-italic')
        hero += f'<g transform="translate(236 38) scale(.52)">{portrait}</g>'
        hero += text(pad, 243, 'Frontend & full-stack development', 19)
        hero += text(pad, 279, profile['location'], 15, MUTED)
        hero += text(pad, 313, 'PHP / TypeScript / Dart', 15, BLUE)
    else:
        hero = '<circle cx="49" cy="49" r="5" fill="#234dc4"/>'
        hero += text(64, 54, 'FRONTEND & FULL-STACK DEVELOPER', 13, BLUE, weight=600)
        hero += text(pad, 146, 'Ahmad', 96, family='serif')
        hero += text(pad, 232, 'Syahani', 96, BLUE, family='serif-italic')
        hero += text(pad, 292, 'Web and mobile projects', 24)
        hero += text(pad, 323, f"From {profile['location']}", 19, MUTED)
        hero += text(pad, 370, 'ahmadsyahani.app', 17, BLUE, weight=600)
        hero += f'<g transform="translate(500 39) scale(1.04)">{portrait}</g>'
    card('hero'+suffix, 370 if mobile else 430, hero, width)

    # Place the month labels and the legend on separate lines, even in a short final month.
    size = 34 if mobile else 39
    title = text(pad, 56, 'Every day,', size, family='serif')
    title += text(pad+advance('Every day, ', size, family='serif'), 56, 'in blue', size, accents[0], family='serif-italic')
    graph = motion(title, 'rise', .8)
    columns = (lead + len(days) + 6) // 7
    step = (width-2*pad) / (columns-.2)
    cell = step * .8
    top = 84
    baseline = top + 7*step + 22
    labels = ''
    for i, (date, count, level) in enumerate(days):
        col, row = divmod(i+lead, 7)
        x = pad + col*step
        graph += f'<rect class="cell" style="animation-delay:{1+col*.03+row*.02:.2f}s" x="{x:.2f}" y="{top+row*step:.2f}" width="{cell:.2f}" height="{cell:.2f}" rx="{cell*.23:.2f}" fill="{colors[level]}"><title>{date}: {count} contributions</title></rect>'
        if date.endswith('-01'):
            month = dt.date.fromisoformat(date).strftime('%b')
            labels += text(x-5 if mobile else x, baseline, month, 11 if mobile else 12, MUTED)
    legend_y = baseline + 36
    legend_x = width-pad-142
    labels += f'<circle cx="{pad+4}" cy="{legend_y-4}" r="4" fill="{accents[0]}"/>'
    labels += text(pad+16, legend_y, 'REFRESHED DAILY', 11, MUTED, weight=600)
    labels += text(legend_x, legend_y, 'Less', 12, MUTED)
    for i, color in enumerate(colors):
        labels += f'<rect class="legend-swatch" x="{legend_x+32+i*15}" y="{legend_y-11}" width="12" height="12" rx="2.5" fill="{color}"/>'
    labels += text(legend_x+112, legend_y, 'More', 12, MUTED)
    graph += motion(labels, 'fade', 2.4)
    card('heatmap'+suffix, round(legend_y+50), graph, width, css=CHART_CSS)

    activity = motion(text(pad, 49, 'THE LAST 12 MONTHS ON GITHUB', 12, MUTED, weight=600), 'fade', 1.9)
    size = 43 if mobile else 54
    headline = count_up(pad, 105, (total,), size, suffix='contributions', delay=2)
    activity += motion(headline, 'rise', 2)
    chart_w, chart_h = (width-pad*2, 110) if mobile else (552, 136)
    base = 150 + chart_h
    gap = 6 if mobile else 10
    bar_step = (chart_w+gap)/12
    bar_width = bar_step-gap
    maximum = max(1, stats['peak_month'])
    for i, (month, count) in enumerate(months):
        bar_h = max(3, count/maximum*chart_h)
        peak = count > 0 and count == stats['peak_month']
        fill = accents[0] if peak else '#aab1bf' if i == 11 else INK
        x = pad+i*bar_step
        y = base-bar_h
        delay = 2.2+i*.07
        activity += f'<rect class="bar" data-month="{month}" data-count="{count}" data-peak="{str(peak).lower()}" style="animation-delay:{delay:.2f}s" x="{x:.2f}" y="{y:.2f}" width="{bar_width:.2f}" height="{bar_h:.2f}" rx="4" fill="{fill}"><title>{month}: {count} contributions{" (highest month)" if peak else ""}</title></rect>'
        label = dt.date.fromisoformat(month+'-01').strftime('%b')
        weight = 600 if peak else 400
        center = x + bar_width/2
        caption = text(center-advance(label, 12, weight)/2, base+23, label, 12, BLUE if peak else MUTED, weight=weight)
        activity += motion(caption, 'fade', delay)
        if peak:
            label = f'{count:,}'
            number = count_up(center-advance(label, 13, 600)/2, y-10, (count,), 13, BLUE, weight=600, delay=delay, family=None)
            activity += motion(number, 'peak', delay+.76)

    streak = stats['current_streak']
    longest = stats['longest_streak']
    metrics = [
        ((streak,), 'day' if streak == 1 else 'days', 'Current streak', f"Best {longest} day" + ('' if longest == 1 else 's')),
        ((active, stats['days']), '', 'Days with', 'contributions'),
        ((best,), '', 'Contributions on', 'the busiest day'),
    ]
    if mobile:
        activity += f'<path d="M{pad} 306H{width-pad}" stroke="#d6dbe4"/>'
    for i, (values, unit, label, detail) in enumerate(metrics):
        x = pad+i*132 if mobile else 642
        y = 352 if mobile else 80+i*94
        delay = 2.6+i*.15
        metric = count_up(x, y, values, 30 if mobile else 40, suffix=unit, delay=delay)
        if mobile:
            metric += text(x, y+24, label, 13, MUTED) + text(x, y+42, detail, 13, MUTED)
        else:
            caption = label + ('  ·  ' if i == 0 else ' ') + detail
            metric += text(x, y+25, caption, 13, MUTED)
            if i < 2:
                metric += f'<path d="M{x} {y+45}H{width-pad}" stroke="#d6dbe4"/>'
        activity += motion(metric, 'rise', delay)
    card('activity'+suffix, 447 if mobile else 359, activity, width, css=CHART_CSS)

    column = width / 3
    gutter = 6 if mobile else 12
    tile_width = column - 2 * gutter / 3
    inset = 12 if mobile else 24
    tile_height = 174 if mobile else 210
    for i, (name, label, count, description, compact) in enumerate(tiles):
        delay = 3.1 + i * .25
        color = accents[i]
        foreground = '#111111' if i == 2 else '#ffffff'
        left = i * gutter / 3
        y = 30 if mobile else 38
        baseline = 80 if mobile else 112
        arrow = f'<path d="M{tile_width-inset-12} {y-4}h11m-4 -4 4 4-4 4" fill="none" stroke="{foreground}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        panel = f'<rect width="{tile_width}" height="{tile_height}" rx="14"/>'
        body = f"""<defs>
          <clipPath id="panel">{panel}</clipPath>
          <clipPath id="slot"><rect y="{baseline-50}" width="{tile_width}" height="62"/></clipPath>
          <linearGradient id="light"><stop stop-color="white" stop-opacity="0"/><stop offset=".5" stop-color="white" stop-opacity=".35"/><stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>
        </defs>
        <g clip-path="url(#panel)" fill="{color}">
          {panel}
          <circle class="ripple" style="animation-delay:{delay+.5:.2f}s" cx="{tile_width-40}" cy="{tile_height-40}" r="60" fill="none" stroke="{foreground}" stroke-opacity=".5" stroke-width="2" opacity="0"/>
          <rect class="shine" style="animation-delay:{delay+1.4:.2f}s" y="-20" width="90" height="{tile_height+40}" fill="url(#light)" transform="translate(-260 0)"/>
        </g>"""
        body += motion(text(inset, y, label, 12, foreground, weight=600), 'slide', delay+.35)
        body += motion(motion(arrow, 'nudge', delay+1.3), 'arrow', delay+.5)
        size = 32 if mobile else 48
        number = count_up(inset, baseline, (count,), size, foreground, delay=delay+.45, tile=True)
        if count:
            counter = ET.fromstring('<g>'+number+'</g>')
            assert len(counter.findall('g[@class="count-frame"]')) == 18
            assert counter.find('g[@class="count-final"]/g').get('aria-label') == f'{count:,}'
        body += '<g clip-path="url(#slot)">' + motion(number, 'roll', delay+.45) + '</g>'
        for j, line in enumerate(compact if mobile else description):
            body += motion(text(inset, (112 if mobile else 150)+j*20, line, 13 if mobile else 14, foreground), 'rise', delay+.75+j*.1)
        card(name+suffix, tile_height+gutter, motion(body, 'tile', delay), column, None, left, bottom=gutter, css=ROW_CSS)

    size = 34 if mobile else 39
    heading = '<style>@media(prefers-color-scheme:dark){.projects-heading g{fill:#e6edf3}}</style>'
    title = text(2, 46, 'What I’m', size, family='serif')
    title += text(2+advance('What I’m ', size, family='serif'), 46, 'building', size, family='serif-italic')
    heading += '<g class="projects-heading">' + motion(title, 'rise', 4.4) + '</g>'
    card('projects-title'+suffix, 64, heading, width, None, css=ROW_CSS)
    for i, name in enumerate(selected):
        repo = by_name[name]
        short, description, compact = selected[name]
        height = 156 if mobile else 176
        left = i * gutter / 3
        y = 32 if mobile else 39
        body = f'<rect x="{inset}" y="{y-9}" width="8" height="8" rx="2" fill="{accents[i]}"/>'
        body += text(inset+16, y, short if mobile else name, 16 if mobile else 18, weight=600)
        for j, line in enumerate(compact if mobile else description):
            body += text(inset, (62 if mobile else 72)+j*21, line, 13 if mobile else 14, '#353940')
        stars = repo['stargazers_count']
        meta = repo['language'] or 'Repository'
        if stars:
            meta += f'  ·  {stars} star' + ('s' if stars != 1 else '')
        elif repo.get('homepage'):
            meta += '  ·  Website'
        body += text(inset, height-24, meta, 12, MUTED)
        card('repo-'+name+suffix, height+gutter, motion(body, 'rise', 4.6+i*.12), column,
             '#f3f3f1', left, column-tile_width-left, bottom=gutter, css=ROW_CSS)


def picture(name, alt, link=None, width='100%', newline=True):
    desktop_version = hashlib.sha256((CARDS / f'{name}.svg').read_bytes()).hexdigest()[:10]
    mobile_version = hashlib.sha256((CARDS / f'{name}-mobile.svg').read_bytes()).hexdigest()[:10]
    value = f'<picture><source media="(max-width: 600px)" srcset="./cards/versions/{name}-mobile-{mobile_version}.svg" /><img src="./cards/versions/{name}-{desktop_version}.svg" width="{width}" alt="{html.escape(alt, quote=True)}" /></picture>'
    if link:
        value = f'<a href="{link}">{value}</a>'
    return value+('<br>\n' if newline else '')


readme = '<div align="center">\n'
readme += picture('hero', 'Ahmad Syahani. Frontend and full-stack development in Surabaya. ASCII portrait from my GitHub avatar.', 'https://ahmadsyahani.app')
readme += picture('heatmap', f'Every day, in blue. Daily contributions over the last 12 calendar months. {active} active days. Darker blue indicates more contributions.', f'https://github.com/{USER}?tab=overview')
readme += picture('activity', f"Last 12 calendar months: {stats['total']} contributions. Current / longest streak: {stats['current_streak']} / {stats['longest_streak']} days. Active contribution days: {stats['active']} / {stats['days']}. Busiest day: {best} contributions. Highest month highlighted.")
for name,alt,link in [('build',f'{web_repos} PHP or TypeScript repositories',f'https://github.com/{USER}?tab=repositories'),('mobile',f'{dart_repos} Dart repositories',f'https://github.com/{USER}/Nexa'),('code',f'{profile["public_repos"]} public repositories',f'https://github.com/{USER}?tab=repositories')]:
    readme += picture(name, alt, link, '33.333%', False)
readme += '<br>\n'
readme += picture('projects-title', 'What I’m building. Selected repositories.')
for name in selected:
    readme += picture('repo-'+name, name+'. '+' '.join(selected[name][1]), f'https://github.com/{USER}/{name}', '33.333%', False)
readme += '\n'
readme += '\n</div>\n\n<p align="center"><a href="https://ahmadsyahani.app">Website</a> &nbsp;/&nbsp; <a href="https://github.com/ahmadsyahani">GitHub</a> &nbsp;/&nbsp; <a href="./STATIC.md">Pause animations / Static view</a></p>\n'
(ROOT / 'README.md').write_text(readme, encoding='utf-8')
static_readme = readme.replace('./STATIC.md', './README.md').replace('Pause animations / Static view', 'Resume animations').replace('./cards/', './cards/static/')
(ROOT / 'STATIC.md').write_text(static_readme, encoding='utf-8')
assert len(lines) == 53 and all(len(line) == 100 for line in lines)
for path in re.findall(r'src="\./([^"]+)"', readme):
    assert (ROOT / path.split('?')[0]).is_file(), path
print(f'Rendered {len(list(CARDS.glob("*.svg")))} SVG cards; {len(days)} days; {total} contributions')
