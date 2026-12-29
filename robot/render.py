# Робот «Ролики» v2 (29.12.2026), запускается из .github/workflows/render-videos.yml
# videos/sv|jm/<имя>.mp4 (+ <имя>.txt) и ссылки из videos/sv|jm/links.txt -> ready/sv|jm/<имя>.mp4 (1080x1920)
# Оформление: заставка 0.6 с -> ролик (полоса страницы, лого, плашка-контекст, ХУК крупно первые 2.5 с, подпись)
#             -> ПОВТОР главного момента в замедлении (самый громкий момент звука) -> концовка «follow for more»;
#             звук (30.12.2026): родной звук заменяется трендовым треком из TikTok — список треков videos/<c>/music.txt
#             (обновляет разведчик: «ссылка на ролик с треком | название»), треки идут по очереди; родной звук — строкой «без музыки».
# <имя>.txt / строка links.txt (через |), всё по желанию:
#   0:10-0:55              кусок (по умолчанию первые 45 с)
#   текст: …               подпись-плашка над видео
#   хук: …                 крупный текст первые 2.5 с (по умолчанию WAIT FOR IT… / MIRA ESTO…)
#   контекст: …            плашка сверху: кто, против кого, турнир (только если известно!)
#   музыка: <ссылка TikTok>  взять трек из этого ролика;  без музыки — родной звук;  с битом — наш бит поверх родного
#   без повтора            не делать замедленный повтор
#   полное оформление / простое оформление — выбрать вручную (по умолчанию чередуются: через одно)
#   остальное              описание для бота (по нему GPT пишет пост)
# Подборка: videos/<c>/<имя>.comp.txt — «заголовок: TOP 3 GOALS», дальше по строке на ролик (ссылка или файл из videos/<c>, можно «| подпись»)
import os, re, json, subprocess, sys, math, random, wave, struct, tempfile, shutil
from PIL import Image, ImageDraw, ImageFont

FF = os.environ.get('FFMPEG', 'ffmpeg')
FONT = os.environ.get('FONT', '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf')
FONTB = os.environ.get('FONTB', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf')
W, H, FPS, MAXLEN = 1080, 1920, 30, 45
EXT = ('.mp4', '.mov', '.m4v', '.webm')
PAGES = {
    'jm': dict(name='SELECTA SPORTS', c1=(0, 140, 55), c2=(254, 209, 0), dark=(6, 26, 14), hook='WAIT FOR IT...', replay='REPLAY', follow='FOLLOW FOR MORE'),
    'sv': dict(name='CHIVO SPORTS', c1=(16, 72, 180), c2=(255, 255, 255), dark=(6, 18, 58), hook='MIRA ESTO...', replay='REPETICIÓN', follow='SÍGUENOS PARA MÁS'),
}
TMP = tempfile.mkdtemp(prefix='rv_')

def sh(cmd): subprocess.check_call(cmd)

def sec(t):
    s = 0
    for x in t.strip().split(':'): s = s * 60 + float(x)
    return s

def probe(path):
    r = subprocess.run([FF, '-hide_banner', '-i', path], capture_output=True, text=True).stderr
    h, m, s_ = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r).groups()
    v = re.search(r'Stream #.*Video:.*?(\d{2,5})x(\d{2,5})', r)
    vw, vh = int(v.group(1)), int(v.group(2))
    if re.search(r'rotation of -?(90|270)', r): vw, vh = vh, vw
    return int(h) * 3600 + int(m) * 60 + float(s_), vw, vh, bool(re.search(r'Stream #.*Audio:', r))

def clean(t):  # эмодзи шрифт не рисует — убираем
    return re.sub(r'[^\w\s.,!?¿¡:;\'"«»()%&@#+\-–—/€$…]', '', t or '', flags=re.U).strip()

def font(bold, size): return ImageFont.truetype(FONTB if bold else FONT, size)

def wrap(d, text, f, maxw):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def fit(d, text, bold, size, minsize, maxw, maxlines):
    while True:
        f = font(bold, size); lines = wrap(d, text, f, maxw)
        if len(lines) <= maxlines or size <= minsize: return f, lines, size
        size -= 4

def logo(country, h):
    lg = Image.open(f'robot/logos/{country}.png').convert('RGBA')
    return lg.resize((round(lg.width * h / lg.height), h), Image.LANCZOS)

# ---------- картинки-слои ----------
TOP = 206  # высота фирменной полосы; видео размещается ниже неё и не закрывается

def layer_base(p, country, context, path):
    """фирменная полоса сверху: имя страницы + контекст (кто/против кого/турнир) + лого; полоска снизу"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, TOP - 8], fill=p['c1'] + (245,)); d.rectangle([0, TOP - 8, W, TOP], fill=p['c2'] + (255,))
    lg = logo(country, 150); im.alpha_composite(lg, (W - lg.width - 30, (TOP - 8 - 150) // 2))
    ctx = clean(context); maxw = W - lg.width - 100
    if ctx:
        d.text((44, 52), p['name'], font=font(True, 40), fill=p['c2'] + (255,), anchor='lm')
        f, lines, size = fit(d, ctx, True, 50, 32, maxw, 2); lh = round(size * 1.15)
        y0 = 92 if len(lines) == 1 else 82
        for i, l in enumerate(lines): d.text((44, y0 + i * lh), l, font=f, fill=(255, 255, 255, 255), anchor='lt')
    else:
        d.text((44, (TOP - 8) / 2), p['name'], font=font(True, 64), fill=(255, 255, 255, 255), anchor='lm')
    d.rectangle([0, H - 16, W, H], fill=p['c2'] + (255,))
    im.save(path)

def layer_light(country, path):
    """простое оформление: только лого справа сверху"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); lg = logo(country, 110)
    im.alpha_composite(lg, (W - lg.width - 50, 60)); im.save(path)

def layer_caption(text, vy, path, top=None):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    text = clean(text)
    if text:
        f, lines, size = fit(d, text, False, 54, 36, W - 220, 4); lh = round(size * 1.22)
        tw = max(d.textlength(l, font=f) for l in lines); bw, bh = tw + 64, lh * len(lines) + 40
        t0 = TOP if top is None else max(top, 200)
        y = max(t0 + 40, vy - bh - 36) if vy > t0 + bh + 80 else H - bh - 200
        x = (W - bw) / 2
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=22, fill=(255, 255, 255, 255))
        for i, l in enumerate(lines): d.text((W / 2, y + 20 + i * lh + lh / 2), l, font=f, fill=(12, 12, 12, 255), anchor='mm')
    im.save(path)

def layer_big(text, color, path, y=0.33, size=112):
    """крупный текст с обводкой (хук / номер в подборке)"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    text = clean(text).upper()
    f, lines, sz = fit(d, text, True, size, 64, W - 120, 3); lh = round(sz * 1.12)
    y0 = H * y - lh * len(lines) / 2
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + i * lh + lh / 2), l, font=f, fill=color + (255,), anchor='mm', stroke_width=max(6, sz // 12), stroke_fill=(0, 0, 0, 255))
    im.save(path)

def layer_label(text, p, path):
    """метка ПОВТОР в углу"""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = font(True, 50); tw = d.textlength(text, font=f)
    x0 = W - 40 - tw - 70  # справа: слева у вертикальных роликов обычно их табло
    d.rounded_rectangle([x0, TOP + 24, W - 40, TOP + 104], radius=16, fill=(220, 20, 30, 240))
    d.ellipse([x0 + 20, TOP + 50, x0 + 48, TOP + 78], fill=(255, 255, 255, 255))
    d.text((x0 + 60, TOP + 64), text, font=f, fill=(255, 255, 255, 255), anchor='lm')
    im.save(path)

def card(p, country, big, small, path):
    """заставка / концовка: цвет страницы, лого, надписи"""
    im = Image.new('RGB', (W, H), p['dark']); d = ImageDraw.Draw(im)
    for yy in range(H):
        t = yy / H; d.line([(0, yy), (W, yy)], fill=tuple(int(a + (b - a) * t) for a, b in zip(p['c1'], p['dark'])))
    im = im.convert('RGBA'); lg = logo(country, 420); im.alpha_composite(lg, ((W - lg.width) // 2, 560))
    d = ImageDraw.Draw(im)
    if big: d.text((W / 2, 1120), clean(big), font=font(True, 74), fill=(255, 255, 255, 255), anchor='mm')
    if small: d.text((W / 2, 1220), clean(small), font=font(True, 48), fill=p['c2'] + (255,), anchor='mm')
    im.convert('RGB').save(path)

# ---------- видео ----------
def loudest(path, ln):
    """секунда с самым громким звуком (крик трибун / комментатора) — для повтора"""
    try:
        raw = subprocess.run([FF, '-nostdin', '-loglevel', 'error', '-i', path, '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'], capture_output=True).stdout
        n = len(raw) // 2
        if n < 8000 * 3: return None
        smp = struct.unpack('<%dh' % n, raw[:n * 2]); step = 2000  # 0.25 с
        e = [sum(x * x for x in smp[i:i + step]) / step for i in range(0, n - step, step)]
        win = 8; best, bi = -1, 0
        for i in range(4, len(e) - win):  # не первую секунду
            s = sum(e[i:i + win])
            if s > best: best, bi = s, i
        return (bi + win / 2) * 0.25
    except Exception as ex:
        print('громкость не посчитана:', ex); return None

def seg(src, start, end, has_a, ov_paths, out, slow=1.0, hook=None, hook_t=2.5, top=None):
    top = TOP if top is None else top
    """кусок ролика: размытый фон + видео по центру + слои; slow=2 — замедление в 2 раза"""
    ins = [FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', f'{start:.2f}', '-to', f'{end:.2f}', '-i', src]
    for o in ov_paths: ins += ['-i', o]
    if hook: ins += ['-i', hook]
    if not has_a: ins += ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo']
    fc = (f'[0:v]setpts={slow}*PTS,split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2,eq=brightness=-0.15[bg];'
          f'[b]scale={W}:{H - top - (16 if top else 0)}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:{top}+({H - top - (16 if top else 0)}-h)/2[v0]')
    k = 0
    for i, _ in enumerate(ov_paths):
        fc += f';[v{k}][{i + 1}:v]overlay=0:0' + (f":enable='gte(t,{hook_t})'" if (hook and i == len(ov_paths) - 1) else '') + f'[v{k + 1}]'; k += 1
    if hook:
        fc += f";[v{k}][{len(ov_paths) + 1}:v]overlay=0:0:enable='lt(t,{hook_t})'[v{k + 1}]"; k += 1
    fc += f';[v{k}]fps={FPS},format=yuv420p[vo]'
    ai = '0:a:0' if has_a else f'{len(ov_paths) + (2 if hook else 1)}:a'
    af = f'[{ai}]' + ('atempo=0.5,' if slow == 2.0 else '') + 'aresample=44100,aformat=channel_layouts=stereo[ao]'
    dur = (end - start) * slow
    sh(ins + ['-filter_complex', fc + ';' + af, '-map', '[vo]', '-map', '[ao]', '-t', f'{dur:.2f}',
              '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-c:a', 'aac', '-b:a', '160k', '-ar', '44100', out])
    return dur

def still(img, sec_, out):
    sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-loop', '1', '-i', img, '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-t', f'{sec_}',
        '-vf', f'fps={FPS},format=yuv420p', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-c:a', 'aac', '-ar', '44100', out])

def beat(sec_, seed, path):
    """свой бит: бочка/снейр/хэты/бас/аккорды, темп и тональность от seed — каждый раз немного другой"""
    rnd = random.Random(seed); sr = 22050; n = int(sec_ * sr) + sr
    bpm = rnd.choice([100, 108, 115, 122, 128]); b = 60 / bpm
    root = rnd.choice([41.2, 43.65, 46.25, 49.0, 55.0]); prog = rnd.choice([[0, 5, 3, 4], [0, 3, 5, 4], [0, 7, 5, 3]])
    semis = [0, 2, 3, 5, 7, 8, 10]; buf = [0.0] * n
    def add(t0, fn, length):
        i0 = int(t0 * sr)
        for i in range(int(length * sr)):
            j = i0 + i
            if j >= n: break
            buf[j] += fn(i / sr)
    t, beatn = 0.0, 0
    while t < sec_:
        add(t, lambda x: math.sin(2 * math.pi * (55 - 25 * min(x / 0.12, 1)) * x) * math.exp(-x * 9) * 0.9, 0.35) if beatn % 2 == 0 else None
        if beatn % 2 == 1: add(t, lambda x: (rnd.random() * 2 - 1) * math.exp(-x * 22) * 0.45, 0.2)
        for h in (0, 0.5): add(t + h * b, lambda x: (rnd.random() * 2 - 1) * math.exp(-x * 90) * 0.18, 0.05)
        deg = prog[(beatn // 4) % 4]; f0 = root * 2 ** (semis[deg % 7] / 12)
        add(t, lambda x, f=f0: math.sin(2 * math.pi * f * x) * math.exp(-x * 3) * 0.35, b * 0.9)
        if beatn % 4 == 0:
            for iv in (0, 3, 7):
                fc_ = f0 * 4 * 2 ** (iv / 12)
                add(t, lambda x, f=fc_: math.sin(2 * math.pi * f * x) * 0.05 * min(1, x * 8) * math.exp(-x * 0.6), b * 4)
        t += b; beatn += 1
    peak = max(1e-6, max(abs(x) for x in buf))
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, x / peak * 0.85)) * 32000)) for x in buf))

def assemble(parts, music, seed, out, track=None):
    """склейка кусков; track — аудио трендового трека: ЗАМЕНЯЕТ родной звук; music — наш бит под родным звуком"""
    lst = []
    for p_ in parts: lst += ['-i', p_]
    total = sum(probe(p_)[0] for p_ in parts)
    fc = ''.join(f'[{i}:v][{i}:a]' for i in range(len(parts))) + f'concat=n={len(parts)}:v=1:a=1[v][a]'
    if track:
        lst += ['-stream_loop', '-1', '-i', track]
        fc += f';[{len(parts)}:a]atrim=0:{total:.2f},asetpts=N/SR/TB,afade=t=in:d=0.3,afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2,aresample=44100,aformat=channel_layouts=stereo[ao];[a]anullsink'
    elif music:
        bw = os.path.join(TMP, 'beat.wav'); beat(total, seed, bw); lst += ['-i', bw]
        fc += f';[{len(parts)}:a]volume=0.28,aresample=44100,aformat=channel_layouts=stereo[m];[a][m]amix=inputs=2:duration=first:normalize=0[ao]'
    else: fc += ';[a]anull[ao]'
    sh([FF, '-nostdin', '-loglevel', 'error', '-y'] + lst + ['-filter_complex', fc, '-map', '[v]', '-map', '[ao]',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', out])
    return total

def parse(lines_):
    o = dict(start=None, end=None, text='', hook='', context='', music=False, replay=True, style='', track='', orig=False, desc=[])
    for line in lines_:
        line = line.strip()
        if not line: continue
        m = re.match(r'^(\d+(?::\d+){1,2}(?:\.\d+)?)\s*[-–—]\s*(\d+(?::\d+){1,2}(?:\.\d+)?)$', line)
        if m and o['start'] is None: o['start'], o['end'] = sec(m.group(1)), sec(m.group(2)); continue
        m = re.match(r'^(текст|text|texto)\s*:\s*(.*)$', line, re.I)
        if m: o['text'] = m.group(2).strip(); continue
        m = re.match(r'^(хук|hook)\s*:\s*(.*)$', line, re.I)
        if m: o['hook'] = m.group(2).strip(); continue
        m = re.match(r'^(контекст|context|contexto)\s*:\s*(.*)$', line, re.I)
        if m: o['context'] = m.group(2).strip(); continue
        m = re.match(r'^(музыка|music|música|трек)\s*:\s*(https?://\S+)', line, re.I)
        if m: o['track'] = m.group(2); continue
        if re.match(r'^(без музыки|родной звук|no music)$', line, re.I): o['music'] = False; o['orig'] = True; continue
        if re.match(r'^(с битом|with beat)$', line, re.I): o['music'] = True; o['orig'] = True; continue
        if re.match(r'^без повтора$|^no replay$', line, re.I): o['replay'] = False; continue
        if re.match(r'^(полное оформление|full)$', line, re.I): o['style'] = 'full'; continue
        if re.match(r'^(простое оформление|light|simple)$', line, re.I): o['style'] = 'light'; continue
        o['desc'].append(line)
    return o

MUSIC = {}      # страна -> [ссылки на ролики с трендовыми треками] из videos/<c>/music.txt
_AUD = {}
def track_audio(url):
    """скачать ролик TikTok и вынуть из него звук (кэш на прогон)"""
    if url in _AUD: return _AUD[url]
    a = None
    try:
        os.makedirs('tmp_music', exist_ok=True)
        _, path, _, _ = fetch(url, 'tmp_music')
        a = os.path.join('tmp_music', 'a%d.m4a' % len(_AUD))
        sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-i', path, '-vn', '-c:a', 'aac', '-b:a', '160k', a])
        os.remove(path)
    except Exception as e: print('трек не скачался:', url, e); a = None
    _AUD[url] = a
    return a

def pick_track(o, country, n):
    if o.get('orig'): return None, ''
    if o.get('track'): return track_audio(o['track']), o['track']
    lst = MUSIC.get(country) or []
    for k in range(len(lst)):  # по очереди; если трек не скачался — следующий
        u = lst[(n + k) % len(lst)]
        a = track_audio(u)
        if a: return a, u
    return None, ''

def render(src, country, out, meta=None, n_done=0):
    """n_done — сколько роликов страны уже сделано: оформление чередуется (чётные — полное, нечётные — простое)"""
    p = PAGES[country]; base = os.path.splitext(src)[0]; txt = base + '.txt'
    lines_ = (meta or {}).get('lines') or (open(txt, encoding='utf-8', errors='ignore').read().splitlines() if os.path.exists(txt) else [])
    o = parse(lines_)
    dur, vw, vh, has_a = probe(src)
    start = o['start'] or 0; end = min(o['end'] or dur, dur, start + MAXLEN); ln = end - start
    style = o['style'] or ('full' if n_done % 2 == 0 else 'light')
    L = lambda n: os.path.join(TMP, n)
    if style == 'light':  # как раньше: лого + подпись, родной звук, без заставки/хука/повтора/бита
        fh = min(H, round(W * vh / vw)); vy = (H - fh) // 2
        layer_light(country, L('lg.png')); layer_caption(o['text'], vy, L('cap.png'), top=0)
        seg(src, start, end, has_a, [L('lg.png'), L('cap.png')], L('p1.mp4'), top=0)
        tr, tu = pick_track(o, country, n_done)
        total = assemble([L('p1.mp4')], o['music'], os.path.basename(out), out, track=tr)
        for f_ in os.listdir(TMP): os.remove(os.path.join(TMP, f_))
        sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', f'{max(0.5, total / 3):.2f}', '-i', out, '-frames:v', '1', '-q:v', '3', out[:-4] + '_poster.jpg'])
        sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-i', out, '-vf', f'fps=6/{max(total, 1):.2f},scale=270:-2,tile=6x1', '-frames:v', '1', out[:-4] + '.jpg'])
        r = {'file': os.path.basename(out), 'country': country, 'text': o['text'], 'style': 'light', 'desc': ' '.join(o['desc']), 'sec': round(total, 1), 'sound': has_a, 'track': tu}
        if meta: r.update({k: meta[k] for k in ('url', 'title', 'author') if k in meta})
        return r
    AH = H - TOP - 16; fh = min(AH, round(W * vh / vw)); vy = TOP + (AH - fh) // 2
    layer_base(p, country, o['context'], L('base.png')); layer_caption(o['text'], vy, L('cap.png'))
    layer_big(o['hook'] or p['hook'], p['c2'] if country == 'jm' else (255, 230, 0), L('hook.png'))
    layer_label(p['replay'], p, L('rep.png'))
    card(p, country, p['name'], '', L('intro.png')); card(p, country, p['name'], p['follow'], L('outro.png'))
    parts = [L('p0.mp4'), L('p1.mp4')]
    still(L('intro.png'), 0.6, parts[0])
    seg(src, start, end, has_a, [L('base.png'), L('cap.png')], parts[1], hook=L('hook.png'))
    if o['replay'] and ln >= 6:
        pk = loudest(parts[1], ln) if has_a else None
        pk = pk if pk else ln * 0.7
        pk = min(max(pk, 1.6), ln - 1.6)
        parts.append(L('p2.mp4')); seg(src, start + pk - 1.5, start + pk + 1.5, has_a, [L('base.png'), L('rep.png')], parts[-1], slow=2.0)
    parts.append(L('p3.mp4')); still(L('outro.png'), 1.5, parts[-1])
    tr, tu = pick_track(o, country, n_done)
    total = assemble(parts, o['music'], os.path.basename(out), out, track=tr)
    for f_ in os.listdir(TMP):
        if f_ != 'beat.wav': os.remove(os.path.join(TMP, f_))
    n = 6
    sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', '0.7', '-i', out, '-vf', f'fps={n}/{max(total - 1, 1):.2f},scale=270:-2,tile={n}x1', '-frames:v', '1', out[:-4] + '.jpg'])
    sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', f'{min(0.6 + 3.0, total / 2):.2f}', '-i', out, '-frames:v', '1', '-q:v', '3', out[:-4] + '_poster.jpg'])
    r = {'file': os.path.basename(out), 'country': country, 'style': 'full', 'text': o['text'], 'hook': o['hook'], 'context': o['context'], 'desc': ' '.join(o['desc']), 'sec': round(total, 1), 'sound': has_a, 'track': tu}
    if meta: r.update({k: meta[k] for k in ('url', 'title', 'author') if k in meta})
    return r

def compilation(spec, country, out, dl):
    """подборка: заголовок, затем ролики #3 #2 #1 по ~8 с вокруг самого громкого момента"""
    p = PAGES[country]; L = lambda n: os.path.join(TMP, n)
    lines_ = [l.strip() for l in open(spec, encoding='utf-8', errors='ignore').read().splitlines() if l.strip()]
    title = next((re.sub(r'^(заголовок|title|título)\s*:\s*', '', l, flags=re.I) for l in lines_ if re.match(r'^(заголовок|title|título)\s*:', l, re.I)), 'TOP 3')
    co = parse([l for l in lines_ if re.match(r'^(музыка|music|música|трек)\s*:|^(без музыки|родной звук)$', l, re.I)])
    items = [l for l in lines_ if not re.match(r'^(заголовок|title|título|музыка|music|música|трек)\s*:|^(без музыки|родной звук)$', l, re.I)][:5]
    card(p, country, title, p['name'], L('ct.png')); card(p, country, p['name'], p['follow'], L('outro.png'))
    parts = [L('c0.mp4')]; still(L('ct.png'), 1.6, parts[0])
    k = len(items); titles = []
    for i, it in enumerate(items):
        bits = [x.strip() for x in it.split('|')]; ref = bits[0]
        src = dl(ref) if ref.startswith('http') else os.path.join(os.path.dirname(spec), ref)
        dur, vw, vh, has_a = probe(src)
        pk = loudest(src, dur) if has_a else None; pk = pk if pk else dur * 0.6
        s = max(0, min(pk - 5, dur - 8)); e = min(dur, s + 8)
        layer_base(p, country, bits[1] if len(bits) > 1 else '', L('b.png')); layer_big(f'#{k - i}', p['c2'] if country == 'jm' else (255, 230, 0), L('n.png'), y=0.80, size=170)
        parts.append(L(f'c{i + 1}.mp4')); seg(src, s, e, has_a, [L('b.png'), L('n.png')], parts[-1])
        titles.append(bits[1] if len(bits) > 1 else ref)
    parts.append(L('cz.mp4')); still(L('outro.png'), 1.5, parts[-1])
    tr, tu = pick_track(co, country, 0)
    total = assemble(parts, False, os.path.basename(out), out, track=tr)
    sh([FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', '2.5', '-i', out, '-frames:v', '1', '-q:v', '3', out[:-4] + '_poster.jpg'])
    return {'file': os.path.basename(out), 'country': country, 'text': title, 'desc': 'Подборка: ' + '; '.join(titles), 'sec': round(total, 1), 'sound': True, 'comp': True}

YTDLP = os.environ.get('YTDLP', 'yt-dlp')

def fetch(url, tmp):
    proxy = os.environ.get('YTDLP_PROXY', '').strip()
    out = subprocess.run([YTDLP] + (['--proxy', proxy] if proxy else []) + ['--no-playlist', '--no-warnings', '-q', '--no-simulate', '--max-filesize', '300M',
                          '-f', 'bv*[height<=720]+ba/b[height<=720]/b', '--merge-output-format', 'mp4', '--ffmpeg-location', FF,
                          '-o', os.path.join(tmp, '%(extractor)s_%(id)s.%(ext)s'),
                          '--print', '%(extractor)s_%(id)s\t%(title)s\t%(uploader)s', '--print', 'after_move:filepath', url],
                         capture_output=True, text=True, timeout=600)
    if out.returncode: raise RuntimeError(' / '.join(l for l in (out.stderr or out.stdout).splitlines() if 'ERROR' in l) or out.stderr[-300:])
    info, path = out.stdout.strip().splitlines()[-2:]
    vid, title, author = (info.split('\t') + ['', ''])[:3]
    return vid, path, title, author

def links(country, idx, done_urls):
    lf = f'videos/{country}/links.txt'
    if not os.path.exists(lf): return
    tmp = 'tmp_dl'; os.makedirs(tmp, exist_ok=True)
    for line in open(lf, encoding='utf-8', errors='ignore').read().splitlines():
        parts = [x.strip() for x in line.split('|')]
        url = parts[0]
        if not url.startswith('http') or url in done_urls: continue
        try:
            vid, path, title, author = fetch(url, tmp)
            meta = {'url': url, 'title': title, 'author': author, 'lines': parts[1:] + [title]}
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', vid)[:60] + '.mp4'
            idx.append(render(path, country, f'ready/{country}/{safe}', meta, n_done=sum(1 for i in idx if not i.get('comp')))); print('готово по ссылке:', country, safe, '|', title)
            os.remove(path)
        except Exception as e:
            print('ОШИБКА ссылки:', url, e)
            with open(f'ready/{country}/errors.txt', 'a', encoding='utf-8') as ef: ef.write(f'{url}\n  {str(e)[-300:]}\n')

def main():
    bad = 0
    for country in ('sv', 'jm'):
        os.makedirs(f'ready/{country}', exist_ok=True)
        idx_path = f'ready/{country}/index.json'
        idx = json.load(open(idx_path)) if os.path.exists(idx_path) else []
        done = {i.get('file') for i in idx}; done_urls = {i['url'] for i in idx if i.get('url')}
        d = f'videos/{country}'
        if not os.path.isdir(d): continue
        if os.path.exists(f'ready/{country}/errors.txt'): os.remove(f'ready/{country}/errors.txt')
        mf = f'videos/{country}/music.txt'
        MUSIC[country] = [l.split('|')[0].strip() for l in open(mf, encoding='utf-8', errors='ignore').read().splitlines() if l.strip().startswith('http')] if os.path.exists(mf) else []
        if not MUSIC[country] and os.path.exists(f'{d}/links.txt'):  # нет music.txt — свежие треки, которые разведчик проставил в links.txt
            seen_ = []
            for l in reversed(open(f'{d}/links.txt', encoding='utf-8', errors='ignore').read().splitlines()):
                for m in re.finditer(r'(?:музыка|music)\s*:\s*(https?://[^\s|]+)', l, re.I):
                    if m.group(1) not in seen_: seen_.append(m.group(1))
            MUSIC[country] = seen_[:6]
        links(country, idx, done_urls)
        for name in sorted(os.listdir(d)):
            full = os.path.join(d, name)
            if name.lower().endswith('.comp.txt'):
                safe = 'comp_' + re.sub(r'[^A-Za-z0-9_-]', '_', name[:-9]) + '.mp4'
                if safe in done: continue
                try:
                    idx.append(compilation(full, country, f'ready/{country}/{safe}', lambda u: fetch(u, 'tmp_dl')[1])); print('подборка готова:', safe)
                except Exception as e: print('ОШИБКА подборки:', name, e); bad += 1
                continue
            if not name.lower().endswith(EXT): continue
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', os.path.splitext(name)[0]) + '.mp4'
            if safe in done: continue
            try:
                idx.append(render(full, country, f'ready/{country}/{safe}', n_done=sum(1 for i in idx if not i.get('comp')))); print('готово:', country, safe)
            except Exception as e:
                print('ОШИБКА:', name, e); bad += 1
        json.dump(idx, open(idx_path, 'w'), ensure_ascii=False, indent=1)
    shutil.rmtree(TMP, ignore_errors=True); shutil.rmtree('tmp_music', ignore_errors=True)
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()
