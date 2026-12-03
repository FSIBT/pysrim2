# Configuration file for the Sphinx documentation builder.
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import warnings
from importlib.metadata import version as _version

from srim._deprecation import Pysrim2DeprecationWarning

# a doc that runs or imports code using a deprecated pysrim2 name fails the build
warnings.filterwarnings("error", category=Pysrim2DeprecationWarning)

project = "pysrim2"
copyright = "2018, Chris Ostrouchov; 2026, pysrim2 contributors"
author = "Chris Ostrouchov and pysrim2 contributors"

release = _version("pysrim2")
version = ".".join(release.split(".")[:2])

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.mathjax",
    "sphinx.ext.napoleon",
    "myst_parser",
    "sphinx_design",
]

myst_heading_anchors = 3
myst_enable_extensions = ["colon_fence"]
templates_path = ["_templates"]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
master_doc = "index"
exclude_patterns = [
    "_build",
    "Thumbs.db",
    ".DS_Store",
    "superpowers/**",
    "paper/**",
    # gallery scripts and their README are not pages; the images are used from pages
    "gallery/README.md",
]
pygments_style = "sphinx"

html_theme = "furo"
html_static_path = ["_static"]
html_css_files = ["custom.css"]

htmlhelp_basename = "pysrim2doc"
latex_documents = [
    (master_doc, "pysrim2.tex", "pysrim2 Documentation", author, "manual"),
]
man_pages = [(master_doc, "pysrim2", "pysrim2 Documentation", [author], 1)]
