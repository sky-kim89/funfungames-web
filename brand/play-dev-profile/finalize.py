"""Crop, resize, strip alpha, compress, and verify Play profile artwork."""
import io
import json
import shutil
import sys
from pathlib import Path
from PIL import Image

manifest = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
records = []
for item in manifest['assets']:
    src = Image.open(item['source'])
    size = (512, 512) if item['kind'] == 'icon' else (4096, 2304)
    ratio = size[0] / size[1]
    w, h = src.size
    if w / h > ratio:
        crop_w = h * ratio
        box = ((w-crop_w)/2, 0, (w+crop_w)/2, h)
    else:
        crop_h = w / ratio
        box = (0, (h-crop_h)/2, w, (h+crop_h)/2)
    img = src.crop(box).resize(size, Image.Resampling.LANCZOS).convert('RGB')
    dest = out / item['name']
    if dest.exists():
        raise FileExistsError(dest)
    quality = None
    if item['kind'] == 'icon':
        img.save(dest, format='PNG', optimize=True)
    else:
        for quality in range(90, 0, -5):
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=quality, optimize=True, progressive=True)
            if len(buf.getvalue()) <= 1_000_000:
                dest.write_bytes(buf.getvalue())
                break
        else:
            raise ValueError('Cannot fit JPEG under 1 MB')
    with Image.open(dest) as check:
        record = dict(file=dest.name, width=check.width, height=check.height,
                      mode=check.mode, bytes=dest.stat().st_size, jpeg_quality=quality)
        assert check.size == size and check.mode == 'RGB'
        assert dest.stat().st_size <= 1_000_000
        if item['kind'] == 'icon':
            # PNG IHDR: 8 bits/channel, truecolor (color type 2), no alpha.
            raw = dest.read_bytes()
            assert raw[24] == 8 and raw[25] == 2
        records.append(record)
        print(json.dumps(record))
for source, target in [('dev_icon_512_a.png', 'dev_icon_512.png'),
                       ('dev_header_4096x2304_b.jpg', 'dev_header_4096x2304.jpg')]:
    dest = out / target
    if dest.exists():
        raise FileExistsError(dest)
    shutil.copyfile(out / source, dest)
    with Image.open(dest) as check:
        record = dict(file=target, width=check.width, height=check.height,
                      mode=check.mode, bytes=dest.stat().st_size, same_as=source)
        records.append(record)
        print(json.dumps(record))
(out / 'verification.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
(out / 'generation_prompts.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
shutil.copyfile(__file__, out / 'finalize.py')
