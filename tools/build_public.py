#!/usr/bin/env python3
"""研究マップの公開版 index.html を作る。

使い方: python3 -I tools/build_public.py <research-map フォルダ>

元データから、公開しない情報（GoogleドライブのファイルIDとリンク、
手元のPDFの一覧、作業用の項目）を除いてから index.html を書き出す。
雛形が変わって除ききれないときは、書き出さずにエラーで止まる。
"""
import json
import re
import sys
from pathlib import Path

# u は「本研究での使いどころ」。未発表の論文の構想なので公開しない。
PRIVATE_KEYS = {'pdf', 'src', 'add', 'u'}

# (雛形の正規表現, 置き換え後)。どれも1か所だけに一致しなければならない。
EDITS = [
    (r'<button class="chip" id="fpdf">', '<button class="chip" id="fpdf" hidden>'),
    (r'\$\{o\.pdf\?`<a class="p" href="https://drive\.google\.com/.*?</a>`:\'\'\}', ''),
    (r"const u=U\.filter\(.*?</details>`:'';", ''),
    (r"<div><b>\$\{items\.filter\(o=>o\.pdf\)\.length\}</b>手元にPDFあり</div>", ''),
    (r'「手元にPDFあり」で、博士研究フォルダにある文献だけに絞れます。', ''),
    (r'手元のPDF、出版社のページ、Google Scholarへのリンク', '出版社のページとGoogle Scholarへのリンク'),
    (r'博士研究フォルダのPDFを題名から機械的に照合して登録したもので、', '題名から機械的に照合して登録したもので、'),
    (r'要点未記入。博士研究フォルダのPDFを題名から照合して登録しました。', '要点未記入。題名から照合して登録しました。'),
    (r'</style>', '[hidden]{display:none!important}\n</style>'),
]
FORBIDDEN = ['drive.google', 'docs.google', 'claude.ai', '博士研究フォルダ', '/mnt/', 'マイドライブ']


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    load = lambda name: json.loads((src / name).read_text(encoding='utf-8'))
    data, unsorted, meta, journals = map(load, ('data.json', 'unsorted.json', 'meta.json', 'journals.json'))
    html = (src / 'template.html').read_text(encoding='utf-8')

    for pattern, replacement in EDITS:
        html, count = re.subn(pattern, lambda _: replacement, html)
        if count != 1:
            sys.exit(f'雛形が変わっています（一致 {count} 件）: {pattern}')

    public = [{k: v for k, v in o.items() if k not in PRIVATE_KEYS} for o in data]
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    for mark, value in (
        ('__DATA__', public),
        ('__UNSORTED__', []),
        ('__META__', {k: meta[k] for k in ('updated', 'next', 'latest')}),
        ('__JOURNALS__', journals),
    ):
        if html.count(mark) != 1:
            sys.exit(f'雛形の {mark} が1か所ではありません')
        html = html.replace(mark, dump(value))

    ids = [o['pdf'] for o in data if o.get('pdf')] + [o['id'] for o in unsorted]
    leaks = [w for w in FORBIDDEN + ids if w in html]
    leaks += re.findall(r'[\w.+-]+@[\w-]+\.[\w.]+', html)
    if leaks:
        sys.exit(f'公開しない情報が残っています: {leaks[:5]}')

    out = Path(__file__).resolve().parent.parent / 'index.html'
    out.write_text(html, encoding='utf-8')
    print(f'{out.name}: 文献 {len(public)} 件、更新日 {meta["updated"]}')


if __name__ == '__main__':
    main()
