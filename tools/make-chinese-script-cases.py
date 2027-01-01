#!/usr/bin/env python3
"""Make tests/engine/chinese_script_cases.json: Simplified Chinese and what OpenCC's own converter makes
of it as Taiwan's (s2twp) and Hong Kong's (s2hkp) Traditional, and of that back to Simplified (tw2sp
and hk2sp, as the word list reads a word typed in Traditional), for the test that NowCaption's
converter (src/nowcaption/engine/chinese_script.py) gives the same.

    pip install opencc==1.4.2
    make-chinese-script-cases.py -o tests/engine/chinese_script_cases.json

OpenCC's converter is given NowCaption's own copy of the tables (src/nowcaption/engine/opencc/), in
configurations that are OpenCC's own with those files (configs() below), so the test is of the code:
the same tables must give the same text. The OpenCC version must be the one the tables are from.
tools/check-chinese-script.py compares the result with OpenCC's own tables too, on real text.

The texts are sentences written for this test, as captions of everyday speech would have them, and
strings made of the tables' own keys, Chinese characters, CJK compatibility ideographs, punctuation,
Latin words and digits, picked at random (with a fixed seed, so the file is the same each time), which
go through every rule the tables have.
"""
import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

import opencc

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / 'src/nowcaption/engine/opencc'
VERSION = '1.4.2'
# OpenCC's configurations (data/config/<name>.json), as chinese_script.py's CONFIGS and BACK have them:
# the normalisation, the tables text is cut into phrases with, and each step's tables (several in a list:
# one table, OpenCC's "union" group)
NORMAL = 'CJK_Compatibility_Ideographs'
PHRASES = ['STPhrases', 'STPhrases_GeneratedFromRegionalPhrases']
CONFIGS = {
    's2twp': (PHRASES, [[PHRASES, 'STCharacters'], ['TWPhrases', 'TWVariantsPhrases', 'TWVariants']]),
    's2hkp': (PHRASES, [[PHRASES, 'STCharacters'], ['HKPhrases', 'HKVariantsPhrases', 'HKVariants']]),
    # without TSCharactersExt, as OpenCC(..., include_tofu_risk_dictionaries=False) has them
    'tw2sp': ('TSPhrases', [['TWPhrasesRev', 'TWVariantsRevPhrases', 'TWVariantsRev'], ['TSPhrases', 'TSCharacters']]),
    'hk2sp': ('TSPhrases', [['HKPhrasesRev', 'HKVariantsRevPhrases', 'HKVariantsRev'], ['TSPhrases', 'TSCharacters']]),
}
SCRIPTS = {'taiwan': ('s2twp', 'tw2sp'), 'hong-kong': ('s2hkp', 'hk2sp')}
SENTENCES = [
    '这个软件的信息很重要。', '我的头发很长，每天都要洗头发。', '把衣服晾干了再收进来，干净的放在这里。',
    '你在干什么？我们一起干活吧。', '他很能干，干部们都喜欢他。', '我们用鼠标点击这个文件夹。',
    '打开浏览器，在网上搜索一下视频。', '服务器的内存不够了，硬盘也满了。', '人工智能和互联网改变了我们的生活。',
    '我的手机没电了，你能借我充电器吗？', '下午三点在会议室开会，别迟到了。', '今天天气很好，我们去公园散步吧。',
    '后来他去了美国，在纽约住了十年。', '皇后的面前放着一碗面条。', '这里的里面还有一个房间。',
    '我只有一只猫和两只狗。', '台湾和香港的朋友都来了。', '他们系里的老师都很好。',
    '你看着办吧，着急也没有用。', '我们先吃饭，然后再看电影。', '这部电影的结局让人很感动。',
    '请把打印机的墨盒换一下。', '程序员正在调试数据库的代码。', '这个网站的用户越来越多了。',
    '他发了一条短信给我，说他马上就到。', '发展经济要靠科技和教育。', '我们的出租车司机很友好。',
    '冬天吃火锅最舒服了。', '这个问题我们下次再讨论。', '他用 YouTube 看了一个 3D 打印的视频。',
    '我买了一台新的笔记本电脑，用的是 Linux 系统。', '欢迎大家来参加今天的活动，我们马上开始。',
    '现在是十点整，我们准备出发。', '这件事情我还没有想好，你给我一点时间。', '他说：“我明天就回来。”',
    '学校里有很多学生在复习考试。', '医生说我需要多喝水，少吃辣的。', '我们公司下个月要搬到新的办公楼。',
    '这首歌的歌词写得非常好。', '请大家把手机调成静音。', '他的英文名字叫 Michael。',
    '飞机晚点了两个小时，我们在机场等了很久。', '你可以用 U盘 把文件拷过来。', '面包和牛奶都在冰箱里。',
    '我们一起努力，一定能成功。', '历史上有很多有名的皇帝。', '这个周末我想去爬山。',
    '他把钟表修好了，又准又好看。', '我们需要制定一个计划。', '天上的云越来越多，好像要下雨了。',
    '他借了我一本小说，我还没看完。', '这道题的答案是二十五。', '你吃了吗？我已经吃过了。',
    '那个地方的风景特别美，我们拍了很多照片。', '他是一个很有才华的音乐家。', '请在表格里填上你的名字和电话号码。',
    '网络游戏玩多了对眼睛不好。', '我们在超市买了一些水果和蔬菜。', '新闻报道说明天有台风。',
    '他在美国的硅谷工作，是一名软件工程师。', '我们的产品质量是最好的。',
    # Traditional as people type it into the word list, and CJK compatibility ideographs (豈, 說)
    '軟體和資訊', '臺灣和台灣', '記憶體不夠了', '滑鼠和硬碟', '頭髮乾了', '衛生紙在裏面',
    '\uf900\uf96f\uf9b4 \U0002f800',
]


def keys(names):
    out = []
    for name in names:
        for line in (TABLES / f'{name}.txt').read_text(encoding='utf-8').splitlines():
            if line and not line.startswith('#'):
                out.append(line.split('\t', 1)[0])
    return out


def random_strings(count, seed=1):
    """Strings of the tables' keys, Chinese characters, compatibility ideographs, punctuation, Latin
    words and digits."""
    simplified = keys(['STPhrases', 'STPhrases_GeneratedFromRegionalPhrases', 'STCharacters'])
    traditional = keys(['TSPhrases', 'TSCharacters', 'TWPhrasesRev', 'HKPhrasesRev', 'TWVariantsRevPhrases',
                        'HKVariantsRevPhrases'])
    compatible = keys([NORMAL])
    chinese = [bytes([hi, lo]).decode('gb2312', 'ignore') for hi in range(0xB0, 0xF8) for lo in range(0xA1, 0xFF)]
    chinese = [c for c in chinese if c]
    bits = ['，', '。', '？', '！', '、', '：', '“', '”', 'YouTube', '10', 'U盘', '·', 'B超', '丁肝']
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        parts = []
        for _ in range(rng.randint(1, 10)):
            r = rng.random()
            parts.append(rng.choice(simplified) if r < 0.5 else rng.choice(traditional) if r < 0.6
                         else rng.choice(compatible) if r < 0.65 else rng.choice(chinese) if r < 0.9
                         else rng.choice(bits))
        out.append(''.join(parts))
    return out


def dict_json(names):
    """A dictionary of OpenCC's configuration: a text table, or several as one ("union")."""
    if isinstance(names, str):
        return {'type': 'text', 'file': f'{names}.txt'}
    return {'type': 'group', 'match_policy': 'union', 'dicts': [dict_json(n) for n in names]}


def configs(folder):
    """OpenCC converters for CONFIGS, with the tables in TABLES (copied into folder, beside them)."""
    folder = Path(folder)
    for table in TABLES.glob('*.txt'):
        (folder / table.name).write_bytes(table.read_bytes())
    out = {}
    for name, (phrases, steps) in CONFIGS.items():
        config = {'name': name, 'normalization': [{'dict': dict_json(NORMAL)}],
                  'segmentation': {'type': 'mmseg', 'dict': dict_json(phrases)},
                  'conversion_chain': [{'dict': {'type': 'group', 'match_policy': 'short_circuit',
                                                 'dicts': [dict_json(n) for n in step]}} for step in steps]}
        path = folder / f'{name}.json'
        path.write_text(json.dumps(config), encoding='utf-8')
        out[name] = opencc.OpenCC(str(path))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--output', required=True)
    ap.add_argument('--random', type=int, default=400, help='how many random strings (400)')
    a = ap.parse_args()
    if opencc.__version__ != VERSION:
        sys.exit(f'This needs OpenCC {VERSION}, the version of the tables; this is {opencc.__version__}.')
    with tempfile.TemporaryDirectory() as folder:
        c = configs(folder)
        cases = []
        for text in SENTENCES + random_strings(a.random):
            case = {'text': text}
            for script, (there, back) in SCRIPTS.items():
                case[script] = c[there].convert(text)
                case[f'{script} back'] = c[back].convert(case[script])  # what the word list reads it as
            cases.append(case)
    data = {'about': f'What OpenCC {VERSION}\'s converter makes of each text with NowCaption\'s copy of its '
                     'tables: s2twp (taiwan), s2hkp (hong-kong), then tw2sp and hk2sp of those (back), '
                     'from tools/make-chinese-script-cases.py', 'cases': cases}
    Path(a.output).write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    changed = sum(case['text'] != case['taiwan'] for case in cases)
    print(f'{a.output}: {len(cases)} texts, {changed} changed for Taiwan')
    return 0


if __name__ == '__main__':
    sys.exit(main())
