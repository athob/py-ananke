# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

package_name = 'ananke'

import os
import pathlib
import sys
sys.path.insert(0, os.path.abspath('../..'))

from src import __metadata__ as md
from src._readme_links import translated_readme

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = md.__project__
copyright = md.__copyright_short__.replace('Copyright', '').strip(' ')
author = md.__author__
release = md.__version__

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'sphinx_math_dollar',
    'sphinx.ext.mathjax',
    'sphinx.ext.duration',
    'sphinx.ext.doctest',
    'sphinx.ext.autodoc',
    'sphinx.ext.inheritance_diagram',
    'sphinx.ext.napoleon',
    'sphinx.ext.viewcode',
    'sphinx.ext.autosectionlabel',
    'sphinx_copybutton',
    'myst_nb',
]

exclude_patterns = ['.ipynb_checkpoints/*']

napoleon_use_param = False

# Two pages can have a section of the same name: apidoc writes a "Submodules" section in the page of each of its packages, and
# a page of the documentation can share a section title with the README that is its home page. A label made of the name of the
# page and the title of the section keeps them apart.
autosectionlabel_prefix_document = True

myst_enable_extensions = [
    "amsmath",
    "attrs_inline",
    "colon_fence",
    "deflist",
    "dollarmath",
    "fieldlist",
    "html_admonition",
    "html_image",
    "linkify",
    "replacements",
    "smartquotes",
    "strikethrough",
    "substitution",
    "tasklist",
]

nb_execution_timeout = 100

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'pydata_sphinx_theme'

# The theme prints it in the header, and Sphinx's own is '{project} {release} documentation': without the last word it is shorter.
html_title = f'{project} {release}'

html_theme_options = {
    "icon_links": [
        {
            "name": "GitHub",
            "url": md.__url__,
            "icon": "fab fa-github-square",
            "type": "fontawesome",
        },
    ],
}

html_sidebars = {
    "**": [],
}

# -- Options for automatic API doc

autodoc_default_options = {
    'member-order': 'bysource',
    'special-members': '__init__',
    'ignore-module-all': True
}

def run_apidoc(_):
    try:
        from sphinx.ext.apidoc import main
    except ImportError:
        from sphinx.apidoc import main

    sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
    cur_dir = os.path.abspath(os.path.dirname(__file__))

    api_doc_dir = os.path.join(cur_dir, "modules")
    module = os.path.join(cur_dir, "../..", f"src/{package_name}")
    ignore = [
    ]

    main(["-M", "-f", "-e", "-T", "-d 0", "-o", api_doc_dir, module, *ignore])


# The home page of the documentation is the README, which has relative links: GitHub follows them inside of the repository, and the
# documentation is not inside of it. The include of the README in index.md is replaced, when the page is read, by the README with its
# relative links made absolute, on the commit that the documentation is built from (src/_readme_links.py), and each image with the class
# that the theme needs in its dark mode: it gives a white background to an image without it, which shows around the rounded corners of the
# figures (the figures of the docstrings have the same class, as `:class: dark-light`).
IMAGE_CLASS = "dark-light"
HOME_PAGE_INCLUDE = "```{include} ../../README.md\n```"


def put_readme_in_home_page(app, docname, source):
    if docname != "index":
        return
    if HOME_PAGE_INCLUDE not in source[0]:
        raise ValueError(f"docs/source/index.md has to hold the include of the README, {HOME_PAGE_INCLUDE!r}, which is replaced by the README with its links made absolute")
    source[0] = source[0].replace(HOME_PAGE_INCLUDE, translated_readme(pathlib.Path(__file__).resolve().parents[2], md.__url__, image_class=IMAGE_CLASS))


def setup(app):
    app.connect("builder-inited", run_apidoc)
    app.connect("source-read", put_readme_in_home_page)
