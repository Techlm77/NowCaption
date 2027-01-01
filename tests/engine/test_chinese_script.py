#!/usr/bin/env python3
"""Chinese in Traditional characters (engine/chinese_script.py): the Chinese pack writes Simplified, and
those who read Traditional can have the captions, the transcript and subtitle files in Taiwan's or Hong
Kong's characters and words. The conversion must give what OpenCC 1.4.2's own converter gives with the
same tables (chinese_script_cases.json, from tools/make-chinese-script-cases.py), and the tables must
be OpenCC's, as NOTICE.txt says. The word list is typed as the captions show it, and the teleprompter
follows a script in either script. Fake models; no GTK, audio or downloaded models.
"""
import hashlib
import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import ScriptFollower, chinese_script
from nowcaption.engine.chinese_script import SAME, back_converter, script_converter
from nowcaption.engine.profanity import ProfanityFilter
from nowcaption.words import KEEP_CLOSE, KEEP_OPEN, WordFixes, spaced, unspaced
from support.fakes import SPEECH, Events, FakePunct, FakeRecognizer

CASES = json.loads(Path(__file__).with_name('chinese_script_cases.json').read_text(encoding='utf-8'))['cases']
TABLES = chinese_script.TABLES
CLOSING = re.compile(r'[\s、。，．！？：；）］｝〉》」』】〕〗〙〛〞〟.,!?;:)\]}%]')  # a space or a closing mark


def talk(cap, words):
    """Speak some words, then pause long enough to finish the line."""
    for _ in range(words):
        cap.feed(SPEECH)
    cap.flush()


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.taiwan = script_converter('zh', 'taiwan')
        self.hong_kong = script_converter('zh', 'hong-kong')

    def test_taiwan_has_its_own_characters_and_words(self):
        for simplified, traditional in (('软件', '軟體'), ('信息', '資訊'), ('头发', '頭髮'), ('鼠标', '滑鼠'),
                                        ('视频', '影片'), ('网络', '網路'), ('这里', '這裡')):
            self.assertEqual(self.taiwan.apply(simplified), traditional)

    def test_hong_kong_has_its_own(self):
        for simplified, traditional in (('软件', '軟件'), ('信息', '信息'), ('头发', '頭髮'), ('鼠标', '滑鼠'),
                                        ('这里', '這裏'), ('硬盘', '硬碟')):
            self.assertEqual(self.hong_kong.apply(simplified), traditional)

    def test_one_simplified_character_for_several_traditional_ones_goes_by_its_word(self):
        # 干 is 乾 (dry), 幹 (to do) or 干 (to concern), 发 is 發 (to send) or 髮 (hair), 面 is 面 or 麵
        for text, want in (('干净', '乾淨'), ('晾干了', '晾乾了'), ('你在干什么', '你在幹什麼'), ('能干', '能幹'),
                           ('若干', '若干'), ('发短信', '發簡訊'), ('理发', '理髮'), ('面条', '麵條'),
                           ('面前', '面前'), ('皇后', '皇后'), ('后来', '後來')):
            self.assertEqual(self.taiwan.apply(text), want, text)

    def test_it_gives_what_opencc_gives(self):
        for case in CASES:
            for script, converter in (('taiwan', self.taiwan), ('hong-kong', self.hong_kong)):
                self.assertEqual(converter.convert(case['text']), case[script], (script, case['text']))
                # a clause at a time, as apply() goes, gives the same
                self.assertEqual(converter.plain(case['text']), case[script], (script, case['text']))
                # and back to Simplified, as the word list reads a word typed in Traditional
                back = back_converter(script)
                self.assertEqual(back.convert(case[script]), case[f'{script} back'], (script, case[script]))
                self.assertEqual(back.plain(case[script]), case[f'{script} back'], (script, case[script]))

    def test_compatibility_ideographs_are_made_the_characters_they_stand_for_first(self):
        # OpenCC's normalisation, CJK_Compatibility_Ideographs: U+F900 is 豈 U+8C48, U+F96F 說 U+8AAA,
        # which Hong Kong writes 説
        self.assertEqual(self.taiwan.apply('\uf900'), '豈')
        self.assertEqual(self.hong_kong.apply('\uf96f'), '説')
        self.assertEqual(self.taiwan.apply('\U0002f800'), '麗')
        self.assertEqual(back_converter('taiwan').apply('\uf96f'), '说')
        self.assertEqual(len(self.taiwan.normal), 1002)

    def test_the_way_back_reads_traditional_as_the_model_writes_it(self):
        for script, typed, model in (('taiwan', '軟體', '软件'), ('taiwan', '資訊', '信息'),
                                     ('taiwan', '記憶體', '内存'), ('hong-kong', '滑鼠', '鼠标'),
                                     ('hong-kong', '軟件', '软件'), ('taiwan', '头发', '头发')):
            self.assertEqual(back_converter(script).apply(typed), model, typed)
        self.assertIs(back_converter('simplified'), SAME)
        self.assertEqual((back_converter('taiwan').name, back_converter('hong-kong').name), ('tw2sp', 'hk2sp'))

    def test_the_passage_on_screen_stays_spaced_and_lines_read_without_spaces(self):
        # The Captioner keeps a space between Chinese characters (words.spaced); people read none.
        passage = spaced('我们用 Linux 的软件，看 YouTube 视频。')
        self.assertEqual(self.taiwan.apply(passage, spaced_form=True), spaced('我們用 Linux 的軟體，看 YouTube 影片。'))
        self.assertEqual(self.taiwan.apply(unspaced(passage)), '我們用 Linux 的軟體，看 YouTube 影片。')
        for case in CASES:
            text = unspaced(spaced(case['text']))
            self.assertEqual(self.taiwan.apply(text), unspaced(spaced(case['taiwan'])), case['text'])
            self.assertEqual(self.taiwan.apply(spaced(case['text']), spaced_form=True), spaced(case['taiwan']),
                             case['text'])

    def test_a_latin_letter_and_a_chinese_character_are_one_word_as_the_model_wrote_them(self):
        # words.unspaced() keeps a space between them for reading ("U 盘"), which OpenCC's U盘 must not see
        self.assertEqual(self.taiwan.apply('用 U 盘'), '用隨身碟')
        self.assertEqual(self.taiwan.apply(spaced('用U盘'), spaced_form=True), '用 隨 身 碟')

    def test_text_cut_into_clauses_converts_as_a_whole_does(self):
        # The cuts are after marks no key has, so a phrase never spans one: one long text, and the
        # same text converted again once its clauses are kept, give OpenCC's text.
        text = ''.join(case['text'] for case in CASES[:60])
        want = ''.join(case['taiwan'] for case in CASES[:60])
        self.assertEqual(self.taiwan.convert(text), want)
        self.taiwan.clause.cache_clear()
        self.assertEqual(self.taiwan.plain(text), want)
        self.assertEqual(self.taiwan.plain(text), want)
        self.assertGreater(self.taiwan.clause.cache_info().hits, 0)
        in_keys = {c for table in [self.taiwan.phrases] + [t for step in self.taiwan.steps for t in step]
                   for key in table.values for c in key}
        for mark in '，。？！、 ':
            self.assertNotIn(mark, in_keys)
            self.assertTrue(self.taiwan.cut.search('好' + mark + '的'), mark)

    def test_spaced_text_is_cut_only_at_a_space_after_a_closing_mark(self):
        for converter in (self.taiwan, self.hong_kong, back_converter('taiwan')):
            for text in ('好， 的', '好。 的', '好、 的', '好？ 的'):
                self.assertTrue(converter.spaced_cut.search(text), text)
            # never after a backslash, nor where spaced() might put no space back: after “ or a line break
            for text in ('好 的', '好\\ 的', 'a\\ b', '好“ 的', '好\n 的'):
                self.assertIsNone(converter.spaced_cut.search(text), text)
        # 丁肝 is D肝, and spaced() puts no space between “ and D
        for text in ('他说“丁肝', '好。丁肝', '他说\n丁肝'):
            self.assertEqual(self.taiwan.apply(spaced(text), spaced_form=True), spaced(self.taiwan.convert(text)))

    def test_its_parts_give_the_same_text_and_where_each_came_from(self):
        # What the teleprompter reads a script with: each part, and where in the text it was
        for case in CASES:
            for converter in (self.taiwan, self.hong_kong):
                parts = converter.parts(case['text'])
                self.assertEqual(''.join(out for _, _, out in parts), converter.convert(case['text']))
                self.assertEqual([p[0] for p in parts], sorted(p[0] for p in parts))
                self.assertTrue(all(0 <= a < b <= len(case['text']) for a, b, _ in parts))
        parts = self.taiwan.parts('用U盘看视频')
        self.assertIn((1, 3, '隨身碟'), parts, 'a phrase that changes length is one part')
        self.assertEqual([p for p in parts if p[0] >= 3], [(3, 4, '看'), (4, 6, '影片')])
        self.assertEqual(SAME.parts('ab'), [(0, 1, 'a'), (1, 2, 'b')])

    def test_no_value_starts_with_a_space_or_a_closing_mark(self):
        # what cutting spaced text into clauses needs (Converter.spaced_cut)
        for converter in (self.taiwan, self.hong_kong):
            for table in [converter.phrases] + [t for step in converter.steps for t in step]:
                for value in table.values.values():
                    self.assertTrue(value and not CLOSING.match(value), value)

    def test_simplified_and_every_other_language_stay_as_they_are(self):
        self.assertIs(script_converter('zh', 'simplified'), SAME)
        self.assertIs(script_converter('zh', 'anything else'), SAME)
        for language in ('ja', 'en', 'ko', 'yue', ''):
            self.assertIs(script_converter(language, 'taiwan'), SAME, language)
        japanese = '会社の発表は来週です。'
        self.assertEqual(SAME.apply(japanese), japanese)
        self.assertEqual(self.taiwan.apply('Hello there.'), 'Hello there.')
        self.assertFalse(SAME.active)
        self.assertTrue(self.taiwan.active)

    def test_the_tables_load_once_and_are_shared(self):
        self.assertIs(script_converter('zh', 'taiwan'), self.taiwan)
        self.assertIs(self.taiwan.phrases, self.hong_kong.phrases, 'both scripts cut text with the same phrases')
        self.assertIs(self.taiwan.steps[0][0], self.taiwan.phrases)
        self.assertEqual((self.taiwan.name, self.hong_kong.name), ('s2twp', 's2hkp'))

    def test_tables_that_cannot_be_read_leave_chinese_simplified(self):
        chinese_script._converter.cache_clear()
        chinese_script._table.cache_clear()
        try:
            original = chinese_script.TABLES
            chinese_script.TABLES = Path('/nowhere')
            with self.assertLogs('nowcaption.engine.chinese_script', 'WARNING'):
                self.assertIs(script_converter('zh', 'taiwan'), SAME)
        finally:
            chinese_script.TABLES = original
            chinese_script._converter.cache_clear()
            chinese_script._table.cache_clear()
        self.assertEqual(script_converter('zh', 'taiwan').apply('软件'), '軟體')


class TableTests(unittest.TestCase):
    def test_the_tables_are_opencc_s_as_the_notice_says(self):
        notice = (TABLES / 'NOTICE.txt').read_text(encoding='utf-8')
        sums = dict(reversed(line.split('  ')) for line in notice.splitlines()
                    if re.fullmatch(r'[0-9a-f]{64}  \S+', line))
        configs = list(chinese_script.CONFIGS.values()) + list(chinese_script.BACK.values())
        names = {name for config in configs for group in (config[1],) + config[2]
                 for names in (group if isinstance(group[0], tuple) else (group,)) for name in names}
        names |= set(chinese_script.NORMAL)
        self.assertEqual({f'{name}.txt' for name in names} | {'LICENSE'}, set(sums))
        self.assertEqual(set(sums) | {'NOTICE.txt'}, {p.name for p in TABLES.iterdir()})
        for name, digest in sums.items():
            self.assertEqual(hashlib.sha256((TABLES / name).read_bytes()).hexdigest(), digest, name)
        self.assertIn('Apache License', (TABLES / 'LICENSE').read_text(encoding='utf-8'))
        self.assertIn('version 1.4.2', notice)

    def test_the_one_changed_table_says_so(self):
        # Apache-2.0 asks that a changed file says it was changed: STPhrases.txt, 30 entries left out
        lines = (TABLES / 'STPhrases.txt').read_text(encoding='utf-8').splitlines()
        self.assertTrue(lines[0].startswith('# NowCaption: '), lines[0])
        self.assertIn('leaves out 30 of its 49,238 entries', lines[0])
        self.assertEqual(len(lines) - 1, 49208)
        self.assertFalse(any(line.startswith('#') for line in lines[1:]))
        self.assertIn('Changed by NowCaption: STPhrases.txt leaves out 30 of the 49,238 entries',
                      (TABLES / 'NOTICE.txt').read_text(encoding='utf-8').replace('\n', ' '))


class CaptionerTests(unittest.TestCase):
    """The Captioner writes Chinese in the characters chosen last, after the profanity filter: on
    screen, and in every line the transcript keeps."""

    def make(self, script, converter=None, profanity=None):
        self.updates = []
        return engine.Captioner(FakeRecognizer(script), FakePunct(), on_update=self.updates.append, cased=True,
                                script=converter, profanity=profanity)

    def lines(self, cap):
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_captions_and_transcript_are_in_the_characters_chosen(self):
        cap = self.make(['这个', '软件', '的', '信息', '。'], script_converter('zh', 'taiwan'))
        talk(cap, 5)
        self.assertEqual(self.lines(cap), ['這個軟體的資訊。'])
        self.assertEqual(self.updates[-1], spaced('這個軟體的資訊。'), 'the passage stays spaced')
        lines = cap.timed_lines()
        self.assertEqual([text for _, text in lines], ['這個軟體的資訊。'], 'and so do subtitles')

    def test_the_profanity_filter_finds_its_simplified_words_first(self):
        # Its lists are in Simplified: it sees the words as the model wrote them.
        cap = self.make(['这个', '软件', '很', '好'], script_converter('zh', 'taiwan'), ProfanityFilter('软件', 'hide'))
        talk(cap, 4)
        self.assertEqual(self.lines(cap), ['這個**很好'])

    def test_another_choice_shows_on_screen_at_once_and_keeps_what_was_kept(self):
        cap = self.make(['头发', '。', '头发'])
        talk(cap, 2)
        cap.finish()
        self.assertEqual(self.updates[-1], spaced('头发。'))
        cap.set_script(script_converter('zh', 'hong-kong'))
        self.assertEqual(self.updates[-1], spaced('頭髮。'))
        talk(cap, 1)
        self.assertEqual(self.lines(cap), ['头发。', '頭髮'])

    def test_simplified_changes_nothing(self):
        cap = self.make(['这个', '软件'])
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['这个软件'])


class WordListTests(unittest.TestCase):
    """The word list is typed as the captions show it: with Traditional chosen, a word heard may be typed
    in Traditional (軟體, the model's 软件) or as before in Simplified, and what it writes instead is
    shown as typed where it writes it, not converted again (台灣 stays 台灣, which Taiwan's conversion
    makes 臺灣). Only there: the same characters the model wrote itself are converted as OpenCC converts
    them, with the list or without (以后 is 以後)."""

    # Written the same in both scripts, and converted otherwise in some words: 以后 is 以後, 面包 麵包
    SHARED = ('以后', '里面', '后台', '面包', '后', '干', '台', '里')

    def make(self, words, fixes, script='taiwan'):
        self.updates = []
        cap = engine.Captioner(FakeRecognizer(words), FakePunct(), on_update=self.updates.append, cased=True,
                               fixes=WordFixes(fixes), script=script_converter('zh', script))
        talk(cap, len(words))
        self.timed = [text for _, text in cap.timed_lines()]
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_a_word_heard_is_found_whichever_way_it_was_typed(self):
        words = ['这个', '软件', '的', '信息', '。']
        self.assertEqual(self.make(words, [('資訊', '訊息')]), ['這個軟體的訊息。'], 'typed as the captions show it')
        self.assertEqual(self.make(words, [('信息', '訊息')]), ['這個軟體的訊息。'], 'typed as the model writes it')
        self.assertEqual(self.make(words, [('軟體', 'NowCaption')]), ['這個 NowCaption 的資訊。'])
        self.assertEqual(self.make(words, [('軟件', '程式')], 'hong-kong'), ['這個程式的信息。'])
        self.assertEqual(self.updates[-1], spaced('這個程式的信息。'), 'the passage on screen too')

    def test_what_to_show_instead_is_shown_as_typed(self):
        words = ['我', '在', '台湾', '工作', '。']
        self.assertEqual(self.make(words, [('台湾', '台灣')]), ['我在台灣工作。'], 'not 臺灣')
        self.assertEqual(self.updates[-1], spaced('我在台灣工作。'))
        self.assertEqual(self.make(words, [('臺灣', '台灣')]), ['我在台灣工作。'])
        self.assertEqual(self.make(words, [('台湾', '臺灣')], 'hong-kong'), ['我在臺灣工作。'], 'not 台灣')
        self.assertEqual(self.make(['卫生', '纸'], [('卫生', '衛生')], 'hong-kong'), ['衛生紙'], 'not 衞生')
        self.assertEqual(self.make(['在', '里面'], [('里面', '裏面')]), ['在裏面'], 'not 裡面')
        self.assertEqual(self.make(['在', '台湾'], []), ['在臺灣'], 'without the list, as OpenCC writes it')

    def test_shared_characters_are_kept_only_where_the_list_wrote_them(self):
        for script in ('taiwan', 'hong-kong'):
            conv = script_converter('zh', script)
            for word in self.SHARED:
                with self.subTest(script=script, word=word):
                    said = [word, '再', '说', '，', 'zz', '见', '。']  # zz: what the model mishears
                    heard = ''.join(said[:4])  # the model's own word, then the one the list writes
                    self.assertEqual(self.make(said, [('zz', word)], script),
                                     [conv.convert(heard) + word + conv.convert('见。')])
                    self.assertEqual(self.updates[-1], spaced(conv.convert(heard) + word + conv.convert('见。')))
                    self.assertEqual(self.timed, self.make(said, [('zz', word)], script), 'and subtitles')
                    alone = said[:4] + [word, '见', '。']
                    want = [conv.convert(''.join(alone))]
                    self.assertEqual(self.make(alone, [], script), want, 'no list: as OpenCC writes it')
                    self.assertEqual(self.make(alone, [('zz', word)], script), want, 'the list wrote nothing here')
                    self.assertEqual(self.make(alone, [('', word)], script), want, 'spelling changes no Chinese')
        self.assertEqual(self.make(['以候', '再', '说', '，', '以后', '见'], [('以候', '以后')]), ['以后再說，以後見'])
        self.assertEqual(self.make(['干净', '干脆'], [('', '干')]), ['乾淨乾脆'], 'not 干淨')

    def test_two_ways_to_write_what_the_model_writes_one_way(self):
        # 臺北 and 台北 are both the model's 台北: the entry keeps it as typed, though it swaps nothing
        said = ['我', '在', '台北', '，', '他', '在', '台中', '。']
        self.assertEqual(self.make(said, []), ['我在臺北，他在臺中。'])
        self.assertEqual(self.make(said, [('臺北', '台北')]), ['我在台北，他在臺中。'])
        self.assertEqual(self.updates[-1], spaced('我在台北，他在臺中。'))
        self.assertEqual(self.timed, ['我在台北，他在臺中。'])
        self.assertEqual(self.make(said, [('台北', '台北')]), ['我在台北，他在臺中。'], 'typed as the model writes it')
        self.assertEqual(self.make(said, [('台北', '臺北')], 'hong-kong'), ['我在臺北，他在台中。'])
        self.assertEqual(self.make(said, [('臺北', '台北'), ('臺中', '台中')]), ['我在台北，他在台中。'])
        self.assertEqual(self.make(said, [('', '台北')]), ['我在臺北，他在臺中。'], 'spelling only: as before')
        # inside a longer entry's writing it is kept already
        self.assertEqual(self.make(['在', '台北', '车站', '。'], [('臺北', '台北'), ('臺北車站', '台北車站')]),
                         ['在台北車站。'])
        self.assertEqual(self.make(said, [('臺北', '台北')], 'simplified'), ['我在台北，他在台中。'])

    def test_a_word_written_whole_is_kept_whole(self):
        # Converted alone, 台積 is 台積; after 完全, OpenCC's phrases would make it 臺積
        self.assertEqual(self.make(['完全', '台机', '公司'], [('台机', '台積')]), ['完全台積公司'])

    def test_what_the_script_itself_writes_is_not_simplified_only(self):
        # STCharacters gives 羣, 峯, 牀 for 群, 峰, 床, which Hong Kong (and Taiwan) write too
        for typed in ('社群', '頂峰', '起床'):
            with self.subTest(typed=typed):
                self.assertEqual(self.make(['zz'], [('zz', typed)], 'hong-kong'), [typed])
                self.assertEqual(self.make(['zz'], [('zz', typed)]), [typed])
        self.assertIn('群', chinese_script.simplified_only('simplified'))
        self.assertNotIn('群', chinese_script.simplified_only('hong-kong'))
        self.assertIn('学', chinese_script.simplified_only('hong-kong'))

    def test_what_to_show_instead_in_simplified_is_written_in_the_script_chosen(self):
        # 讯 is a character only Simplified writes: the list was written for Simplified captions
        self.assertEqual(self.make(['这个', '信息'], [('信息', '讯息')]), ['這個訊息'])

    def test_the_marks_never_show(self):
        cases = [(['看', 'U', '盘', 'zz'], [('zz', 'AI助手')]), (['zz', ' ok'], [('zz', '台北')]),
                 (['zz'], [('zz', '「台北」')]), (['我', 'zz', '。'], [('zz', '台北')])]
        for words, fixes in cases:
            with self.subTest(words=words):
                lines = self.make(words, fixes)
                for text in lines + self.timed + self.updates:
                    self.assertNotIn(KEEP_OPEN, text)
                    self.assertNotIn(KEEP_CLOSE, text)
                self.assertEqual(self.updates[-1], spaced(lines[0]))
        self.assertEqual(self.make(['看', 'U', '盘', 'zz'], [('zz', 'AI助手')]), ['看隨身碟 AI 助手'])
        self.assertEqual(self.make(['zz', ' ok'], [('zz', '台北')]), ['台北 ok'])

    def test_the_marks_go_whatever_the_script_and_a_half_alone_is_dropped(self):
        tw = script_converter('zh', 'taiwan')
        self.assertEqual(SAME.apply(f'{KEEP_OPEN} 台 北 {KEEP_CLOSE}', spaced_form=True), '台 北')
        self.assertEqual(SAME.apply(f'在{KEEP_OPEN}台北{KEEP_CLOSE}。'), '在台北。')
        self.assertEqual(tw.apply(f'在 {KEEP_OPEN} 台 北 {KEEP_CLOSE}。', spaced_form=True), '在 台 北。')
        self.assertEqual(tw.apply(f'台 {KEEP_CLOSE} 北', spaced_form=True), '臺 北')
        self.assertEqual(tw.apply(f'台{KEEP_OPEN}北'), '臺北')

    def test_the_profanity_filter_still_hides_what_the_list_wrote(self):
        cap = engine.Captioner(FakeRecognizer(['这个', 'zz', '很', '好']), FakePunct(), cased=True,
                               fixes=WordFixes([('zz', '软件')]), script=script_converter('zh', 'taiwan'),
                               profanity=ProfanityFilter('软件', 'hide'))
        talk(cap, 4)
        self.assertEqual(cap.transcript().split('] ', 1)[1], '這個**很好')

    def test_a_filtered_word_over_the_edge_of_the_list_s_writing_is_still_filtered(self):
        def lines(words, fixes):
            cap = engine.Captioner(FakeRecognizer(words), FakePunct(), cased=True, fixes=WordFixes(fixes),
                                   script=script_converter('zh', 'taiwan'), profanity=ProfanityFilter('软件', 'hide'))
            updates = []
            cap.on_update = updates.append
            talk(cap, len(words))
            return cap.transcript().split('] ', 1)[1], updates[-1]
        self.assertEqual(lines(['这个', '软', 'zz'], [('zz', '件')]), ('這個**', spaced('這個**')))
        self.assertEqual(lines(['软件', '在', 'zz'], [('zz', '台北')]), ('**在台北', spaced('**在台北')),
                         "a word filtered elsewhere: the list's writing is kept")

    def test_simplified_and_a_list_without_chinese_are_as_they_were(self):
        fixes = WordFixes([('軟體', '台灣')])
        self.assertIs(SAME.for_words(fixes), fixes)
        latin = WordFixes([('in video', 'Nvidia')])
        self.assertIs(script_converter('zh', 'taiwan').for_words(latin), latin)
        self.assertEqual(self.make(['这个', '软件'], [('軟體', 'x')], 'simplified'), ['这个软件'])

    def test_a_new_list_and_a_new_choice_take_it_up(self):
        self.updates = []
        cap = engine.Captioner(FakeRecognizer(['在', '台湾', '。', '台湾']), FakePunct(), on_update=self.updates.append,
                               cased=True)
        cap.set_fixes(WordFixes([('台湾', '台灣')]))
        cap.set_script(script_converter('zh', 'taiwan'))
        talk(cap, 3)
        self.assertEqual(cap.transcript().splitlines()[0].split('] ', 1)[1], '在台灣。')
        cap.set_script(SAME)  # what was heard with the marks loses them, and keeps the list's writing
        self.assertEqual(self.updates[-1], spaced('在台灣。'))
        talk(cap, 1)
        self.assertEqual(self.updates[-1], spaced('在台灣。台灣'), 'the list as on main: no conversion')
        self.assertIs(cap.heard_fixes, cap.fixes)

    def test_another_language_reads_the_lines_without_the_marks(self):
        cap = engine.Captioner(FakeRecognizer(['zz']), FakePunct(), cased=True, fixes=WordFixes([('zz', '台北')]),
                               script=script_converter('zh', 'taiwan'))
        talk(cap, 1)
        self.assertIn(KEEP_OPEN, cap.recent[-1][2])
        other = engine.Captioner(FakeRecognizer([]), FakePunct())
        other.continue_from(cap, same_models=False)
        self.assertFalse(any(KEEP_OPEN in raw or KEEP_CLOSE in raw for _, _, raw in other.recent))


class FollowerTests(unittest.TestCase):
    """The teleprompter hears Chinese in the captions' characters, and reads the script in them too: a
    script written in Simplified, or in Traditional, follows while Traditional is chosen."""

    SCRIPT = '这个软件的信息对我们来说很重要。网络视频让头发问题变得简单，鼠标和键盘都坏了。'

    def read(self, script, convert):
        """The script read aloud a character at a time, heard in Taiwan's characters; the follower
        and how far behind or ahead of the reader it was, on average."""
        follower, heard, away = ScriptFollower(script, convert), '', []
        for i, c in enumerate(self.SCRIPT):
            heard += c
            follower.hear(self.taiwan.apply(spaced(heard), spaced_form=True))
            away.append(abs(follower.place - i))
        return follower, sum(away) / len(away)

    def setUp(self):
        self.taiwan = script_converter('zh', 'taiwan')

    def test_a_simplified_script_follows_what_is_heard_in_traditional(self):
        follower, away = self.read(self.SCRIPT, self.taiwan)
        self.assertEqual(follower.place, len(follower) - 1)
        self.assertLess(away, 1.5)
        start, end = follower.spans[follower.place]
        self.assertEqual(self.SCRIPT[start:end], '了。', 'its places are the script\'s own')
        start, end = follower.spans[follower.at_offset(self.SCRIPT.index('头'))]
        self.assertEqual(self.SCRIPT[start:end], '头', '头, not 頭')
        stuck, _ = self.read(self.SCRIPT, None)  # as it was: the script read in Simplified
        self.assertLess(stuck.place, len(follower) / 2, 'without it, it stops halfway')

    def test_a_traditional_script_follows_too(self):
        follower, away = self.read(self.taiwan.apply(self.SCRIPT), self.taiwan)
        self.assertEqual(follower.place, len(follower) - 1)
        self.assertLess(away, 1.5)

    def test_a_phrase_of_another_length_keeps_its_place_in_the_script(self):
        follower = ScriptFollower('用U盘看视频', self.taiwan)
        self.assertEqual(follower.spans[:4], [(0, 1), (1, 3), (1, 3), (1, 3)], '隨身碟 is where U盘 is')
        self.assertEqual(len(follower), 7)  # 用 隨 身 碟 看 影 片
        self.assertEqual(follower.at_offset(2), 1)
        self.assertEqual(ScriptFollower('用U盘', None).spans, ScriptFollower('用U盘', SAME).spans)


def fake_pack(language):
    return engine.Pack(f'nowcaption-{language}-v1', language, language, 1, Path('/nowhere'), (),
                       writes='capitals, punctuation and digits')


class WorkerTests(unittest.TestCase):
    def start(self, pack, script):
        events = Events()
        worker = engine.RecognitionWorker(events, load=lambda: (FakeRecognizer(script), None), pack=pack)
        worker.start()
        self.addCleanup(lambda: (worker.stop(), worker.join(3)))
        events.wait('ready')
        worker.set_source(1)
        return worker, events

    def test_chinese_is_written_as_chosen_from_then_on(self):
        worker, events = self.start(fake_pack('zh'), ['软件 '] * 20)
        worker.feed(1, SPEECH)
        events.wait('caption', lambda v: '软' in v[1])
        worker.set_chinese_script('taiwan')
        events.wait('caption', lambda v: '軟' in v[1])
        self.assertIs(worker.captioner.script, script_converter('zh', 'taiwan'))
        worker.set_language(fake_pack('ja'))  # the next model's captioner: Japanese is never converted
        events.wait('language')
        self.assertIs(worker.captioner.script, SAME)
        worker.set_language(fake_pack('zh'))
        events.wait('language')
        self.assertIs(worker.captioner.script, script_converter('zh', 'taiwan'))


class FileTests(unittest.TestCase):
    def test_subtitles_from_a_file_are_in_the_characters_chosen(self):
        class Audio:
            duration = 1.0

            def __iter__(self):
                yield b'\xe8\x03' * 16000  # a second of sound

            def close(self):
                pass
        events = []
        transcriber = engine.FileTranscriber(Audio(), lambda kind, value: events.append((kind, value)),
                                             pack=NS(language='zh', cased=True), chinese_script='hong-kong',
                                             load=lambda: (FakeRecognizer(['软件', '。']), None))
        transcriber.run()
        kind, lines = events[-1]
        self.assertEqual((kind, [text for _, text in lines]), ('done', ['軟件。']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
