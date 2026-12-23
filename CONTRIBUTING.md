# Contributing to py-ananke

Thanks for helping out! This page is the short version of "how work gets into
py-ananke": the branches, how to set up a development copy, what the automatic
checks do, and how versions and releases work. Everyone taking part is expected to
follow the [Code of Conduct](CODE_OF_CONDUCT.md).

py-ananke is the pipeline people run to make synthetic star catalogs, and it is
built on two siblings that live in repositories of their own, py-EnBiD-ananke and
py-Galaxia-ananke. A change to a function's, a class's or a method's signature or
behaviour can break the scripts of the people who use py-ananke. If you plan
something like that, open an issue first so it can be discussed.

## The branches

| Branch    | What it is                                                         | Who writes to it                              |
|-----------|--------------------------------------------------------------------|-----------------------------------------------|
| `main`    | The latest **release**.                                            | The maintainer, when releasing.               |
| `stable`  | The newest development state that passed the automatic checks.     | **Only CI** -- never commit to it by hand.    |
| `develop` | Where development happens; every other branch starts from it.      | The maintainer, and merged pull requests.     |

Everything else (`my-feature`, `fix-something`, ...) is a short-lived branch
created from `develop`. When the checks pass on a push to `develop`, CI moves
`stable` forward to that commit by itself.

## Making a change

1. Branch from `develop`: `git switch develop && git pull && git switch -c my-change`.
2. Make the change, with a test for it in `src/tests`.
3. Run the checks locally (next section).
4. Open a pull request into `develop`. Keep a pull request about one thing.

## Setting up

```bash
git clone https://github.com/athob/py-ananke
cd py-ananke
git switch develop
python -m venv .venv && source .venv/bin/activate      # or a conda environment
pip install .
pip install pytest pytest-cov ruff setuptools
```

`pip install .` installs py-ananke together with its two siblings, which are git submodules
of this repository, and each of them builds a C++ program when it is installed. The backend
of py-Galaxia-ananke is the large one (see its README for the size). So installing needs
network access, git, GNU make and a C++ compiler (the versions are in the READMEs of the
siblings), several GB of free disk space and a few minutes, and Windows is not supported.
The README says what to do when an installation that seemed to work leaves a package that cannot be imported: `pip install --no-cache-dir --force-reinstall ananke`. The tests import the
package straight from `src/` (they use relative imports), so once the install has worked
your edits to py-ananke are picked up without installing again. The version is read from
the git tags (see "Versioning" below), so work from a clone that has them: `git fetch --tags`
if you cloned a fork.

The URLs of the submodules in `.gitmodules` are relative, `../../athob/py-EnBiD-ananke.git`
and `../../athob/py-Galaxia-ananke.git`, with the owner spelled out: git resolves them against
the URL of the repository you cloned, so a fork gets the same siblings, and CI runs in a
fork. Keep them that way, because the installer reads them too, to clone the siblings when
the sources are not a git repository, which is what an sdist is.

A change to what a sibling does is made in its own repository, which has its own issues and
pull requests. This repository then pins the new commit of the submodule, and its changelog
tells the change under the version that pins it.

Before you push, run what CI runs:

```bash
ruff check .      # must pass
pytest src
```

The tests that need nothing but pytest, because they check the repository itself, the release
scripts, the changelog, the releasing guide and the README, run alone with:

```bash
pytest src/tests/test_repository.py src/tests/test_release_meta.py src/tests/test_check_pins.py \
       src/tests/test_releasing.py src/tests/test_documents.py
```

The one that runs the whole pipeline, `test_example_run.py`, needs the siblings and their
backends installed.

To see how much of the package the tests run, add `--cov` (by branch, and without the footer of
the modules, which no test can run): `pytest src --cov`, then `python -m coverage report
--skip-empty`. CI does the same on Python 3.12, and fails when the coverage is under the floor
(`fail_under` in `pyproject.toml`, 98% by lines and branches). When the coverage rises, raise
the floor; a change that lowers it needs a test, not a lower floor. A run of a part of the
suite is under the floor, whatever it does: add `--cov-fail-under=0` to it.

To have ruff and actionlint run on every commit by themselves, install the optional
[pre-commit](https://pre-commit.com/) hook: `pip install pre-commit && pre-commit install`
(actionlint is skipped, with a note, when it is not installed).

## How the package is built

`setup.py` does more than describe the package, through `src/_build_utils.py`. Running it
makes sure the two submodules are there: with
`git submodule update --init --recursive` and, when the sources are not a git repository, by
cloning the siblings at the commits this version pins, which it asks the GitHub API for. What
the package requires of them depends on what is being built. Installing from a clone, it
requires them from their folders (`file://`), which pip builds. Building a distribution, it
requires exactly the versions that the submodules have at that commit, `enbid_ananke==X` and
`galaxia_ananke==Y`. py-ananke itself is only Python files: the wheel is the same on every
platform, and the sdist holds the Python sources, `requirements.txt`, `.gitmodules` and the version that
versioneer wrote in it. [`RELEASING.md`](RELEASING.md) says what that asks of a release: each
sibling on a tag, and on PyPI.

What py-ananke requires to run, beside the siblings, is in `requirements.txt`, one package on each line
with its bounds (no option, URL, extra or marker, which `read_requirements` in `src/_build_utils.py`
refuses). `setup.py` reads that file, and the sdist holds it (`MANIFEST.in`, and
`.github/scripts/check_dist.py` asks for it), because the wheel is built from the sdist.

## The automatic checks (CI)

The **CI** workflow ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on
every push to a branch other than `main` and `stable`, on pull requests from forks
into `develop`, every Monday (to notice new releases of the dependencies, or trouble
fetching the siblings, before anyone else does) and on demand from the Actions tab. A run
takes about seven minutes. Its jobs:

- **lint**: [ruff](https://docs.astral.sh/ruff/). Only the serious findings fail it
  (syntax errors and undefined names, selected in `pyproject.toml`); the style
  warnings are listed for information.
- **workflows**: [actionlint](https://github.com/rhysd/actionlint) on the workflow
  files. You can run it locally too.
- **install**: for each Python version from 3.9 to 3.14, fetches the two siblings (shallow:
  the commits this repository pins), installs the package and runs `pytest src`; the same on
  Python 3.15, which is allowed and not supported yet, and whose failure is shown without holding
  `stable` back; the run on Python 3.12 also puts the coverage of the tests in the summary of the run.
- **types**: checks the type hints of the package with [mypy](https://mypy.readthedocs.io/), on
  Python 3.12 (its settings are in `pyproject.toml`), and, in a second run with its own
  settings (`.github/mypy-build.ini`), the tools that build py-ananke, which `setup.py`
  imports under another name: `mypy --config-file .github/mypy-build.ini src/_build_utils.py`.
  Like the others, it has to pass for `stable` to move.
- **docs**: builds the documentation with [Sphinx](https://www.sphinx-doc.org/) on Python 3.12, with the
  tools of the lock `.github/requirements/requirements-docs.txt`, after installing the package (its
  API pages import it, so the siblings and the backend are built, as in `install`). A warning
  fails the build. Like the others, it has to pass for `stable` to move. Read the Docs builds
  the same way, with the same Python and the same lock (`.readthedocs.yaml`), and a warning
  fails its build too. To build it by hand: `pip install .`, then `pip install --require-hashes -r .github/requirements/requirements-docs.txt`,
  then `sphinx-build -W --keep-going -b dirhtml docs/source docs/_build`.
- **package**: builds the sdist and the wheel the way the CD workflow does (`python -m build`, on
  Python 3.12, with the tools of the lock `.github/requirements/requirements-package.txt`), and
  runs `twine check --strict` on them, which reads the description that PyPI would render, then
  [`.github/scripts/check_dist.py`](.github/scripts/check_dist.py), which reads what they hold:
  one sdist and one wheel, the sdist with what an install from it needs (and without the
  siblings, which the install fetches), the wheel pure Python with the package, its `py.typed`
  marker and its license, each with the version versioneer baked in (a commit, a tree that was
  not modified, a date), and both built from the same commit. Run it by hand on a build with
  `python .github/scripts/check_dist.py dist`. Like the others, it has to pass for `stable` to move.
- **promote**: on a push to `develop`, once all the jobs above have passed, moves `stable`
  forward to that commit.

Other workflows run on their own:

- The **CD** workflow ([`.github/workflows/cd.yml`](.github/workflows/cd.yml)) publishes, when
  a tag is pushed (see "Releasing" below). It can also be run by hand, and then it publishes
  nothing.
- **CodeQL** ([`.github/workflows/codeql.yml`](.github/workflows/codeql.yml)) scans the Python
  source on `develop`, on its pull requests and every Wednesday, and reports to Security >
  Code scanning. `stable` does not wait for it.
- **Scorecard** ([`.github/workflows/scorecard.yml`](.github/workflows/scorecard.yml)) grades the
  supply-chain habits of the repository every Thursday and on pushes to `main`, and reports
  to the same place.
- **Paper Draft** ([`.github/workflows/draft-pdf.yml`](.github/workflows/draft-pdf.yml)) builds the
  PDF of the JOSS paper when something under `joss/` changes, or by hand (see below).

The tools the workflows install (ruff, pytest, and what the CD workflow and the package job build with) are
locked with hashes in
[`.github/requirements/`](.github/requirements): each `requirements-X.in` says what is
wanted, and `requirements-X.txt` pins every package, transitive ones included, to a version
and to the hashes of its files, which `pip install --require-hashes` then insists on.
Dependabot is set up to propose updates to the locks, by running again the `uv pip compile`
command a lock records in its header (which is why `dependabot.yml` says `uv`, not `pip`:
pip-tools would resolve for one Python only). In py-EnBiD-ananke, which has the same layout,
GitHub refuses to open those pull requests (HTTP 400, see
[its issue #12](https://github.com/athob/py-EnBiD-ananke/issues/12)); if it happens here as
well, the locks are refreshed by hand, as described below. Dependabot takes one
version of each package as the current one, and checks that the newest can be pinned for
every Python the lock covers, so it cannot maintain a lock that holds a package once per
Python. The test tools are therefore locked twice. `requirements-test.txt` covers the Pythons
that are still supported (3.11 and up), and is the one Dependabot is set up to maintain.
`requirements-frozen/requirements-test.txt` is a complete lock of every Python from the
oldest the package supports (3.9) up, used by the ones at the end of their life (3.9 and
3.10). It is next to `requirements/` and not in it, because Dependabot fetches the
subfolders of its folder too. Because it is complete, retiring a Python to it never touches
it: raise the `--python-version` of the test lock in `update.sh`, add that Python to the
matrix of `ci.yml` (the tests check that both agree), and run `update.sh`. Never copy the
live lock into `requirements-frozen/`, which would lose the entries of the older Pythons (the
tests catch that too). `update.sh --upgrade` refreshes the frozen lock when that is worth it,
and uv gives each Python the newest version it supports.
To refresh the locks, or to change one by hand (edit its `.in` file first), run
`bash .github/requirements/update.sh` (add `--upgrade` to move everything to the newest
versions; it needs [uv](https://docs.astral.sh/uv/)), then commit the `.txt` files it wrote.
If a test then says that a lock pins a package more than once, that package has a newer
version that only newer Pythons can take: bound it in the `.in` file, with a comment that says
until when, because the ignores of `dependabot.yml` are not read by `update.sh`.
The same script writes the checksum the actionlint download is checked against: run it
again whenever `ACTIONLINT_VERSION` changes in `ci.yml`.

Dependabot raises the security advisories of the packages in a lock as alerts of its own,
and each new advisory on an old pin does the same. The frozen lock holds the pins of the
Pythons that are past their end of life, and a fix often needs a newer Python than they
are, so it cannot always take it. Before dismissing an alert, check that the pin for the
Pythons that are still supported, in `requirements-test.txt` and in the entries of the
frozen lock for them, is a patched one: if it is not, the alert is real, and the lock needs
updating. Dismiss the others as a tolerable risk, so that Dependabot does not try to open a
security update for a lock that cannot take one (the number is in the alert's URL):

```bash
gh api -X PATCH repos/athob/py-ananke/dependabot/alerts/NUMBER -f state=dismissed \
  -f dismissed_reason=tolerable_risk \
  -f dismissed_comment="Test-time only. The fix needs a newer Python than the lock's end-of-life ones: see CONTRIBUTING.md."
```

Two such advisories are known today, both against the pins that the frozen lock holds for
Python 3.9: the releases that fix them need Python 3.10 or later, and the lock pins patched
versions for 3.10 and later, as `requirements-test.txt` does.

- **pytest**: [GHSA-6w46-j5rx-g56g](https://github.com/advisories/GHSA-6w46-j5rx-g56g)
  (CVE-2025-71176, [PYSEC-2026-1845](https://osv.dev/PYSEC-2026-1845)) affects every pytest
  before 9.0.3, so the frozen lock keeps pytest 8.4.2 for 3.9, and pytest 9.2.0 for 3.10 and
  up. It only matters when the tests run on a machine shared with other users (it is about
  pytest's temporary directories in `/tmp`), and it goes away with the support of Python 3.9.
  GitHub's dependency graph does not record that pin for this repository (it records the
  other pytest line of the frozen lock, and Dependabot raises no alert for it), although
  Scorecard reads it.
- **setuptools**: [GHSA-h35f-9h28-mq5c](https://github.com/advisories/GHSA-h35f-9h28-mq5c)
  (CVE-2026-59890: on macOS, the exclusions of a `MANIFEST.in` can be bypassed when an sdist
  is built; fixed in 83.0.0) and
  [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w) (on Windows, a path
  can escape while a legacy wheel is installed; fixed in 84.1.0) affect the setuptools 82.0.1
  that the frozen lock pins for 3.9, where the lock for 3.10 and up has 84.2.1. The tests that
  use this lock run on Linux only, and the release is built on Python 3.12 (`cd.yml`), where
  the build environment resolves a setuptools that has the fixes.

If an alert for one of them ever shows up, dismiss it as above.

If CI fails on one Python version only, it is usually a real incompatibility
rather than bad luck.

Code scanning and Scorecard report to Security > Code scanning. Scorecard lists a few findings
that are accepted rather than fixed, each for a reason:

- **Code-Review**: there is one maintainer, so nobody else is there to review a change.
- **Fuzzing**: not set up. py-ananke is Python, around two siblings that are the ones building
  and running compiled code, and that live in their own repositories, which is where a fuzzer
  would belong.
- **Pinned-Dependencies, the `pip install .` lines of `ci.yml`** (the `install` and the `docs`
  jobs): they install this repository itself, which cannot be pinned by hash.
- **Vulnerabilities, the pytest advisory of the frozen test lock** that is listed above:
  Scorecard reads the locks itself, so it keeps listing it whatever Dependabot records.

Two findings are open, not accepted: **CII-Best-Practices**, since the entry of the OpenSSF Best
Practices ([project 18021](https://www.bestpractices.dev/projects/18021)) is in progress and
Scorecard reads its level from the entry itself, and **Branch-Protection**, until the protection
of `main` is aligned across this repository and its two siblings.

An alert is identified by the place it is raised at, so a dismissed one comes back as a new
alert when a change moves its line. Check the list of open alerts first, then dismiss the
`pip install .` ones again with:

```bash
gh api "repos/athob/py-ananke/code-scanning/alerts?state=open&per_page=100" \
  --jq '.[] | select(.rule.id == "PinnedDependenciesID") | .number' | while read -r n; do
  gh api -X PATCH "repos/athob/py-ananke/code-scanning/alerts/$n" -f state=dismissed \
    -f dismissed_reason="won't fix" \
    -f dismissed_comment="Installs this repository itself, which cannot be pinned by hash."
done
```

## Conventions

- **Supported Pythons** are the ones that the classifiers in `src/ananke/__metadata__.py` name for PyPI
  (currently 3.9 up to 3.14): CI covers all of them, and a failure holds `stable` back. `python_requires` in `setup.py`
  allows them and the newer Pythons that have been left open: those are **experimental** (`experimental: true` in the matrix
  of CI, currently 3.15), which are tested too, where a failure is shown and holds nothing back, and which the README says
  are not supported yet. The ceiling is the one of py-Galaxia-ananke, the lower of the two siblings'.
  To support an experimental Python once what it needs has a release, take its `experimental: true` and the steps that make
  up for the releases out of CI, add its classifier, and say it in the README, the changelog and here: the tests check that
  these agree. [Issue 18](https://github.com/athob/py-ananke/issues/18) follows what Python 3.15 waits for.
- **Type hints** come from the `typing` module (`Optional[int]`, `Union[int, str]`), and not as
  `int | None`: Python 3.9 evaluates an annotation when its function is defined, and refuses that
  form, unless the module has `from __future__ import annotations`. mypy cannot warn about it, as
  it no longer checks against Python 3.9 (mypy 2.0 dropped it), so a test does (it follows the
  oldest Python in `setup.py`, and relaxes when that is raised). Every function of the package,
  and of the tools that build it, is annotated, which another test checks, and mypy is told to
  refuse the ones of the package that are not. The package ships the `py.typed` marker
  ([PEP 561](https://peps.python.org/pep-0561/)), so the type checkers of the people who use it
  read those hints: changing the type of an argument or of a result of a public function changes
  the interface, and goes in the changelog.
- **Docstrings** are in numpy style. Every function, class and method of the package, the tools
  that build it included, has one, and it is not empty. A function that takes parameters has a
  `Parameters` section that names each of them (`a, b : type` names two; the keywords of
  `**kwargs` may be named instead of it), and one that returns something has a `Returns` section
  (`Yields` for a generator). A property, a `cached_property` and a `classproperty` are documented
  by their description alone. What is nested inside a function and the setters of a property are
  exempt: the property documents them. The tests check all of it, on the docstrings as they are
  written in the source: a parameter is named there, and the text that `Ananke` fills in from the
  docstrings of py-Galaxia-ananke when it is imported (`utils.format_docstring`) can only be the
  description of keywords that `**kwargs` takes.
- **Figures in a docstring** go in its `Notes`, never in the description of a parameter, and are the figures of
  `docs/source/_static`, written as `.. figure:: /_static/name.svg`: the leading `/` makes Sphinx read the path from
  `docs/source`, and a path without it from the page of the API, where there is no figure. A figure has an `:alt:`, a
  caption, the class `dark-light` (the theme of the documentation gives a white background to an image without it in its
  dark mode, which shows around the rounded corners of the figures), and as its `:target:` the address of the file on the
  `main` branch (`https://raw.githubusercontent.com/athob/py-ananke/main/docs/source/_static/name.svg`), which is what a
  reader sees of it where the docstring is printed and not rendered (`display_kernels_docs`, `help`). The tests check all
  of it. The figures are SVG files that follow the color scheme of the system, and not the theme of the page.
- **The home page of the documentation is the README**: `docs/source/index.md` includes it, so
  that what the package requires, how to install it, how to cite it and so on are said in one
  place. To change them, edit the README, and give its links as addresses with a scheme: a
  relative link does not resolve from the page that includes it. The API reference is made from
  the docstrings, and the example is a notebook (`jupyter/example_notebook.ipynb`). A test checks
  that nothing copies the README, and that no heading of either is followed by a horizontal rule,
  which docutils refuses.
- **Do not edit `versioneer.py` or `src/ananke/_version.py` by hand.**
  They are generated by [versioneer](https://github.com/python-versioneer/python-versioneer),
  configured in `setup.cfg`.
- **New behaviour comes with a test** in `src/tests`. A test that runs the whole pipeline needs
  the siblings and their backends, and takes about a minute: keep such tests small, as
  `test_example_run.py` does (a small input, and a `sampling_factor` of 0.01), and give
  `run` the directory of the test with `i_o_dir`: py-Galaxia-ananke fixes the directory that
  it writes to by default when it is imported, which is when the other tests are collected,
  from where pytest runs.
- **Every test starts from a seeded random state.** `src/tests/conftest.py` seeds NumPy and
  Python with a number that the name of the test determines, so that a failure can be
  reproduced and two tests do not draw the same values; the seed is in the report of a failing
  test. `ANANKE_TEST_SEED=N pytest src` shifts all the seeds, to try other draws. A test works
  in its own temporary directory (`tmp_path`): one that leaves a file in the directory that
  pytest was run from fails, with the name of the file.
- **A bug that is known and not fixed yet is recorded as a test that is expected to fail**
  (`@pytest.mark.xfail(raises=..., reason=...)`, with the exception that it raises and what is
  wrong). A run fails when such a test starts to pass (`xfail_strict` in `pyproject.toml`), so
  the fix removes the marker.
- **A warning that the tests show is fixed, or ignored by an entry of its own.** `filterwarnings`
  in `pyproject.toml` lists the few that are not ours and cannot be fixed here, each with whose
  it is and why it stays, and `src/tests/test_pytest_settings.py` checks that an entry ignores
  that warning and no other. Any other warning shows in the summary of the run.
- **The repository checks itself**: `src/tests/test_repository.py` verifies, among other
  things, that the actions are pinned and the workflows set their permissions, that what they
  install is locked with hashes, that the supported Pythons agree between `setup.py`, the
  classifiers, CI and the README, that the submodules are declared the way the installer reads
  them, that this guide and the documents point to files that exist, and that the changelog has
  its format. `src/tests/test_releasing.py` does the same for `RELEASING.md`: the tags it lists
  are classified the way it says, its jobs are those of the CD workflow in that order, and the
  publishing is the one it describes. `src/tests/test_documents.py` does it for the README, the
  security policy and the issue forms: the versions of make and g++, the license of each sibling,
  the BibTeX entry and what the package installs agree with the code and with the two siblings
  (their tests are skipped where the submodule folders are empty), the versioning statements
  agree with each other, the summary at the top of `[Unreleased]` agrees with the entries below
  it, and every link to a file of the repository leads to a file. If you change one of those, it tells you what else needs
  to follow.
- **A change a user would notice gets a line in `CHANGELOG.md`**, under
  `[Unreleased]`, in the matching group (Added, Changed, Deprecated, Removed,
  Fixed or Security). The release moves those lines under the new version.

## The paper

`joss/` holds the source of the article that presents py-ananke in the Journal of Open Source
Software, as it was submitted and published (see
[the review](https://github.com/openjournals/joss-reviews/issues/6234)). It is a record, not
documentation to keep in step with the code: it names the siblings' modules as they were then.
The **Paper Draft** workflow builds its PDF, and only when something under `joss/` changes, or
when it is run by hand, for instance to build an update for arXiv.

## Versioning

The package version is not written down anywhere in the source: versioneer
derives it from the git tags, which start with `v` (`v1.0.0`). Version numbers
follow [Semantic Versioning](https://semver.org/), and the interface is stable since `1.0.0`:
a change that breaks it (a function, a class, a method or a property of the documentation,
its arguments or its results) is a new major version, and the changelog says so. Before
`1.0.0` the major number was `0`, where a minor version could change the interface (as 0.5.0
and 0.6.0 did). Pre-releases are written the Python way
([PEP 440](https://peps.python.org/pep-0440/)): `v1.0.0a1`, `v1.0.0b1`, `v1.0.0rc0`,
`v1.0.0.dev1`.

## Releasing (maintainer)

Pushing a tag that starts with `v` runs the **CD** workflow
([`.github/workflows/cd.yml`](.github/workflows/cd.yml)), which publishes to TestPyPI
and PyPI. What the tags may look like, what the two siblings have to satisfy, and the
steps, are in [`RELEASING.md`](RELEASING.md).

## Questions and bug reports

Security problems are the exception: report them privately, as
[`SECURITY.md`](SECURITY.md) describes. For anything else, open an issue; the
templates ask for what is needed to reproduce it. A problem with installing or running one of
the siblings themselves belongs in the issues of its own repository.

By contributing you agree that your contribution is licensed under the
project's license, the GNU Affero General Public License, version 3 or (at your option)
any later version (see `LICENSE` and `COPYRIGHT`).
