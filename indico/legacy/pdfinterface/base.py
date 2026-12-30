# This file is part of Indico.
# Copyright (C) 2002 - 2026 CERN
#
# Indico is free software; you can redistribute it and/or
# modify it under the terms of the MIT License; see the
# LICENSE file for more details.

import os
import tempfile
from contextlib import contextmanager
from importlib.resources import as_file, files
from xml.sax import saxutils  # noqa: S406

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from indico.core.config import config
from indico.core.logger import Logger
from indico.util.string import sanitize_for_platypus


def _is_string_html(s):
    # yeah, this function is pretty ugly. it's legacy and should eventually be replaced :)
    if not isinstance(s, str):
        return False
    s = s.lower()
    return any(tag in s for tag in ('<p>', '<p ', '<br', '<li>'))


def escape(text):
    if text is None:
        return ''
    if _is_string_html(text):
        return sanitize_for_platypus(text)
    else:
        return saxutils.escape(text)


# System fonts used if the indico_fonts package is not installed and SYSTEM_FONT_DIR is set: file name in
# indico_fonts -> names of the system font files to look for, in order of preference. ReportLab cannot use the .otf
# files of Linux Libertine, and XeLaTeX cannot use the CFF2-based variable Noto CJK fonts shipped by some distributions.
# Liberation is used if Linux Libertine is not available (e.g. on AlmaLinux); without it LaTeX would drop the text.
SYSTEM_FONTS = {
    **{(name := f'Liberation{family}-{style}.ttf'): (name,)
       for family in ('Serif', 'Sans', 'Mono')
       for style in ('Regular', 'Bold', 'Italic', 'BoldItalic')},
    **{(name := f'LinLibertine_{style}.otf'): (name, f'LiberationSerif-{fallback}.ttf')
       for style, fallback in (('R', 'Regular'), ('RB', 'Bold'), ('RI', 'Italic'), ('RBI', 'BoldItalic'))},
    **{(name := f'LinBiolinum_{style}.otf'): (name, f'LiberationSans-{fallback}.ttf')
       for style, fallback in (('R', 'Regular'), ('RB', 'Bold'), ('RI', 'Italic'))},
    'LinLibertine_Rah.ttf': ('LiberationSerif-Regular.ttf',),
    'LinLibertine_RBah.ttf': ('LiberationSerif-Bold.ttf',),
    'LinLibertine_RIah.ttf': ('LiberationSerif-Italic.ttf',),
    'LinLibertine_RBIah.ttf': ('LiberationSerif-BoldItalic.ttf',),
    'kochi-mincho-subst.ttf': ('kochi-mincho-subst.ttf', 'sazanami-mincho.ttf', 'LiberationSerif-Regular.ttf'),
    'kochi-gothic-subst.ttf': ('kochi-gothic-subst.ttf', 'sazanami-gothic.ttf', 'LiberationSans-Regular.ttf'),
    'NotoSerifCJKjp-VF.ttf': ('NotoSerifCJK-Regular.ttc', 'NotoSansCJK-Regular.ttc'),
    'NotoSansCJKjp-VF.ttf': ('NotoSansCJK-Regular.ttc',),
    'NotoSansMonoCJKjp-VF.ttf': ('NotoSansCJK-Regular.ttc',),
}


def link_system_fonts(target_dir):
    """Create links to the system fonts, named like the files in indico_fonts.

    The fonts are searched by file name anywhere inside `SYSTEM_FONT_DIR`,
    since every Linux distribution uses different subdirectories. Symlinked
    directories are searched as well, and the links point to the resolved files.
    """
    available = {}
    visited = set()
    for path, dirs, filenames in os.walk(config.SYSTEM_FONT_DIR, followlinks=True):
        if (real_path := os.path.realpath(path)) in visited:
            dirs.clear()  # avoid symlink cycles
            continue
        visited.add(real_path)
        for filename in filenames:
            available.setdefault(filename, os.path.join(path, filename))
    missing = []
    for name, candidates in SYSTEM_FONTS.items():
        if source := next((available[c] for c in candidates if c in available), None):
            os.symlink(os.path.realpath(source), os.path.join(target_dir, name))
        else:
            missing.append(candidates[0])
    if missing:
        Logger.get('pdf').warning('Fonts not found in %s: %s', config.SYSTEM_FONT_DIR, ', '.join(missing))


@contextmanager
def indico_font_dir():
    """Provide a directory containing the fonts used in PDFs.

    This is the indico_fonts package if it is installed. Otherwise, if
    `SYSTEM_FONT_DIR` is set, it is a temporary directory with links to the
    system fonts.
    """
    try:
        font_files = files('indico_fonts')
    except ModuleNotFoundError:
        if not config.SYSTEM_FONT_DIR:
            raise
        with tempfile.TemporaryDirectory(prefix='indico-fonts-') as font_dir:
            link_system_fonts(font_dir)
            yield font_dir
    else:
        with as_file(font_files) as font_dir:
            yield font_dir


_reportlab_fonts_initialized = False


def init_reportlab_fonts():
    global _reportlab_fonts_initialized  # noqa: PLW0603
    if _reportlab_fonts_initialized:
        return
    _reportlab_fonts_initialized = True
    with indico_font_dir() as font_dir:
        pdfmetrics.registerFont(TTFont('Times-Roman', os.path.join(font_dir, 'LiberationSerif-Regular.ttf')))
        pdfmetrics.registerFont(TTFont('Times-Bold', os.path.join(font_dir, 'LiberationSerif-Bold.ttf')))
        pdfmetrics.registerFont(TTFont('Times-Italic', os.path.join(font_dir, 'LiberationSerif-Italic.ttf')))
        pdfmetrics.registerFont(TTFont('Times-Bold-Italic', os.path.join(font_dir, 'LiberationSerif-BoldItalic.ttf')))
        addMapping('Times-Roman', 0, 0, 'Times-Roman')
        addMapping('Times-Roman', 1, 0, 'Times-Bold')
        addMapping('Times-Roman', 0, 1, 'Times-Italic')
        addMapping('Times-Roman', 1, 1, 'Times-Bold-Italic')
        pdfmetrics.registerFont(TTFont('Sans', os.path.join(font_dir, 'LiberationSans-Regular.ttf')))
        pdfmetrics.registerFont(TTFont('Sans-Bold', os.path.join(font_dir, 'LiberationSans-Bold.ttf')))
        pdfmetrics.registerFont(TTFont('Sans-Italic', os.path.join(font_dir, 'LiberationSans-Italic.ttf')))
        pdfmetrics.registerFont(TTFont('Sans-Bold-Italic', os.path.join(font_dir, 'LiberationSans-BoldItalic.ttf')))
        addMapping('Sans', 0, 0, 'Sans')
        addMapping('Sans', 1, 0, 'Sans-Bold')
        addMapping('Sans', 0, 1, 'Sans-Italic')
        addMapping('Sans', 1, 1, 'Sans-Bold-Italic')
        pdfmetrics.registerFont(TTFont('Courier', os.path.join(font_dir, 'LiberationMono-Regular.ttf')))
        pdfmetrics.registerFont(TTFont('Courier-Bold', os.path.join(font_dir, 'LiberationMono-Bold.ttf')))
        pdfmetrics.registerFont(TTFont('Courier-Italic', os.path.join(font_dir, 'LiberationMono-Italic.ttf')))
        pdfmetrics.registerFont(TTFont('Courier-Bold-Italic', os.path.join(font_dir, 'LiberationMono-BoldItalic.ttf')))
        addMapping('Courier', 0, 0, 'Courier')
        addMapping('Courier', 1, 0, 'Courier-Bold')
        addMapping('Courier', 0, 1, 'Courier-Italic')
        addMapping('Courier', 1, 1, 'Courier-Bold-Italic')
        pdfmetrics.registerFont(TTFont('LinuxLibertine', os.path.join(font_dir, 'LinLibertine_Rah.ttf')))
        pdfmetrics.registerFont(TTFont('LinuxLibertine-Bold', os.path.join(font_dir, 'LinLibertine_RBah.ttf')))
        pdfmetrics.registerFont(TTFont('LinuxLibertine-Italic', os.path.join(font_dir, 'LinLibertine_RIah.ttf')))
        pdfmetrics.registerFont(TTFont('LinuxLibertine-Bold-Italic', os.path.join(font_dir, 'LinLibertine_RBIah.ttf')))
        addMapping('LinuxLibertine', 0, 0, 'LinuxLibertine')
        addMapping('LinuxLibertine', 1, 0, 'LinuxLibertine-Bold')
        addMapping('LinuxLibertine', 0, 1, 'LinuxLibertine-Italic')
        addMapping('LinuxLibertine', 1, 1, 'LinuxLibertine-Bold-Italic')
        pdfmetrics.registerFont(TTFont('Kochi-Mincho', os.path.join(font_dir, 'kochi-mincho-subst.ttf')))
        pdfmetrics.registerFont(TTFont('Kochi-Gothic', os.path.join(font_dir, 'kochi-gothic-subst.ttf')))
