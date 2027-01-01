#!/usr/bin/env python3
"""Saving captions as subtitles (engine/subtitles.py): the cues' timing (from when each line was
spoken, ends at the next one, 1 to 7 s, never over each other), splitting (2 rows of 42 columns,
Chinese 16 characters with no spaces added, breaks after marks), and the SubRip and WebVTT text,
the same as NowCaption Web's (its test/subtitles.mjs, whose cases WebRuleTests and FileTests
repeat). Then where the times come from: an earlier session's history file, to the second
(KeptLinesTests), and this session's lines, to the millisecond (SessionTimesTests). No models,
GTK or audio.

Every class comes from the subtitles feature (2026-12-12), but TwoAppsTests from two apps' lanes.
"""
import calendar
import html
import math
import random
import re
import time
import unittest
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import subtitles as S
from nowcaption.words import tagged
from support.fakes import SILENCE, SPEECH, Events, FakeRecognizer

T = float(calendar.timegm((2026, 12, 11, 14, 3, 21)))  # when captions started (seconds)
CJK = re.compile('[぀-ヿ㐀-䶿一-鿿豈-﫿]')
CLOSING = re.compile('[.,!?;:%)\\]}…’”»、。，．！？：；）］｝〉》」』】〕〗〙〛〞〟]')


def words_of(text):
    return ' '.join(text.split())


def no_space(text):
    return re.sub(r'\s+', '', text)


def spans(cues):
    return [[c.start, c.end] for c in cues]


class SubtitleTestCase(unittest.TestCase):
    def assert_well_formed(self, what, cues):
        """Every cue in order, apart, 1 to 7 s, at most 2 rows that fit (or one word too wide for a row)."""
        before = -1
        for i, c in enumerate(cues):
            self.assertGreaterEqual(c.start, before, f'{what}: cue {i} starts after the one before')
            self.assertTrue(1000 <= c.end - c.start <= 7000, f'{what}: cue {i} is {c.end - c.start} ms')
            self.assertIn(len(c.rows), (1, 2), f'{what}: cue {i}')
            cols = 32 if any(CJK.search(r) for r in c.rows) else 42
            for r in c.rows:
                self.assertTrue(S.width(r) <= cols or (not re.search(r'\s', r) and not CJK.search(r)),
                                f'{what}: cue {i} row is {S.width(r)} wide: {r}')
                self.assertTrue(r and r == r.strip(), f'{what}: cue {i} row {r!r}')
                self.assertIsNone(CLOSING.match(r), f'{what}: cue {i} row starts with a closing mark: {r}')
            before = c.end


class WebRuleTests(SubtitleTestCase):
    """The web's cases, in seconds where it has milliseconds."""

    def test_nothing_to_show(self):
        self.assertEqual(S.cues([]), [])
        self.assertEqual(S.cues(None), [])
        self.assertEqual(S.cues([(T, ''), (T + 0.005, '   '), (math.nan, 'x'), (None, 'y')]), [])
        self.assertEqual(S.srt([]), '')
        self.assertEqual(S.vtt([]), 'WEBVTT\n\n')

    def test_one_line_from_when_it_was_spoken_for_as_long_as_it_takes_to_read(self):
        self.assertEqual(S.cues([(T + 2, 'Hello there.')], origin=T), [S.Cue(2000, 3800, ['Hello there.'])])
        c = S.cues([(T + 2, 'Hi.')], origin=T)[0]
        self.assertEqual(c.end - c.start, 1200, 'a short line: at least 1 s')
        self.assertEqual(S.cues([(T + 2, 'Hello there.')])[0].start, 0, "no origin: the first line's time")

    def test_each_ends_when_the_next_starts_7_s_at_most(self):
        c = S.cues([(T + 1, 'One.'), (T + 4, 'Two.'), (T + 20, 'Three.')], origin=T)
        self.assertEqual(spans(c), [[1000, 4000], [4000, 11000], [20000, 21400]])

    def test_at_least_1_s_the_next_waits_then_catches_up(self):
        c = S.cues([(T + 1, 'One.'), (T + 1.3, 'Two.'), (T + 1.4, 'Three.'), (T + 9, 'Four.')], origin=T)
        self.assertEqual(spans(c), [[1000, 2000], [2000, 3000], [3000, 9000], [9000, 10333]])

    def test_lines_in_time_order_and_the_same_time_in_the_order_they_came(self):
        c = S.cues([(T + 5, 'Third.'), (T + 1, 'First.'), (T + 3, 'Second.')], origin=T)
        self.assertEqual([x.rows[0] for x in c], ['First.', 'Second.', 'Third.'])
        c = S.cues([(T + 3, 'A.'), (T + 3, 'B.'), (T + 3, 'C.')], origin=T)
        self.assertEqual([(x.rows[0], x.start, x.end) for x in c],
                         [('A.', 3000, 4000), ('B.', 4000, 5000), ('C.', 5000, 6133)])

    def test_a_line_from_before_the_start_is_at_0(self):
        c = S.cues([(T - 4, 'Before.'), (T + 0.5, 'After.')], origin=T)
        self.assertEqual(spans(c), [[0, 1000], [1000, 2400]])

    def test_lead_starts_cues_earlier_by_the_time_words_take_to_show(self):
        self.assertEqual(S.cues([(T + 3, 'Lead.')], origin=T, lead=0.4)[0].start, 2600)

    def test_spaces_are_squeezed(self):
        self.assertEqual(S.cues([(T + 3, '  spaced \n  out   text ')], origin=T)[0].rows, ['spaced out text'])

    def test_a_long_english_line_is_cut_into_cues_at_the_pace_it_was_spoken(self):
        council = ('Good evening, everyone, and welcome to the full council meeting. Before we begin, may I remind '
                   'members that this meeting is being recorded and broadcast.')
        c = S.cues([(T + 1.2, council), (T + 11.8, 'Thank you.')], origin=T)
        self.assert_well_formed('council', c)
        self.assertEqual(len(c), 3, 'a long line: 2 cues, then the next line')
        self.assertEqual(words_of(' '.join(' '.join(x.rows) for x in c[:2])), council, 'every word kept, in order')
        self.assertEqual(c[0].start, 1200)
        self.assertTrue(1200 + 3000 < c[1].start < 11800, c[1].start)
        self.assertEqual(c[2].start, 11800, 'the next line where it was spoken')

    def test_cues_and_rows_break_after_a_sentence_then_a_comma(self):
        c = S.cues([(T, 'This is the first sentence of the line. And this is the second one, which goes on for a '
                        'while longer.')], origin=T)
        self.assertEqual([x.rows for x in c], [['This is the first sentence of the line.'],
                                               ['And this is the second one,', 'which goes on for a while longer.']])
        self.assertEqual(S.split('Short and sweet.'), [(['Short and sweet.'], 16)])
        self.assertEqual(S.split('We will now hear from the leader, and then the questions will follow.')[0][0],
                         ['We will now hear from the leader,', 'and then the questions will follow.'])

    def test_persian_cues_and_rows_break_after_its_question_mark_then_its_comma(self):
        first = 'امروز هوا خیلی خوب است و ما به پارک رفتیم؟'
        second = 'بعد از آن به خانه برگشتیم، و تا شب با هم فیلم دیدیم و غذا خوردیم.'
        c = S.cues([(T, f'{first} {second}')], origin=T)
        self.assertEqual(c[0].rows, [first])
        self.assertEqual(c[1].rows[0], 'بعد از آن به خانه برگشتیم،')

    def test_hindi_cues_and_rows_break_after_its_danda_then_its_comma(self):
        first = 'आज मौसम बहुत अच्छा है और हम पार्क गए।'
        second = 'उसके बाद हम घर लौटे, और रात तक साथ में फ़िल्म देखी।'
        c = S.cues([(T, f'{first} {second}')], origin=T)
        self.assertEqual(c[0].rows, [first])
        self.assertEqual(c[1].rows[0], 'उसके बाद हम घर लौटे,')

    def test_a_word_wider_than_a_row_has_one_to_itself(self):
        url = 'See https://example.com/a/very/long/path/that/goes/on/and/on/for/ever for the details.'
        c = S.cues([(T, url)], origin=T)
        self.assert_well_formed('a word wider than a row', c)
        self.assertTrue(any('https://example.com/a/very/long/path/that/goes/on/and/on/for/ever' in x.rows for x in c))
        self.assertEqual(words_of(' '.join(' '.join(x.rows) for x in c)), url)

    def test_french_marks_with_a_space_before_them_stay_with_their_word(self):
        c = S.cues([(T, 'Il a dit : « Bonjour ! » et puis il est parti sans rien dire à personne, vraiment rien du '
                        'tout, et nous avons attendu.')], origin=T)
        self.assert_well_formed('French', c)
        self.assertTrue(all(not r.endswith('«') for x in c for r in x.rows))

    def test_chinese_by_characters_without_spaces_breaking_after_marks(self):
        zh = ('我们今天讨论的是城市的交通问题，特别是公共汽车的路线和时间表。很多市民反映，早上的车太少了，'
              '等车的时间太长。我们希望大家都能发表意见。')
        c = S.cues([(T + 1, zh), (T + 30, '谢谢大家。')], origin=T)
        self.assert_well_formed('Chinese', c)
        rows = [r for x in c for r in x.rows]
        self.assertTrue(all(len(r) <= 16 for r in rows), 'rows of 16 characters at most')
        self.assertTrue(all(not re.search(r'\s', r) for r in rows), 'no spaces added')
        self.assertEqual(''.join(''.join(x.rows) for x in c[:-1]), zh, 'every character kept, in order')
        self.assertTrue(all(re.search('[，。]$', x.rows[-1]) for x in c[:-1]), [x.rows for x in c])
        self.assertTrue(c[1].start > 1000 and c[-2].start < 30000, "the line's later cues at the pace it was spoken")

    def test_chinese_with_english_words_keeps_their_spaces(self):
        mixed = '我们在 YouTube 上看了这个视频，然后在会议上讨论了很久，最后大家都同意了这个「新的计划」。'
        c = S.cues([(T, mixed)], origin=T)
        self.assert_well_formed('Chinese with English words', c)
        self.assertEqual(no_space(''.join(''.join(x.rows) for x in c)), no_space(mixed))
        self.assertTrue(any(' YouTube ' in r for x in c for r in x.rows))
        self.assertTrue(all(not r.endswith('「') for x in c for r in x.rows), '「 stays with the word after it')

    def test_japanese_has_its_own_pace_and_no_spaces(self):
        # 1.2.19: Japanese says more characters a second than Chinese, so its cues keep up
        ja = ('今日は10月1日です。Tシャツを買いに行って、それからYouTubeの動画を見ました。とても面白かったので、'
              '友達にも教えてあげようと思います。皆さんもぜひ見てください。')
        c = S.cues([(T + 1, ja), (T + 60, 'ありがとうございました。')], origin=T)
        self.assert_well_formed('Japanese', c)
        rows = [r for x in c for r in x.rows]
        self.assertTrue(all(not re.search(r'\s', r) for r in rows), 'no spaces added')
        self.assertEqual(''.join(''.join(x.rows) for x in c[:-1]), ja, 'every character kept, in order')
        total = sum(S.width(r) for x in c[:-1] for r in x.rows)
        self.assertLess(c[-2].start, 1000 + 1000 * total / S.JAPANESE.speak + 1,
                        "the line's later cues at Japanese's pace")
        self.assertGreater(S.JAPANESE.speak, S.CHINESE.speak)

    def test_many_random_lines_are_always_well_formed_and_nothing_is_lost(self):
        rng = random.Random(7)
        en = ('the council meeting will now begin, and members of the public are welcome. we thank everyone for '
              'coming tonight! item four: the budget; questions? Sunderland 2026 https://example.org/agenda —')
        en = en.split(' ')
        zh = '我们今天讨论的是城市的交通问题，特别是公共汽车的路线和时间表。很多市民反映「早上的车太少了」！为什么？'
        for run in range(40):
            lines, when = [], T + rng.random() * 5
            for _ in range(30):
                if rng.random() < 0.3:
                    a = int(rng.random() * len(zh))
                    text = zh[a:a + 1 + int(rng.random() * 90)].lstrip('，。！？」') or '好'  # starts with a word
                else:
                    a = int(rng.random() * len(en))
                    text = ' '.join(en[(a + i) % len(en)] for i in range(1 + int(rng.random() * 30)))
                lines.append((when, text))
                when += (-2 * rng.random() if rng.random() < 0.1 else 30 * rng.random() if rng.random() < 0.2
                         else 9 * rng.random())  # sometimes back in time
            cues = S.cues(lines, origin=T)
            self.assert_well_formed(f'random run {run}', cues)
            in_order = [text for _, _, text in sorted((t, i, text) for i, (t, text) in enumerate(lines))]
            self.assertEqual(no_space(''.join(''.join(x.rows) for x in cues)), no_space(''.join(in_order)),
                             f'random run {run}: nothing lost')

    def test_a_long_session_takes_seconds_not_minutes(self):
        council = ('Good evening, everyone, and welcome to the full council meeting. Before we begin, may I remind '
                   'members that this meeting is being recorded and broadcast.')
        zh = ('我们今天讨论的是城市的交通问题，特别是公共汽车的路线和时间表。很多市民反映，早上的车太少了，'
              '等车的时间太长。我们希望大家都能发表意见。')
        lines = [(T + i * 4, zh if i % 2 else council) for i in range(3000)]  # 3 hours of the longest lines
        started = time.perf_counter()
        cues = S.cues(lines, origin=T)
        seconds = time.perf_counter() - started
        self.assertLess(seconds, 20, f'{len(cues)} cues in {seconds:.1f} s')  # about 2 s on a desktop PC


class FileTests(SubtitleTestCase):
    TWO = [S.Cue(1200, 4000, ['Good evening, everyone.']),
           S.Cue(4000, 7500, ['Item one: the budget,', 'a <b> & c --> d'])]

    def test_times(self):
        self.assertEqual(S.timestamp(3723004, ','), '01:02:03,004')
        self.assertEqual(S.timestamp(0, '.'), '00:00:00.000')
        self.assertEqual(S.timestamp(1999.6, '.'), '00:00:02.000', 'rounded')
        self.assertEqual(S.timestamp(360000000, ','), '100:00:00,000', '100 hours')

    def test_subrip(self):
        self.assertEqual(S.srt(self.TWO),
                         '1\r\n00:00:01,200 --> 00:00:04,000\r\nGood evening, everyone.\r\n\r\n'
                         '2\r\n00:00:04,000 --> 00:00:07,500\r\nItem one: the budget,\r\na <b> & c → d\r\n')

    def test_webvtt(self):
        self.assertEqual(S.vtt(self.TWO, 'NowCaption Web. Times count from 2026-12-11 14:03:21.'),
                         'WEBVTT\n\nNOTE NowCaption Web. Times count from 2026-12-11 14:03:21.\n\n'
                         '1\n00:00:01.200 --> 00:00:04.000\nGood evening, everyone.\n\n'
                         '2\n00:00:04.000 --> 00:00:07.500\nItem one: the budget,\na &lt;b&gt; &amp; c --&gt; d\n')
        self.assertEqual(S.vtt([], 'a -->\n\nb'), 'WEBVTT\n\nNOTE a → b\n\n',
                         'a note cannot hold "-->" or a blank line')

    def test_a_subrip_file_starts_with_a_byte_order_mark_and_its_cues_half_a_second_early(self):
        text = engine.subtitle_file('srt', [(T + 2, 'Hello there.'), (T + 5, 'How are you?')], T)
        self.assertEqual(text, '\ufeff1\r\n00:00:01,500 --> 00:00:04,500\r\nHello there.\r\n\r\n'
                               '2\r\n00:00:04,500 --> 00:00:06,300\r\nHow are you?\r\n')

    def test_a_webvtt_file_says_what_its_times_count_from(self):
        note = engine.times_note(T)
        self.assertEqual(note, time.strftime('NowCaption. Times count from %Y-%m-%d %H:%M:%S, when this session '
                                             'started.', time.localtime(T)))
        self.assertIn('when this session was cleared.', engine.times_note(T, cleared=True))
        text = engine.subtitle_file('vtt', [(T + 2, 'Hello there.')], T, note)
        self.assertEqual(text, f'WEBVTT\n\nNOTE {note}\n\n1\n00:00:01.500 --> 00:00:03.300\nHello there.\n')

    def test_an_empty_transcript_gives_no_file(self):
        self.assertEqual(engine.subtitle_file('srt', [], T), '')
        self.assertEqual(engine.subtitle_file('vtt', [(T, '  ')], T, 'a note'), '')


def local(day, clock):
    """Seconds since the epoch at this local time (day: (year, month, day); clock: 'HH:MM:SS')."""
    hour, minute, second = map(int, clock.split(':'))
    return time.mktime((*day, hour, minute, second, 0, 0, -1))


class TwoAppsTests(SubtitleTestCase):
    """Two apps captioned at once: whose words each cue has, a long line's later cues included."""

    NAMES = {'Discord', 'Firefox'}
    LONG = ('So the plan is that we meet at the old mill at seven, and then we all walk over the bridge '
            'together, unless it rains, in which case we wait for the bus and go there tomorrow instead.')

    def test_every_cue_of_a_long_line_has_the_name(self):
        lines = [(T + 1, f'Discord: {self.LONG}'), (T + 30, 'Firefox: Go.')]
        cues = S.cues(lines, origin=T, names=self.NAMES)
        self.assert_well_formed('two apps', cues)
        self.assertGreater(len(cues), 2)
        self.assertEqual([c.name for c in cues], ['Discord'] * (len(cues) - 1) + ['Firefox'])
        self.assertEqual(words_of(' '.join(row for c in cues[:-1] for row in c.rows)), self.LONG)

    def test_subrip_has_it_in_front_of_each_with_room_for_it_in_the_row(self):
        text = S.subtitle_file('srt', [(T + 1, f'Discord: {self.LONG}'), (T + 30, 'Firefox: Go.')], T, names=self.NAMES)
        cues = [cue.split('\r\n')[2:] for cue in text.strip().split('\r\n\r\n')]
        self.assertTrue(all(rows[0].startswith('Discord: ') for rows in cues[:-1]), cues)
        self.assertEqual(cues[-1], ['Firefox: Go.'])
        for rows in cues:
            self.assertLessEqual(len(rows), 2)
            self.assertTrue(all(len(row) <= 42 for row in rows), rows)
        self.assertEqual(' '.join(' '.join(rows).removeprefix('Discord: ') for rows in cues[:-1]), self.LONG)

    def shown(self, text):
        """A WebVTT file's cues, each as its rows on screen: no player shows a tag, nor whose voice it is."""
        cues = [cue.split('\n', 2)[2] for cue in text.strip().split('\n\n')[1:]]
        return [html.unescape(re.sub('<[^>]*>', '', cue)).split('\n') for cue in cues]

    def test_webvtt_shows_the_name_in_front_of_each_and_has_it_as_the_voice(self):
        lines = [(T + 1, f'Discord: {self.LONG}'), (T + 30, 'Firefox: Go.')]
        text = S.subtitle_file('vtt', lines, T, names=self.NAMES)
        cues = self.shown(text)
        self.assertGreater(len(cues), 2)
        self.assertTrue(all(rows[0].startswith('Discord: ') for rows in cues[:-1]), cues)
        self.assertEqual(cues[-1], ['Firefox: Go.'])
        for rows in cues:
            self.assertLessEqual(len(rows), 2)
            self.assertTrue(all(len(row) <= 42 for row in rows), rows)  # with the name in it
        self.assertEqual(len(re.findall(r'^<v Discord>Discord: [^<>]+</v>$', text, re.M)), len(cues) - 1)
        self.assertIn('\n<v Firefox>Firefox: Go.</v>\n', text)

    def test_both_files_have_the_times_of_the_words(self):
        words = 'one two three. ' * 12
        lines = [(T + 1, f'Discord: {words}'), (T + 40, 'Firefox: Go.')]
        srt, vtt = (re.findall(r'(\S+) --> (\S+)', S.subtitle_file(kind, lines, T, names=self.NAMES).replace(',', '.'))
                    for kind in ('srt', 'vtt'))
        self.assertEqual(srt, vtt)
        named = [c.start for c in S.cues(lines, origin=T, names=self.NAMES)]
        plain = [c.start for c in S.cues([(T + 1, words), (T + 40, 'Go.')], origin=T)]
        self.assertEqual(len(named), len(plain))
        for a, b in zip(named, plain):  # a name takes time to read, but none to say
            self.assertLess(abs(a - b), 1500)
        self.assertEqual((named[0], named[-1]), (1000, 40000))

    def test_marks_right_to_left_and_a_long_name(self):
        name = 'R&D <Voice> --> chat'
        lines = [(T + 1, f'{name}: a < b'), (T + 5, tagged('Discord', 'שלום לכולם'))]
        names = {name, 'Discord'}
        text = S.subtitle_file('vtt', lines, T, names=names)
        escaped = 'R&amp;D &lt;Voice&gt; --&gt; chat'
        self.assertIn(f'\n<v {escaped}>{escaped}: a &lt; b</v>\n', text)
        self.assertIn('\n<v Discord>\u200fDiscord: שלום לכולם</v>\n', text)
        self.assertEqual(self.shown(text), [[f'{name}: a < b'], ['\u200fDiscord: שלום לכולם']])
        text = S.subtitle_file('srt', lines, T, names=names)
        self.assertIn('\r\nR&D <Voice> → chat: a < b\r\n', text)
        self.assertIn('\r\n\u200fDiscord: שלום לכולם\r\n', text)
        wide = 'An extraordinarily long name for an app, wider than a row'
        cues = S.cues([(T, f'{wide}: {self.LONG}')], origin=T, names={wide})
        self.assertEqual({c.name for c in cues}, {wide})
        self.assertEqual(words_of(' '.join(row for c in cues for row in c.rows)), self.LONG)

    def test_names_change_nothing_for_other_lines(self):
        lines = [(T + 1, 'Note: hang on.'), (T + 4, self.LONG), (T + 30, 'He said Discord: no.')]
        for kind in ('srt', 'vtt'):
            self.assertEqual(S.subtitle_file(kind, lines, T, names=self.NAMES), S.subtitle_file(kind, lines, T))


class KeptLinesTests(unittest.TestCase):
    """An earlier session's times come from its history file's '[HH:MM:SS] ' stamps."""

    DAY = (2026, 10, 23)

    def test_each_line_is_put_in_the_middle_of_its_second_on_the_sessions_day(self):
        started = local(self.DAY, '14:05:12')
        lines = engine.kept_lines('[14:05:20] Hello there.\n[14:05:25] 我们看 YouTube 视频。\n', started)
        self.assertEqual(lines, [(local(self.DAY, '14:05:20') + 0.5, 'Hello there.'),
                                 (local(self.DAY, '14:05:25') + 0.5, '我们看 YouTube 视频。')])

    def test_a_session_that_ran_past_midnight_goes_on_to_the_next_day(self):
        started = local(self.DAY, '23:58:00')
        text = '[23:59:58] Nearly midnight.\n[00:00:03] The next day.\n[00:00:01] The clock went back.\n'
        lines = engine.kept_lines(text, started)
        self.assertEqual([when for when, _ in lines], [local(self.DAY, '23:59:58') + 0.5,
                                                       local((2026, 10, 24), '00:00:03') + 0.5,
                                                       local((2026, 10, 24), '00:00:01') + 0.5])
        first = engine.kept_lines('[00:01:00] Just after midnight.\n', local(self.DAY, '23:59:00'))
        self.assertEqual(first, [(local((2026, 10, 24), '00:01:00') + 0.5, 'Just after midnight.')])

    def test_a_line_without_a_time_takes_the_time_of_the_line_before_it(self):
        started = local(self.DAY, '14:05:12')
        lines = engine.kept_lines('Edited in by hand.\n\n[14:05:20] Hello.\nAnd more.\n', started)
        self.assertEqual(lines, [(started, 'Edited in by hand.'), (local(self.DAY, '14:05:20') + 0.5, 'Hello.'),
                                 (local(self.DAY, '14:05:20') + 0.5, 'And more.')])

    def test_an_old_history_file_saves_as_subtitles_timed_from_its_start(self):
        started = local(self.DAY, '14:05:12')
        text = engine.subtitle_file('srt', engine.kept_lines('[14:05:20] Hello there.\n', started), started)
        self.assertEqual(text, '\ufeff1\r\n00:00:08,000 --> 00:00:09,800\r\nHello there.\r\n')

    def test_an_empty_file_has_no_lines(self):
        self.assertEqual(engine.kept_lines('', T), [])


class SessionTimesTests(unittest.TestCase):
    """This session's lines keep their times to the millisecond, from the store to the worker."""

    def test_the_captioner_gives_every_line_with_its_exact_time_as_the_transcript_has_it(self):
        clock = [T + 0.123]

        def now():
            clock[0] += 0.25
            return clock[0]
        cap = engine.Captioner(FakeRecognizer([f'word{i} ' for i in range(12)]))
        with patch.object(engine.captioner.time, 'time', now):
            for _ in range(5):  # five lines: the oldest go to the store, the newest are still live
                cap.feed(SPEECH)
                cap.feed(SPEECH)
                for _ in range(9):
                    cap.feed(SILENCE)
            cap.feed(SPEECH)  # words still being spoken
            timed = cap.timed_lines()
            text = cap.transcript()
        live = [when for when, _, _ in cap.recent[cap.settled - cap.first:]]
        self.assertEqual(len(cap.store.times), 3, 'the oldest lines are in the store')
        self.assertEqual([when for when, _ in timed], list(cap.store.times) + live + [cap.partial_since],
                         'the times each line was given, not their seconds')
        self.assertEqual(len({when for when, _ in timed}), 6, 'each its own time')
        self.assertEqual([engine.stamp(when) + words for when, words in timed], text.splitlines())

    def test_the_worker_answers_a_timed_snapshot_with_the_lines_and_their_times(self):
        events = Events()
        worker = engine.RecognitionWorker(events, load=lambda: (FakeRecognizer(['hello ', 'there ']), None))
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(worker.stop)
        events.wait('ready')
        worker.set_source(1)
        before = time.time()
        worker.feed(1, SPEECH)
        worker.feed(1, SPEECH)
        events.wait('caption', lambda v: v[1] == 'Hello there')
        got = []
        worker.snapshot(got.append, timed=True)
        fn, lines = events.wait('snapshot')
        fn(lines)
        [(when, words)] = got[0]
        self.assertEqual(words, 'Hello there')
        self.assertTrue(before <= when <= time.time())


if __name__ == '__main__':
    unittest.main(verbosity=2)
