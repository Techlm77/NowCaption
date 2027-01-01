"""The About window. Its Legal page credits everything NowCaption contains: who made it, its licence and
where it comes from, in short entries with links. The full licence texts are in MODEL-LICENSES.md and
THIRD-PARTY-NOTICES.txt, which every package installs. Something new in the packages needs an entry here
and in those files; tests/ui/test_about.py compares the three."""
from __future__ import annotations

from collections.abc import Iterable

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from .. import __version__, engine
from ..settings import APP_ID

HOME = 'https://github.com/Techlm77/NowCaption'
APACHE = ('Apache 2.0', 'https://www.apache.org/licenses/LICENSE-2.0')
BSD = ('BSD', 'https://opensource.org/license/bsd-3-clause')
CC_BY = ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/')
LGPL = ('LGPL 2.1', 'https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html')
MIT = ('MIT', 'https://opensource.org/license/mit')
MPL = ('MPL 2.0', 'https://www.mozilla.org/MPL/2.0/')
OFL = ('SIL Open Font Licence 1.1', 'https://openfontlicense.org')
PSF = ('PSF', 'https://docs.python.org/3/license.html')

NVIDIA_MODEL = 'stt_en_fastconformer_hybrid_large_streaming_multi'
NVIDIA_PAGE = f'https://huggingface.co/nvidia/{NVIDIA_MODEL}'

# (title, who made it, links, what NowCaption changed or uses it for)
MODELS = (
    ('English speech model', "NowCaption, based on NVIDIA's FastConformer",
     (CC_BY, ("NVIDIA's model", NVIDIA_PAGE), ('Details', f'{HOME}/blob/main/MODEL-CARD-v4.md')),
     "Trained further by NowCaption on CC BY and CC0 English speech, with transcripts by NVIDIA's Parakeet TDT "
     '0.6B v2 (CC BY 4.0). Converted to ONNX and made smaller (int8).'),
    ('Punctuation model', 'Edge-Punct-Casing by frankyoujian',
     (APACHE, ('Website', 'https://github.com/frankyoujian/Edge-Punct-Casing')), ''),
)
SOUNDS = (  # only with the sound model, which labels sounds such as [Laughter]
    ('Sound model', 'CED-Tiny by Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang and Yujun Wang (Xiaomi)',
     (APACHE, ('Website', 'https://huggingface.co/mispeech/ced-tiny')),
     "Trained by its authors on Google's AudioSet. Converted to ONNX and made smaller (int8) by NowCaption."),
)
DATA = (
    ('Fonts for Chinese and Japanese', 'NowCaption Sans SC and NowCaption Sans JP, from Noto Sans SC and Noto Sans JP\n'
     "© 2014–2021 Adobe, with Reserved Font Name 'Source'",
     (OFL, ('Website', 'https://fonts.google.com/noto')),
     'Cut down by NowCaption to the characters captions need.'),
    ('Font for Hindi', 'NowCaption Sans Devanagari, from Noto Sans Devanagari\n'
     '© 2022 The Noto Project Authors',
     (OFL, ('Website', 'https://fonts.google.com/noto')),
     'Cut down by NowCaption to the Devanagari captions need.'),
    ('Font for Traditional Chinese', 'NowCaption Sans TC, from Noto Sans TC\n'
     "© 2014–2021 Adobe, with Reserved Font Name 'Source'",
     (OFL, ('Website', 'https://fonts.google.com/noto')),
     'Cut down by NowCaption to the characters captions need.'),
    ('Traditional Chinese', 'Open Chinese Convert (OpenCC) by Carbo Kuo and contributors',
     (APACHE, ('Website', 'https://github.com/BYVoid/OpenCC')),
     "Its tables for Taiwan's and Hong Kong's characters and words, but for 30 phrases left out."),
    ('Profanity filter', 'List of Dirty, Naughty, Obscene, and Otherwise Bad Words by Shutterstock',
     (CC_BY, ('Website', 'https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words')), ''),
)
# (title, ((library, who made it, licence, its website), ...))
LIBRARIES = (
    ('Speech engine', (
        ('sherpa-onnx', 'k2-fsa, Xiaomi', APACHE, 'https://github.com/k2-fsa/sherpa-onnx'),
        ('ONNX Runtime', 'Microsoft', MIT, 'https://github.com/microsoft/onnxruntime'),
    )),
    ('Inside the speech engine', (
        ('ALSA library', 'ALSA project', LGPL, 'https://www.alsa-project.org'),
        ('Darts-clone', 'Susumu Yata', BSD, 'https://github.com/s-yata/darts-clone'),
        ('Eigen', 'Eigen authors', MPL, 'https://eigen.tuxfamily.org'),
        ('fastcluster', 'D. Müllner, C. Dalitz', BSD, 'https://github.com/csukuangfj/hclust-cpp'),
        ('JSON for Modern C++', 'Niels Lohmann', MIT, 'https://github.com/nlohmann/json'),
        ('kaldi-decoder', 'k2-fsa', APACHE, 'https://github.com/k2-fsa/kaldi-decoder'),
        ('kaldi-native-fbank', 'Fangjun Kuang', APACHE, 'https://github.com/csukuangfj/kaldi-native-fbank'),
        ('kaldifst', 'k2-fsa', APACHE, 'https://github.com/k2-fsa/kaldifst'),
        ('KISS FFT', 'Mark Borgerding', BSD, 'https://github.com/mborgerding/kissfft'),
        ('OpenFst', 'Google', APACHE, 'https://www.openfst.org'),
        ('pybind11', 'Wenzel Jakob', BSD, 'https://github.com/pybind/pybind11'),
        ('simple-sentencepiece', 'Wei Kang', APACHE, 'https://github.com/pkufool/simple-sentencepiece'),
        ('utf8proc', 'Julia developers', MIT, 'https://github.com/JuliaStrings/utf8proc'),
    )),
    ('App libraries', (
        ('FFmpeg', 'FFmpeg developers', LGPL, 'https://ffmpeg.org'),
        ('GStreamer', 'GStreamer developers', LGPL, 'https://gstreamer.freedesktop.org'),
        ('GTK', 'GTK team', LGPL, 'https://www.gtk.org'),
        ('gtk4-layer-shell', 'Sophie Winter', MIT, 'https://github.com/wmww/gtk4-layer-shell'),
        ('libadwaita', 'GNOME project', LGPL, 'https://gnome.pages.gitlab.gnome.org/libadwaita/'),
        ('NumPy', 'NumPy developers', BSD, 'https://numpy.org'),
        ('Pycairo', 'Pycairo developers', LGPL, 'https://pycairo.readthedocs.io'),
        ('PyGObject', 'GNOME project', LGPL, 'https://pygobject.gnome.org'),
        ('Python', 'Python Software Foundation', PSF, 'https://www.python.org'),
    )),
)


def whole(text: str) -> str:
    """Text that never wraps inside, such as "Apache 2.0": with no-break spaces."""
    return text.replace(' ', '\u00a0')


def link(text: str, url: str) -> str:
    """A link, as the markup the Legal page shows."""
    return f'<a href="{GLib.markup_escape_text(url)}">{GLib.markup_escape_text(whole(text))}</a>'


def entry(links: Iterable[tuple[str, str]], note: str = '') -> str:
    """What NowCaption did with a part, then its licence and links on one line."""
    line = ' · '.join(link(*one) for one in links)
    return f'{GLib.markup_escape_text(note)}\n{line}' if note else line


def library(name: str, by: str, licence: tuple[str, str], url: str) -> str:
    """One line of a list of libraries. Only its name is a link: the licences would be most of the page's."""
    return f'{link(name, url)} · {GLib.markup_escape_text(by)} · {whole(licence[0])}'


def plain(name: str) -> str:
    """A source's name as people read it: NVIDIA's model has a file's name in the packs' manifests."""
    return name.replace(f'NVIDIA {NVIDIA_MODEL}', "NVIDIA's FastConformer")


def licence_name(terms: str) -> str:
    """A manifest's licence, written as on the rest of the page: "CC-BY-4.0" as "CC BY 4.0"."""
    return terms.replace('CC-BY-', whole('CC BY ')).replace('Apache-2.0', whole('Apache 2.0')).replace('CC0-1.0', 'CC0')


def language(pack: engine.Pack) -> tuple[str, str]:
    """A language pack's entry: who made it, and its licence, version and sources, one per line."""
    starts, licence, uses = engine.pack_credit(pack)
    by = f'NowCaption, based on {plain(starts[0])}' if starts else 'NowCaption'
    own = link(*CC_BY) if licence == 'CC-BY-4.0' else GLib.markup_escape_text(licence or "See the pack's README.txt")
    lines = [f'{own} · Version {pack.version}']
    for use, sources in uses.items():  # dimmer than a title, as they belong to this language
        lines += ['', f'<span alpha="65%">{GLib.markup_escape_text(use)}</span>']
        lines += [GLib.markup_escape_text(f'• {plain(name)}' + (f' · {licence_name(terms)}' if terms else ''))
                  for name, terms in sources]
    return GLib.markup_escape_text(by), '\n'.join(lines)


def about_window(packs: Iterable[engine.Pack], sounds: bool) -> Adw.AboutDialog:
    """The About window, crediting the languages installed and, with sounds, the sound model."""
    about = Adw.AboutDialog(
        application_name='NowCaption', application_icon=APP_ID, version=__version__, developer_name='Techlm77',
        copyright='© 2026 Techlm77\nNowCaption™ is a trademark of Techlm77, in use since 11 October 2026.',
        license_type=Gtk.License.CUSTOM,
        license=f'NowCaption is free and open source, under the {link("MIT licence", f"{HOME}/blob/main/LICENSE")}. It '
                'comes with no warranty.\n\nThe parts below were made by others or are built on their work, each under '
                f'its own licence. The full texts: {link("models and data", f"{HOME}/blob/main/MODEL-LICENSES.md")}, '
                f'{link("libraries", f"{HOME}/blob/main/THIRD-PARTY-NOTICES.txt")}.',
        website=HOME, issue_url=f'{HOME}/issues',
        comments='Live captions for anything your computer plays, or your microphone. '
                 'Speech is recognised on this computer; audio never leaves it.')
    for title, by, links, note in (*MODELS, *(SOUNDS if sounds else ()), *DATA):
        about.add_legal_section(title, GLib.markup_escape_text(by), Gtk.License.CUSTOM, entry(links, note))
    for title, libraries in LIBRARIES:
        about.add_legal_section(title, None, Gtk.License.CUSTOM, '\n'.join(library(*one) for one in libraries))
    for pack in sorted(packs, key=lambda pack: pack.name):
        by, terms = language(pack)
        about.add_legal_section(f'{pack.name} speech model', by, Gtk.License.CUSTOM, terms)
    return about
