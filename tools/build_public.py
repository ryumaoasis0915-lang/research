#!/usr/bin/env python3
"""研究マップの公開版 index.html を作る。

使い方: python3 -I tools/build_public.py <research-map フォルダ> [--with-benchmark]

元データから、公開しない情報（GoogleドライブのファイルIDとリンク、
手元のPDFの一覧、作業用の項目）を除いてから index.html を書き出す。
ベンチマークのページは、未発表の研究の概要と先行研究との比較を含むので、
--with-benchmark を付けたときだけ載せる。
雛形が変わって除ききれないときは、書き出さずにエラーで止まる。
"""
import json
import re
import sys
from pathlib import Path

# u は「本研究での使いどころ」。未発表の論文の構想なので公開しない。
PRIVATE_KEYS = {'pdf', 'src', 'u'}

# (雛形の正規表現, 置き換え後)。どれも1か所だけに一致しなければならない。
EDITS = [
    (r'<button class="chip" id="fpdf">', '<button class="chip" id="fpdf" hidden>'),
    (r'\$\{o\.pdf\?`<a class="p" href="https://drive\.google\.com/.*?</a>`:\'\'\}', ''),
    (r"const u=U\.filter\(.*?</details>`:'';", ''),
    (r"<div><b>\$\{st\.v==='H'\?BM\.length:items\.filter\(o=>o\.pdf\)\.length\}</b>\$\{st\.v==='H'\?'ベンチマーク論文':'手元にPDFあり'\}</div>",
     "${st.v==='H'&&BM.length?`<div><b>${BM.length}</b>ベンチマーク論文</div>`:''}"),
    (r'「手元にPDFあり」で、博士研究フォルダにある文献だけに絞れます。', ''),
    (r'手元のPDF、出版社のページ、Google Scholarへのリンク', '出版社のページとGoogle Scholarへのリンク'),
    (r'博士研究フォルダのPDFを題名から機械的に照合して登録したもので、', '題名から機械的に照合して登録したもので、'),
    (r'要点未記入。博士研究フォルダのPDFを題名から照合して登録しました。', '要点未記入。題名から照合して登録しました。'),
    (r'\$\{o\.u\?`<h4>本研究での使いどころ（提案）</h4>.*?`:\'\'\}', ''),
    (r'学生を「[^」]*」として位置づけるための文献を並べました', '文献を並べました'),
    (r'学生を「[^」]*」として位置づける理論を確認します', '学生をよそ者として捉える理論を確認します'),
    (r"\['学生という[^']*','学生は、[^。']*。内部者に", "['学生とよそ者論','内部者に"),
    (r",\['h','[^']*（提案）'\]", ''),
    (r"本研究との関係:o\.sm\?\.h\|\|'',", ''),
    (r'</style>', '[hidden]{display:none!important}\n</style>'),
]
# 論文の構想にあたる節。見出しが「（提案）」で終わる節を、数や見出しの段によらず除く。
SUGGESTIONS = r'<h(\d)[^>]*>[^<]*（提案）</h\1>\$\{cards\(\[\[.*?\]\]\)\}'

# ベンチマークのページと、そこへの入口を除く。
NO_BENCHMARK_EDITS = [
    (r'(?m)^<meta name="claude:search".*\n', ''),
    (r'<a href="#benchmark" data-v="B">ベンチマーク</a>', ''),
    (r'(?m)^<p><b>ベンチマーク。</b>.*</p>\n', ''),
    (r'つの領域、本研究と比べるべきベンチマーク論文、論文の投稿先を', 'つの領域と、論文の投稿先を'),
    (r'つの領域、ベンチマーク、投稿先', 'つの領域と投稿先'),
    (r'中央を選ぶと、本研究と比べるべき研究を並べたベンチマークのページへ、右下の', '右下の'),
    (r"(?m)^B:\{hash:'benchmark'.*\n.*\n", ''),
    (r"st\.v==='B'\?`<b>読み方。</b>色のついた右上.*?`:v\.say", 'v.say'),
    (r"\[\.\.\.'HB(?=[A-Z]+'\]\.filter)", "[...'H"),
    (r'<a class="jmp" href="#benchmark">ベンチマークを見る</a>', ''),
    (r'<g class="hubc" data-v="B" tabindex="0" role="link" aria-label="ベンチマークのマップ">', '<g>'),
    (r'<text x="600" y="332"[^>]*>★ ベンチマーク \$\{BM\.length\}件を見る</text>', ''),
    (r'>\d+名・\d+回・M-GTA</text>', '></text>'),
    (r'(?ms)^B:\(\)=>`<h2>本研究と、必ず比べる研究の比較表.*?(?=^[A-Z]:\(\)=>)', ''),
    (r'(?s)<h2[^>]*>本研究に最も近い研究</h2>.*?(?=<h2 style="margin-top:44px">このマップの使い方</h2>)', ''),
    (r"(?m)^B:\[\['右上が本研究の位置'.*\n", ''),
    (r"\['benchmark','比べる論文を決める',.*?\],", ''),
    (r"\['比べる研究から入る',.*?,1\],", ''),
]
NO_BENCHMARK_FORBIDDEN = [r'\d+名・\d+回', r'\d+回のインタビュー', '#benchmark', '★ ベンチマーク']
FORBIDDEN = [r'drive\.google', r'docs\.google', r'claude\.ai', '博士研究フォルダ', '（提案）', '若いよそ者', '/mnt/', 'マイドライブ']


def main():
    args = sys.argv[1:]
    benchmark = '--with-benchmark' in args
    args = [a for a in args if a != '--with-benchmark']
    if len(args) != 1:
        sys.exit(__doc__)
    edits = EDITS + ([] if benchmark else NO_BENCHMARK_EDITS)
    private = PRIVATE_KEYS | (set() if benchmark else {'bm'})
    forbidden = FORBIDDEN + ([] if benchmark else NO_BENCHMARK_FORBIDDEN)
    src = Path(args[0])
    load = lambda name: json.loads((src / name).read_text(encoding='utf-8'))
    data, unsorted, meta, journals, trends, glossary = map(
        load, ('data.json', 'unsorted.json', 'meta.json', 'journals.json', 'trends.json',
               'glossary.json'))
    html = (src / 'template.html').read_text(encoding='utf-8')

    for pattern, replacement in edits:
        html, count = re.subn(pattern, lambda _: replacement, html)
        if count != 1:
            sys.exit(f'雛形が変わっています（一致 {count} 件）: {pattern}')

    html = re.sub(SUGGESTIONS, '', html)
    # 雛形で年表の枠と文献ボタンが同じクラス名 tl を使い、年表が楕円に切り取られるのを防ぐ。
    # 雛形側で直れば、どちらも一致しなくなり何もしない。
    html = re.sub(r'(?m)^\.tl(?=\{font:|:hover)', 'button.tl', html)
    html = html.replace('body.home .tl,', 'body.home div.tl,')

    public = [{k: v for k, v in o.items() if k not in private} for o in data]
    for o in public:
        if 'sm' in o:  # h は「このマップでの使いどころ（提案）」
            o['sm'] = {k: v for k, v in o['sm'].items() if k != 'h'}
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    for mark, value in (
        ('__DATA__', public),
        ('__UNSORTED__', []),
        ('__META__', {k: meta[k] for k in ('updated', 'next', 'latest', 'round') if k in meta}),
        ('__JOURNALS__', journals),
        ('__TRENDS__', {k: trends[k] for k in ('date', 'topics', 'themes')}),
        ('__GLOSS__', glossary),
    ):
        if html.count(mark) != 1:
            sys.exit(f'雛形の {mark} が1か所ではありません')
        html = html.replace(mark, dump(value))

    unfilled = re.findall(r'__[A-Z]+__', html)
    if unfilled:
        sys.exit(f'埋められていない印があります: {unfilled}')

    ids = [o['pdf'] for o in data if o.get('pdf')] + [o['id'] for o in unsorted]
    ideas = [t for o in data for t in (o.get('u'), o.get('sm', {}).get('h')) if t]
    leaks = [w for w in ids + [dump(t)[1:-1] for t in ideas] if w in html] + [w for w in forbidden if re.search(w, html)]
    leaks += re.findall(r'[\w.+-]+@[\w-]+\.[\w.]+', html)
    if leaks:
        sys.exit(f'公開しない情報が残っています: {leaks[:5]}')

    out = Path(__file__).resolve().parent.parent / 'index.html'
    out.write_text(html, encoding='utf-8')
    print(f'{out.name}: 文献 {len(public)} 件、更新日 {meta["updated"]}')


if __name__ == '__main__':
    main()
