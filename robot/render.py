# Робот «Ролики» (запускается сам из .github/workflows/render-videos.yml): videos/sv|jm/<имя>.mp4 (+ необязательный <имя>.txt) -> ready/sv|jm/<имя>.mp4
# 1080x1920, размытый фон, логотип страницы, подпись-плашка, родной звук, до 60 с.
# <имя>.txt (всё по желанию):
#   0:10-0:55            <- какой кусок взять (по умолчанию первые 60 с)
#   текст: подпись на видео
#   всё остальное         <- описание для бота (что в ролике), по нему GPT пишет пост
import os, re, json, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

FF = os.environ.get('FFMPEG', 'ffmpeg')
FONT = os.environ.get('FONT', '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf')
W, H, MAXLEN = 1080, 1920, 60
EXT = ('.mp4', '.mov', '.m4v', '.webm')

def sec(t):
    p = [float(x) for x in t.strip().split(':')]
    s = 0
    for x in p: s = s * 60 + x
    return s

def probe(path):
    # длительность/размер/есть ли звук — из вывода ffmpeg -i (ffprobe не нужен)
    r = subprocess.run([FF, '-hide_banner', '-i', path], capture_output=True, text=True).stderr
    h, m, s_ = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r).groups()
    v = re.search(r'Stream #.*Video:.*?(\d{2,5})x(\d{2,5})', r)
    rot = re.search(r'rotation of -?(90|270)', r)
    vw, vh = int(v.group(1)), int(v.group(2))
    if rot: vw, vh = vh, vw
    return int(h) * 3600 + int(m) * 60 + float(s_), vw, vh, bool(re.search(r'Stream #.*Audio:', r))

def wrap(draw, text, font, maxw):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=font) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def overlay(path_png, logo_path, text, vy):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    lg = Image.open(logo_path).convert('RGBA'); lh = 110; lg = lg.resize((round(lg.width * lh / lg.height), lh))
    im.alpha_composite(lg, (W - lg.width - 50, 60))
    text = re.sub(r'[^\w\s.,!?¿¡:;\'"«»()%&@#+\-–—/€$]', '', text or '', flags=re.U).strip()
    if text:
        size = 54
        while True:
            f = ImageFont.truetype(FONT, size); lines = wrap(d, text, f, W - 220)
            if len(lines) <= 4 or size <= 36: break
            size -= 4
        lh_ = round(size * 1.22); tw = max(d.textlength(l, font=f) for l in lines)
        bw, bh = tw + 64, lh_ * len(lines) + 40
        y = max(200, vy - bh - 40) if vy > 260 else 230
        x = (W - bw) / 2
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=22, fill=(255, 255, 255, 255))
        for i, l in enumerate(lines):
            d.text((W / 2, y + 20 + i * lh_ + lh_ / 2), l, font=f, fill=(12, 12, 12, 255), anchor='mm')
    im.save(path_png)

def poster(mp4, ln):
    # обложка поста (кадр с лого и подписью) — для канала проверки и Pinterest
    subprocess.check_call([FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', f'{max(0.5, ln / 3):.2f}', '-i', mp4, '-frames:v', '1', '-q:v', '3', mp4[:-4] + '_poster.jpg'])

def render(src, country, out, meta=None):
    base = os.path.splitext(src)[0]; txt = base + '.txt'
    start, end, text, desc = None, None, '', []
    lines_ = (meta or {}).get('lines') or (open(txt, encoding='utf-8', errors='ignore').read().splitlines() if os.path.exists(txt) else [])
    if lines_:
        for line in lines_:
            m = re.match(r'^\s*(\d+(?::\d+){1,2}(?:\.\d+)?)\s*[-–—]\s*(\d+(?::\d+){1,2}(?:\.\d+)?)\s*$', line)
            if m and start is None: start, end = sec(m.group(1)), sec(m.group(2)); continue
            m = re.match(r'^\s*(текст|text|texto)\s*:\s*(.*)$', line, re.I)
            if m: text = m.group(2).strip(); continue
            if line.strip(): desc.append(line.strip())
    dur, vw, vh, has_a = probe(src)
    start = start or 0; end = min(end or dur, dur, start + MAXLEN)
    fh = min(H, round(W * vh / vw)); vy = (H - fh) // 2
    ov = out[:-4] + '_ov.png'
    overlay(ov, f'robot/logos/{country}.png', text, vy)
    fc = ('[0:v]split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=40:2,eq=brightness=-0.12[bg];'
          '[b]scale=1080:1920:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2[v];[v][1:v]overlay=0:0,fps=30,format=yuv420p[o]')
    cmd = [FF, '-nostdin', '-loglevel', 'error', '-y', '-ss', str(start), '-to', str(end), '-i', src, '-i', ov,
           '-filter_complex', fc, '-map', '[o]'] + (['-map', '0:a:0', '-c:a', 'aac', '-b:a', '128k'] if has_a else []) + \
          ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-movflags', '+faststart', out]
    subprocess.check_call(cmd)
    n = 6; ln = end - start
    subprocess.check_call([FF, '-nostdin', '-loglevel', 'error', '-y', '-i', out, '-vf', f'fps={n}/{ln:.2f},scale=270:-2,tile={n}x1', '-frames:v', '1', out[:-4] + '.jpg'])
    os.remove(ov)
    poster(out, ln)
    r = {'file': os.path.basename(out), 'country': country, 'text': text, 'desc': ' '.join(desc), 'sec': round(ln, 1), 'sound': has_a}
    if meta: r.update({k: meta[k] for k in ('url', 'title', 'author') if k in meta})
    return r

YTDLP = os.environ.get('YTDLP', 'yt-dlp')

def fetch(url, tmp):
    # скачиваем ролик целиком (до 720p, до 300 МБ), нужный кусок вырезает render()
    proxy = os.environ.get('YTDLP_PROXY', '').strip()  # домашний IP через прокси (секрет GitHub), чтобы YouTube не считал нас ботом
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
    if not os.path.exists(lf): return 0
    bad = 0; tmp = 'tmp_dl'; os.makedirs(tmp, exist_ok=True)
    for line in open(lf, encoding='utf-8', errors='ignore').read().splitlines():
        parts = [x.strip() for x in line.split('|')]
        url = parts[0]
        if not url.startswith('http') or url in done_urls: continue
        try:
            vid, path, title, author = fetch(url, tmp)
            meta = {'url': url, 'title': title, 'author': author, 'lines': parts[1:] + [title]}
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', vid)[:60] + '.mp4'
            idx.append(render(path, country, f'ready/{country}/{safe}', meta)); print('готово по ссылке:', country, safe, '|', title)
            os.remove(path)
        except Exception as e:
            print('ОШИБКА ссылки:', url, e); bad += 1
            with open(f'ready/{country}/errors.txt', 'a', encoding='utf-8') as ef: ef.write(f'{url}\n  {str(e)[-300:]}\n')
    return bad

def main():
    bad = 0
    for country in ('sv', 'jm'):
        os.makedirs(f'ready/{country}', exist_ok=True)
        idx_path = f'ready/{country}/index.json'
        idx = json.load(open(idx_path)) if os.path.exists(idx_path) else []
        done = {i.get('file') for i in idx}; done_urls = {i['url'] for i in idx if i.get('url')}
        d = f'videos/{country}'
        # обложки для роликов, собранных до 22.12.2026
        for it in idx:
            mp = f"ready/{country}/{it.get('file', '')}"
            if it.get('file') and os.path.exists(mp) and not os.path.exists(mp[:-4] + '_poster.jpg'):
                try: poster(mp, float(it.get('sec') or 3)); print('обложка:', mp)
                except Exception as e: print('ОШИБКА обложки:', mp, e)
        if not os.path.isdir(d): continue
        if os.path.exists(f'ready/{country}/errors.txt'): os.remove(f'ready/{country}/errors.txt')
        links(country, idx, done_urls)  # не скачалась ссылка — не «ошибка робота», бот сам напишет об этом в Telegram
        for name in sorted(os.listdir(d)):
            if not name.lower().endswith(EXT): continue
            safe = re.sub(r'[^A-Za-z0-9_-]', '_', os.path.splitext(name)[0]) + '.mp4'
            if safe in done: continue
            try:
                idx.append(render(os.path.join(d, name), country, f'ready/{country}/{safe}')); print('готово:', country, safe)
            except Exception as e:
                print('ОШИБКА:', name, e); bad += 1
        json.dump(idx, open(idx_path, 'w'), ensure_ascii=False, indent=1)

    if bad: sys.exit(1)

main()
