# Changelog

All notable changes to py-ananke are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
the project follows [Semantic Versioning](https://semver.org/): since `1.0.0`, a change
that breaks the interface is a new major version. Before it the major number was `0`, and
a minor version could change the interface (the sections say so when one did). A section
is written for every release when it is made; those of the versions before `1.0.0` were
written afterwards, from the release notes and the history. The date of a version is the day it
was published: its upload to PyPI, which began with 0.4.0 (a release candidate, 0.4.0rc0,
went up on 2025-06-20), or, for 0.2.0 and 0.3.0, its GitHub release (in UTC). PyPI also
lists a `0.1`, uploaded in 2017 and yanked: it belongs to another project, which held the
name `ananke` before it was transferred to this one. The package did not start with 0.2.0:
it had been in development since June 2022, in pre-releases that are summarized at the
bottom, under [Before 0.2.0](#before-020). The two siblings, py-EnBiD-ananke and
py-Galaxia-ananke, are git submodules with changelogs of their own: their changes are told
here only as far as they reach py-ananke, under the version that pins them.

## [Unreleased]

### Added

- A short "Observer and frames" subsection of "What's under the hood" of the README, between the stars and the extinction,
  which says where the observer is by default and how to give another one, what the shell of distances keeps (and that the
  survey is of the whole sky), the frame that the input particles are given in and the one of the output catalog, which is
  relative to the observer and takes the axes of the first as the Galactic ones, how the Galactic and the equatorial columns
  come from the Cartesian ones, and what makes a run reproducible: the seed `rand_seed` for the stars, and the global
  generator of `numpy`, which the package does not seed, for the errors. Its figure, drawn by `docs/make_observer_figures.py`
  from the code of the package (the default observer, the names of the columns), shows the input frame with the particles and
  the output frame with the stars, which is the first shifted by the observer, for an observer inside the simulated galaxy and
  far from it, and the columns of the catalog. Tests redraw it and check it, and check the README against the same code.
- The "Errors" subsection of "What's under the hood" of the README, which said that a fuller description was coming, is that
  description. It says what the error model that `py-ananke` expects is (a function of the catalog that gives a standard deviation
  for each property that it covers, a nan where it does not hold, a dictionary or a list in its place), what the columns of the
  step are (`_Sig`, `_Err` and `_Clean`, one independent draw for each star and each property, nothing truncated, the Galactic
  columns made again from the equatorial ones) and which models exist, with the model of Gaia DR2, the only one for now, given
  with its form, its coefficients and its ranges in a table. Its figure, drawn by `docs/make_error_model_figures.py` from the code
  of the package (the standard deviation of the position that the model of Gaia DR2 gives, as the example of a model, and the
  names of the columns), follows five of twenty toy stars through the three steps, the standard deviation, the error drawn and the
  position with its error, each beside the column that it makes. It is tested against the file, and tests check the README
  against the default model and the driver.
- An "Assumptions and limits" subsection closes the "What's under the hood" section of the README, with a table of six assumptions of a run
  and where each is described: the survey is of the whole sky, the stars are single and constant, the initial mass function is that of
  Kroupa from 0.01 to 120 solar masses with no keyword to change it, a particle takes the nearest isochrone with nothing interpolated, a
  particle outside of the grid takes the isochrone at its edge with no warning (the grid of Gaia DR2 goes from 4 Myr to 13.2 Gyr and from
  -2.18 to 0.30 in `feh`), and all the stars of a particle share its population, their number being rounded and not drawn. The edge of the
  grid was not said anywhere before. A new test file checks the table, the places that its rows point to, and the statements against
  the README of Galaxia and the Python package of Galaxia (the keys that a run reads, the geometry option); it does not read the
  sources or the data of the C++ backend.
- The "Kernels" subsection of the README sends to the "What's under the hood" section of the README of `py-EnBiD-ananke` for how
  EnBiD turns the neighbors of a particle into a density (its tree, its metric and its kernel). The link goes to the section that
  EnBiD's next release has, so it resolves once that release is on its `main` branch. A test checks the sentence and the link.
- The links of the README to the pages of the two siblings, `py-EnBiD-ananke` and `py-Galaxia-ananke` (13 links, 4 of them with an anchor),
  go to the commit that each sibling is at in the page of PyPI and in the home page of the documentation, as the links to the files of this
  repository go to its own commit: a release shows the sections that its pinned siblings have, and not those that their `main` has later (the
  link to the "What's under the hood" section of `py-EnBiD-ananke`, for instance, which `main` has only with the next release of EnBiD). The
  README itself is as it was and so is its page on GitHub, which shows the default branch of the sibling. The commit is the one that the
  versioneer of the sibling gives (the `_version.py` in its package), where the sibling is a git checkout without changes: where it is not
  (an sdist has no submodule, a checkout with changes), the link is as it was. The translator is `src/_readme_links.py`, the same in the
  three repositories. Tests check it on made-up submodules and on the README.

### Changed

- The README points to its images and to its own files (`LICENSE`, `COPYRIGHT`, `CITATION.cff`, `CONTRIBUTING.md`, the notebook of the
  `jupyter` folder and the like) by relative paths, and not by `raw.githubusercontent.com` and `blob/main` addresses: GitHub follows
  them inside of the repository, so that a branch, a tag or a pull request shows its own figures and files, where the addresses showed
  those of `main`. PyPI and Read the Docs show the README without the repository, so `setup.py` (the long description) and
  `docs/source/conf.py` (the home page, where the include of the README is replaced by the README) make the links absolute:
  `src/_readme_links.py` does it, and is the same in the three repositories of the suite. They are the addresses of the commit that the
  page is built from (the one that versioneer gives, which the sdist carries to the wheel), so that the page of a release keeps the
  figures and the files that the release has, whatever is done to `main` later; where the commit is not known or would not show the
  README (a tree with changes that are not committed, a copy of the files without the history of git) they are those of `main`, as
  the addresses of the README were. The figures that the docstrings show keep the address of `main` as the target of the figure, which
  is what a reader sees where a docstring is printed and not rendered. The links to the two siblings are as they were. Tests check the
  translation, the commit, the links of the README, the long description and the hook of the documentation, which was not run with
  Sphinx here.
- The images of the README have the class `dark-light` on the home page of the documentation, as the figures of the docstrings do: the
  theme gives a white background to an image without it in its dark mode, which shows around the rounded corners of the figures. The
  hook that puts the README in the home page adds it, with the attributes of MyST (`![...](...){.dark-light}`, an extension that the
  documentation enables already), to each image that does not have it. The long description of PyPI and the README on GitHub do not
  have it: it would show as text.
- The package puts the addresses of the figures that its docstrings show on the commit of its sources, as it is imported: in the
  `:target:` of each of the 9 figures of `KernelsDriver`, `ExtinctionDriver` and `Ananke.run`,
  `https://raw.githubusercontent.com/athob/py-ananke/main/...` becomes the same address on the commit that versioneer gives (the one
  of the release for an installed package), so that `help`, `display_kernels_docs` and the like, and the documentation, show the figures that
  the version has, and not those that `main` has later. It is on `main` where the commit is not known or would not show the sources (a
  tree with changes that are not committed). The source keeps the address on `main`, and the text is changed in the memory of the process,
  for the docstrings of the functions, the classes, their methods and their properties, and of the modules, that are in the package. The
  rule of the commit and the pinning are in `_builtin_utils.py` of the package, which the translator of the README
  (`src/_readme_links.py`) loads by its path for the same rule, so that the two agree. Tests check them on fake modules, on the import of the
  package and on the 9 figures.
- What py-ananke requires to run, beside the two siblings, is in a file, `requirements.txt`, one package on each line with its bounds, and no
  more in a list of `setup.py`, which reads it (`read_requirements` in `src/_build_utils.py`, that refuses an option, a URL, an extra, a marker,
  a package that is there twice and a file without any requirement). The sdist holds the file (`MANIFEST.in`, and the check of the distributions
  asks for it), because the wheel is built from the sdist. The requirements are the same as they were, and so is the metadata of the package.
  Tests check the reader, the file, `setup.py` and the sdist.
- `setup.py` checks the submodules before it makes the long description, and not in the arguments of `setup()` after it: an sdist does not
  hold the submodules, which the check clones, so the wheel that is built from the sdist gets the links of the README to the two siblings
  on the commit of each, as the sdist does, and the page of PyPI is the same whichever file it takes it from. The check is run once, as
  it was; only the order of two statements changes, and the requirements that `setup()` gets are the same. A test checks the order.
- The "Existing models in `py-ananke`" part of the "Errors" subsection of the README is a list of the models, with the model of
  Gaia DR2 as its one item, and no longer a text with a part of its own for the astrometry. The item says where the choices of the
  model come from (Table 3 of the release paper for the magnitudes and the radial velocity, Table B.1 of Lindegren et al. 2018 for
  the astrometry, and the cosine of the declination for `ra`) and the range where it holds, and keeps the table of coefficients.
  The ten values of each astrometric property of Table B.1 are no longer copied in the README: they are in the code and in the paper.
  Tests check each sentence against the model.

### Fixed

- The documentation of `IntegratedLightDriver.particle_output_mass_ranges`, part of the experimental driver, says
  both cases in which the range it gives is not right, where it said one: a track that is bright enough up to its
  last point (the upper bound is a magnitude and not a mass), and a track whose first point is already bright enough
  (the lower bound is interpolated between the last and the first row of the track). The code is as it was.
- The default error model of Gaia DR2 gave `ra` the standard deviation of `dec`, converted to degrees, with no factor of the cosine of the
  declination. The uncertainties of Gaia DR2 are on the sky (the `ra_error` of the catalogue is that of alpha cos(delta), Appendix A of Lindegren
  et al. 2018) and `ra` is the angle itself, along a parallel, so its standard deviation is that divided by the cosine of the declination of
  the star: the scatter of `ra` was too small by that factor, which is 13% at a declination of 30 degrees, 29% at 45 and 50% at 60. The model now
  reads the declination `dec` of the catalogue, and `ra_Sig`, and the errors drawn from it, are larger than `dec_Sig` for a star that is not on the
  equator, as they should be. Nothing else of the model changes (the parallax, `dec`, the proper motions, the magnitudes and the radial velocity
  have the standard deviations that they had), and a model of the user is not affected.
- The default error model of Gaia DR2 gave the parallax the standard deviation of the position, but the parallax of Gaia DR2 is less precise
  than its position: at G = 17 and 18 the median uncertainty of the parallax is 1.2 times that of `ra` (0.094 and 0.165 mas, against 0.077
  and 0.137; Table B.1 of Lindegren et al. 2018). `pi` now has the median uncertainty of the parallax of that table, interpolated linearly in
  its logarithm between G = 12 and 21 (and constant below 12), where it was too small by up to 28% (at G = 18) and too large by up to 56% (at
  G = 14), and is the formal uncertainty that the catalog gives. `ra` and `dec` keep their curve, and so do the proper motions, the magnitudes
  and the radial velocity: each has its own step.
- The default error model of Gaia DR2 gave `dec` an exponential curve in the magnitude (the same as `ra`), but the median uncertainty of `dec` in the
  catalog of Gaia is not one: it falls from 0.030 mas at G = 12 and brighter to 0.020 at G = 14, then grows (Table B.1 of Lindegren et al. 2018). The
  curve was 0.043 mas from G = 12 to 14, up to 2.2 times too large, and 0.96 to 1.4 times the table at G = 17 to 20. `dec` now has the median
  uncertainty of that table, as the parallax has since the last change, interpolated linearly in its logarithm between G = 12 and 21. `ra` keeps
  its curve, and so do the proper motions: each has its own step.
- The default error model of Gaia DR2 gave `ra` an exponential curve in the magnitude, but the median uncertainty of `ra` in the catalog of Gaia
  falls from 0.033 mas at G = 12 and brighter to 0.023 at G = 13 and 14 before it grows (Table B.1 of Lindegren et al. 2018): the curve, 0.043 mas
  there, was 1.3 to 1.9 times too large at G = 12 to 15 and 1.3 to 1.4 times too large at G = 20 and 21. `ra` now has the median uncertainty of that
  table, interpolated linearly in its logarithm between G = 12 and 21 as `pi` and `dec` have, and divided by the cosine of the declination as
  before: the table is that of alpha cos(delta), on the sky. The exponential curve of the position, which nothing uses now, is removed.
- The default error model of Gaia DR2 gave `mura` an exponential curve in the magnitude (the same as `mudec`), but the median uncertainty of the proper
  motion in right ascension in the catalog of Gaia falls from 0.068 mas/yr at G = 12 and brighter to 0.047 at G = 13 and 14 before it grows
  (Table B.1 of Lindegren et al. 2018): the curve, 0.087 to 0.090 mas/yr from G = 12 to 14, was 1.3 to 1.9 times too large at G = 12 to 15. `mura`
  now has the median uncertainty of that table, interpolated linearly in its logarithm between G = 12 and 21 as the parallax, `ra` and `dec` have.
  It needs no cosine: `mura` includes the cosine of the declination, as the `pmra` of Gaia does. `mudec` keeps its curve: it has its own step.
- The default error model of Gaia DR2 gave `mudec` an exponential curve in the magnitude, but the median uncertainty of the proper motion in
  declination in the catalog of Gaia falls from 0.059 mas/yr at G = 12 and brighter to 0.040 at G = 14 before it grows (Table B.1 of Lindegren
  et al. 2018): the curve, 0.087 to 0.096 mas/yr from G = 12 to 15, was 1.5 to 2.3 times too large there. `mudec` now has the median uncertainty of
  that table, interpolated linearly in its logarithm between G = 12 and 21, as the other four properties of the astrometry have: the astrometry has
  no exponential curve left, and the coefficient of the proper motions, which nothing uses now, is removed.

## [1.0.1] - 2026-12-17

### Changed

- `py-EnBiD-ananke` and `py-Galaxia-ananke` are pinned at their `1.0.1`, which change nothing in what they compute:
  their distributions hold `COPYRIGHT` as well as `LICENSE`, and the rest is their documentation, their CI and the
  files of their repositories.
- The troubleshooting notes of the installation in the README say what to do with `uv`, as those of
  `py-Galaxia-ananke` do: the path of the environment in `ANANKE_SYSTEM_PREFIX`, and `uv cache clean galaxia-ananke`.
- The test job of Python 3.9 in CI runs on `ubuntu-24.04` instead of `ubuntu-22.04`, whose runner image GitHub
  retires in April 2027.
- The sdist and the wheel hold `COPYRIGHT` as well as `LICENSE`, and the check of the distributions in CI asks for
  both.

### Fixed

- `RELEASING.md` says that the TestPyPI and PyPI jobs do not wait for each other, where it said that PyPI comes
  after TestPyPI. A test keeps the sentence true of `cd.yml`.
- The README and the documentation of `KernelsDriver` said of the `hat` age windows that each particle is
  covered by at most 2 windows, that the windows sum to 1 on their own and that no other window reaches the
  edge where two meet: that holds with the default `width` of 1 only. A larger `width` makes them overlap
  more, and a smaller one makes them sum to less than 1. The texts say so. The weights were always
  normalized, so no result changes.
- The keywords `input_dir`, `i_o_dir`, `k_factor` and `surveyname` could not be given to `Ananke` when it is
  made: the run then raised a `TypeError` for an unknown survey parameter. A survey parameter given both to
  `Ananke` and to `run` raised one too, for a keyword given twice. What is given when the object is made is now the
  default of `run`, and what is given to `run` wins, field by field; `i_o_dir` is `input_dir` and `output_dir`
  together, and overrides them where it is given.
- The `verbose` given to `Ananke` or to `run` did not reach EnBiD, which printed its progress whatever it was
  (only a `verbose` in `k_params` did). It now does, unless `k_params` has one, which wins for EnBiD. A `verbose`
  given to `run` replaces the one of the object, as `caching` does. A kernels estimator that a user gives is not
  given it, and nothing changes where no `verbose` is given.
- The Zenodo badge of the README is the stable one of the DOI of all versions, `10.5281/zenodo.13942954`, and a test
  keeps it so.

## [1.0.0] - 2026-12-14

The first stable release: its interface is stable from here on, Semantic Versioning applies,
and a change that breaks it will be a new major version.

What a user gets: Python 3.9 to 3.14; type hints that type checkers read (`py.typed`) and
docstrings for everything in the package, with figures; kernels estimated by an estimator of
your own, or separately for structures of the particles, with age windows; an extinction that
interpolates the column densities along spherical coordinates and along the sightlines of the
dust map, and that gets the map of Marshall et al. from whichever VizieR server answers;
extinction coefficients and an error model that can be given as a dictionary; installation
errors that say what failed; a README that explains what is under the hood, and is the home
page of the documentation; and the two siblings, py-EnBiD-ananke and py-Galaxia-ananke,
pinned at the versions that this release was made with (what reaches a user of py-ananke is
told under Changed).

What breaks for a user of 0.6.0, under Changed and under Removed: the survey keywords `r_min`,
`r_max`, `rSun0` and the others, and the keys `pos` and `vel` of the observer, which `Ananke` no
longer accepts; the partition ids of a survey, which are a dataset of their own, `partition_id`;
a survey parameter that does not exist, which is refused; `append_hash`, which defaults to
`True`; the isochrones that were replaced, and with them the catalogs of `GAIA__DR2` and of
other photometric systems; the HDF5 files of the output, which have a fourth group,
`PhotoSystems`, and the names of the files of a survey, which change; `LinearNDInterpolatorExtrapolator`, which is named
`LinearNDInterpolatorNNExtrapolator`; and `galaxia_isochrones`, which is removed. `fsample` is
deprecated in favour of `sampling_factor`. The details follow, and so does the work on the
repository (tests, CI and CD, locked tools, documentation) that the release was prepared with.

### Added

- Project files: a security policy, a code of conduct, issue forms and a pull request
  template, an editorconfig, a gitattributes that normalizes the line endings, a
  pre-commit configuration, a markdownlint configuration, and Dependabot for the GitHub
  Actions and for the locked requirements of CI and CD.
- A changelog, this file.
- `CITATION.cff` has the software metadata (title, abstract, repository, license,
  keywords) and asks for the py-ananke article, which stays the preferred citation, and
  then for the Zenodo record of this package. The Zenodo record now points back to the
  article.
- Checks in CI: ruff, and actionlint on the workflow files, whose download is verified
  against a checksum. CI also runs on pull requests, every week and on demand.
- The requirements of the tools that CI and CD install, in `.github/requirements/`, with a
  script, `update.sh`, that locks them with hashes (`uv pip compile`) and writes the
  checksum of the actionlint download. The Pythons past their end of life, 3.9 and 3.10,
  have a lock of their own for the test tools, in `.github/requirements-frozen/`.
- The kernels of the particles can be estimated by an estimator of your own
  (`kernels_estimator`), and separately for structures of the particles (`structures`,
  with a `field` that covers the particles no structure does). Each structure can be
  conditioned on the age of its particles with a window (`age_window`): a partition of
  unity of piecewise constant, hat or Gaussian windows, placed at nodes or between edges.
- Extinction: the column densities of the particles can be interpolated along spherical
  coordinates (`spherical_interpolation`), and the extrapolation can be turned off
  (`no_extrapolation`). Beyond the data, the column densities are extrapolated along the
  line of sight, with a new extrapolator, `LinearNDInterpolatorLOSExtrapolator`, and the
  Marshall et al. 2006 map is interpolated along its own sightlines, with another,
  `LinearLOSGridInterpolatorExtrapolator`.
- A script, `.github/scripts/release_meta.py`, that the CD workflow runs on the pushed tag,
  and tests of it.
- A script, `.github/scripts/check_pins.py`, that the CD workflow runs on the build before it
  publishes anything: it checks the siblings that the build pins, and tests of it.
- A job in CI, `package`, that builds the sdist and the wheel the way the CD workflow does and
  runs `twine check --strict` on them, so that a distribution that PyPI would refuse is found
  before a tag is pushed. Its tools, `build` and `twine`, are locked in
  `.github/requirements/requirements-package.txt`.
- A script, `.github/scripts/check_dist.py`, that the `package` job of CI runs on the build:
  it checks that the sdist and the wheel hold what an install needs and nothing it fetches
  elsewhere (the siblings), that they carry the version, the commit and the date that
  versioneer baked in, and that they were built from the same commit, and tests of it.
- CodeQL code scanning of the Python source, on `develop`, on its pull requests and every
  week, which reports to Security > Code scanning and which `stable` does not wait for.
- OpenSSF Scorecard, which grades the supply-chain habits of the repository every week from
  `main`, reports to Security > Code scanning and which `stable` does not wait for.
- The OpenSSF Best Practices badge, shown in the README. The entry is in progress: the passing level is not reached yet.
- A test checks that no docstring goes back to a less indented line straight after an indented block or a list, which
  Sphinx reports and the docs job only warns about; a number and a full stop at the start of a line of a paragraph is
  text, not a list.
- The CD workflow can be run by hand: it builds the distributions and keeps them as an
  artifact, and publishes nothing.
- The CD workflow creates the GitHub release of each release once it is on PyPI, with its
  section of this changelog as the notes and the distributions attached. A release made by
  hand beforehand is completed, not refused.
- The CD workflow stops before it publishes a release or a pre-release when a sibling that the
  build pins is not exactly on a tag, is not on the index it needs (PyPI for a release,
  TestPyPI or PyPI for a pre-release), or, for a release, is not a final version. For a
  development tag and for a run by hand, the same checks only warn.
- A releasing guide, `RELEASING.md`, which also says what the pinned submodules have to
  satisfy for a release to install (each on a tag, and on PyPI), and how the name `ananke`
  came to this package on PyPI.
- Tests of that guide, in `src/tests/test_releasing.py`: the tags that it lists are classified
  as the kind it says, and the tags it says are refused are refused; its jobs are the jobs of the
  CD workflow, in their order; each kind is published where it says; and the publishing uses the
  environment and the trusted publishing that it describes, without a stored token.
- Tests of the README, the security policy and the issue forms, in `src/tests/test_documents.py`: the
  versions of make and g++ and the disk space that the README asks for are those of the two siblings'
  builds, as is `tar`, which EnBiD's installer runs; the license it gives each sibling is theirs; its
  BibTeX entry is the one of the metadata, apart from the way the authors are written; the package
  does not install or import Jupyter; the links to files of the repository lead to files; and the
  contact links of the issue forms and the address of the security policy and of the code of
  conduct are the ones they should be; and the versioning statements of the changelog and of
  the contributing guide agree, with the tags they give as examples accepted by the CD workflow;
  and the summary of this release gives the Pythons that `python_requires` allows, names only
  what the entries below tell, and goes into the notes of the release.
- Tests of the repository itself, in `src/tests/test_repository.py`, that keep the project
  files, the workflows, the locks of the CI requirements and the workflows that install
  them, the configuration of Dependabot for them, the git submodules with what CI and CD do
  with them, the supported Pythons, the compilation of the Python sources without warnings,
  the format and the links of the changelog, the license, the DOIs and the citation files,
  the README and its figure, and the contributing guide with the links of the documents to
  the workflows in agreement. They need neither the siblings nor their backends.
- A contributing guide, `CONTRIBUTING.md`: the branches, how to set up a copy with the two siblings
  that are git submodules, how the package is built, what CI and the other workflows do, how
  the locks and the security alerts are handled, which findings of Scorecard are accepted and
  which are open, and how versions and releases work.
- A section of the README that says what the pipeline does, step by step.
- A schematic of the pipeline in the README, as an SVG file in `docs/source/_static` that follows
  the light or dark mode of the reader.
- The test coverage, by branch and without the footer of the modules that no test can run,
  is reported in the summary of the Python 3.12 run of CI. It has no floor yet: the suite is
  being written.
- Every test starts from a seeded random state, which the report of a failing test gives,
  and a test that leaves a file in the directory that pytest runs from fails.
- Tests of the small utilities that need no backend: the import of a source file, the frame
  that records the columns that a function reads from a catalogue, and the interpolation
  helpers `clipped_arccos` and `LinearNDInterpolatorNNExtrapolator`.
- A bug that is known and not fixed yet is recorded as a test that is expected to fail, and
  a run fails when such a test starts to pass.
- The settings of pytest ignore the three warnings that the tests show and that are not
  py-ananke's to fix (the warning of galaxia_ananke about its patch of vaex, the warning of
  multiprocess about fork, and the names that matplotlib calls and pyparsing deprecated on
  Python 3.9), each by an entry of its own, and a test checks that each ignores that warning
  and no other.
- Tests of `LinearLOSGridInterpolatorExtrapolator`, which interpolates the dust maps given
  as sightlines times distances, and of the profiles it is made of, written from what their
  documentation says: exact along a sightline, barycentric between three sightlines, held or
  nan beyond the last point, the footprint, the shapes of the queries, the longitude seam
  and what is refused.
- Tests of `LinearNDInterpolatorLOSExtrapolator`, the interpolation over a convex hull with
  an extrapolation along the lines of sight, written from what its documentation says, on
  fields with an exact answer and on its helpers. Two faults that they showed are recorded
  as expected failures: a query at the center changes the results of the other queries of
  its group, and the circle that the prefilter of the hull faces uses does not contain its
  own points when the coordinates are large (a map with distances of thousands of its unit),
  so that a line of sight exactly at a corner of the footprint can be taken for a miss.
- Tests of the extinction laws of Wang and Chen (2019) and of the universal extinction law
  made of them, and of the extinction coefficients of the Gaia DR2 photometric system,
  against the numbers and the properties of the papers. One fault that they showed is
  recorded as an expected failure: the coefficient at exactly 1 micron is 0, as the two
  ranges of the law are open there.
- Tests of `ErrorModelDriver`, on an Ananke object made for the tests (`src/tests/fakes.py`,
  which the tests of the other drivers will use) and on pandas frames: the check of the
  error model, the models and their keys, the standard deviations and the errors that the
  pipeline gives to a catalogue, and that it never gives an error twice. One fault that they
  showed is recorded as an expected failure: the pipeline needs `df.column_names` to keep a
  clean copy of a property that is not a magnitude, which only a vaex frame has, where it
  says that it also works with a pandas frame.
- Tests of `ExtinctionDriver`, on the Ananke object made for the tests and on pandas frames:
  its parameters, the check of the coefficients of the bands, the interpolators of the
  column densities (of the particles, in cartesian or spherical coordinates, and of a map of
  sightlines such as that of Marshall et al.), and the pipeline that gives the extinction to
  the magnitudes of a catalogue. Two faults that they showed are recorded as expected
  failures: a coefficient that is a number, which the declared type of the models includes,
  has no `to_numpy`, and a catalogue that has the reddening and lacks the extinction of a
  band makes the pipeline read names that are not bound.
- Tests of the age windows of the kernels driver, from what its documentation says: the
  validation of their configuration and of the structures, the placement of the nodes (a
  number of nodes at quantiles, explicit nodes, or the edges between them), and the
  partition of unity of the three kinds of window, whose weights are positive, sum to 1, and
  are linear for a hat. Two faults that they showed are recorded as expected failures: the
  boundaries of the domain, which the documentation says may be given with the edges, are
  refused when they are infinite, and the nodes that the edges give are not always
  increasing, which a number of edges at quantiles of ages does from about 6 edges up.
- Tests of `KernelsDriver`, on the Ananke object made for the tests and with an estimator
  that records what it is asked: the kernels that the particles have or make from densities
  (a deprecated way), their computation for each structure and for the field and the checks
  of the masks, the age windows applied to the particles (the weighted average of the
  kernels of the windows, the masses given to the estimator, epsilon, the linear scale), and
  the kernels of EnBiD for densities of the tests, whose 6-dimensional volume holds the mass
  of the particle. One fault that they showed is recorded as an expected failure: a particle
  whose windows all weigh epsilon or less is given a kernel of 0, which the check that every
  particle has a kernel does not find.
- Tests of `Observer` and `Universe`: the position and velocity of the observer and the
  shell of distances are those that are given, each coordinate or limit that is nan is the
  default of the parameter file of Galaxia, what is given is not changed, and they are given
  to Galaxia by the names of its parameter file.
- Tests of `Ananke`, the object that represents a pipeline, with Galaxia's names and helpers
  as they are and its input and survey replaced by objects that keep what they are given:
  what it keeps, the particle and observer properties, the keys and photometric systems of
  the catalogue, the zero points, the observed-magnitudes pipeline and the steps of the
  post-processing, how `run` hands the particles, the kernels and the directories to
  Galaxia, the dummy inputs, and the documentations that it prints.
- Tests of what `Ananke` deprecates (the keywords `r_min`, `r_max` and `rSun0` to `rSun2`,
  the keys `pos` and `vel` of the observer, and the properties `galaxia_isochrones` and
  `_output`), in a file of their own so that what is removed takes its tests with it. Two
  faults that they showed are recorded as expected failures: the deprecation of `r_min` and
  `r_max` is announced to a user who gave neither, and names the keyword `observer` instead
  of `rshell`; and the keywords `rSun0` to `rSun2` are never recognized, so that they are
  not announced and the observer of the object stays at the default position while the
  survey is made around the position that was given.
- Tests of the default error model of the Gaia DR2 photometric system: the standard
  deviations of the magnitudes, the parallax, the position, the proper motion and the radial
  velocity, checked against the typical uncertainties of the Gaia DR2 papers (to a factor of
  2, and to a few percent at the magnitude 20) and against what such a model has to be
  (finite where it is defined, growing with the magnitude, the same for what the release
  treats as the same, the position in degrees where the parallax is in milliarcseconds, the
  floor of the radial velocity, the two polynomials of the magnitude of the spectrograph
  that join at a color of 1.4), with a pin of the numbers that it gives so that a
  coefficient changed by mistake is seen.
- Tests of `marshall2006`, which makes the 3D extinction map of Marshall et al. (2006) from
  its VizieR catalogue, on a catalogue of the same columns and of known values: it asks
  VizieR once for all the columns and rows of J/A+A/453/635, it keeps the bins that have a
  distance and an extinction and no other, the sightline of a bin is the row that it comes
  from, the longitudes are in [-180, 180) degrees, the extinction is that of the V band made
  from that of the Ks band by the law of extinction, the cartesian coordinates are those of
  the galactic frame centered on the Sun, and the descriptions of the columns of the bins do
  not make the stacked table conflict.
- Tests of the two helpers that take the parameters, or the notes, out of a docstring in the
  numpy style (`extract_parameters_from_docstring` and `extract_notes_from_docstring`) and
  of the documentation that `Ananke` builds with them out of that of Galaxia: the parameters
  that are asked for and no other, in the order of the docstring, whole, without the header
  and with a blank line before each, the parameters that are given together, and that no
  placeholder is left in the documentation of the constructor and of the run. A fault that
  they showed is recorded as an expected failure: both helpers raise an `IndexError` when
  there is nothing to extract (a selection of parameters that is empty, a docstring without
  notes), as such a docstring is composed without the header that they split at.
- Tests of `IntegratedLightDriver`, the experimental driver of the integrated light, on the
  Ananke object made for the tests and on small stand-ins of the tables of astropy and of the
  catalogue of vaex: the Kroupa IMF and its normalization, the integral of a flux over it,
  the estimate of the number distribution of the stars that a survey draws, and how the
  driver goes from the particles to their integrated and residual photometry. The range of
  the masses that the survey reaches is not tested.
- A CI job that checks the type hints of the package and of the tools that build it with mypy (the settings are in `pyproject.toml`
  and `.github/mypy-build.ini`), which `stable` waits for.
- A test checks that the annotations are valid on the oldest Python supported, 3.9, which mypy no longer checks against since its
  version 2.0: a union written `int | None` fails it, in a module that does not have `from __future__ import annotations`.
- Every function of the package and of the tools that build it has type hints, and a test checks it.
- The package ships a `py.typed` marker ([PEP 561](https://peps.python.org/pep-0561/)), and the `Typing :: Typed` classifier
  says so: the type checkers of the people who use it read its type hints. A test checks that setuptools ships it.
- Docstrings, in numpy style, for everything in the package and in the tools that build it, and tests that every function,
  class and method has one, with its parameters and its result documented.
- A CI job builds the documentation with Sphinx, with the tools of a lock (`.github/requirements/requirements-docs.txt`), and
  a warning fails the build: `stable` waits for it.
- Read the Docs builds the documentation with the Python and the locked tools of the CI job that builds it, and a warning
  fails the build there too.
- A floor for the coverage of the tests, of 98% by lines and branches (`fail_under` in
  `pyproject.toml`), which the report of CI on Python 3.12 enforces: when the coverage rises
  it is raised, and a change that lowers it needs a test, not a lower floor.
- The keyword `vizier_server` of the extinction (`e_params`), with an `mw_model`, for the
  VizieR mirror that the map of Marshall et al. is got from, such as
  `vizier.cfa.harvard.edu`; the mirrors are listed on <https://vizier.cds.unistra.fr>.
- Figures of the age windows, from edges, from nodes and for a bin that is much wider than
  its neighbors, that the documentation of `KernelsDriver` points to: a solid line is the
  weight of a window and a dashed one its profile before the weights of an age are made to
  sum to 1. They are drawn by `docs/make_age_window_figures.py` from the code of the
  windows, and a test checks that they are what the code draws.
- A section of the README on the age windows of the kernels: what they do, how to give them
  for the structures and the field with `k_params`, the keys of an age window, the rule that
  makes the edges the places where two windows hand over, and its figures. The example of
  the README is run by a test through the code that reads it, so that it stays true.
- Figures of the extinction, with the section of the README on it: the steps from a column
  density to the magnitudes, with the parameter of `e_params` that sets each and its
  default; the mesh of triangles of the column densities of the particles, with the
  observer among them and far from them, and the one of the lines of sight of a dust map,
  each with a star inside of a triangle and a star beyond them; and the universal law of
  extinction. They are drawn by `docs/make_extinction_figures.py`
  from the code that they show (the defaults, the interpolator of the lines of sight of a
  map, the universal law), and a test checks that they are what the code draws.
- A section of the README on the extinction: when it runs, what it makes of a column density,
  the keys of `e_params`, how the column density of a star is interpolated from the
  particles and from a dust map (the Delaunay meshes, and what a star beyond them or outside
  of the map gets), and the coefficients of the bands with their references, with two
  examples. The examples are run by a test through the driver, and tests check what the
  section says of the shell of the particles, of the observer, of the outside of the map and
  of the reference extinction of the map.
- The figures of the age windows are in the API reference, in the Notes of the docstring of the constructor of
  `KernelsDriver`, each with a caption and a link to the figure in the repository: where the docstring had their
  addresses in the description of `structures`, it now points to the Notes. The docstring as it is printed
  (`Ananke.display_kernels_docs()`, `help`) shows the captions and the links, and not the pictures. Tests check that
  every figure of a docstring is in its Notes, has an alt text and a caption, and is a file of the documentation.
- The figures of the extinction are in the API reference too, in the Notes of the docstring of the constructor of
  `ExtinctionDriver`: the chain from a column density to a magnitude, the mesh of the particles, the mesh of the lines of
  sight of a dust map and the universal law, each under a paragraph on the parameters that it shows. The entries of
  `q_dust`, `total_to_selective`, `mw_model`, `spherical_interpolation` and `no_extrapolation` point to the Notes.
- The kernels are explained with a figure of how the kernel of a particle is made, from the two balls that EnBiD's
  density of the positions and of the velocities give, scaled by one factor so that the volume of the kernel in phase
  space holds the present-day mass of the particle at the density of both. It is in a new "Kernels" section of "What's
  under the hood" of the README, with the equations, how to give your own kernels or your own estimator, and in the
  Notes of the constructor of `KernelsDriver`, which now say first what a kernel is. The symbols are written as
  formulas (`$k_x$`), which the documentation renders. The figure is drawn by `docs/make_kernel_figures.py` from the
  estimator of the package, run with the densities of a toy particle, and tests redraw it, so that it cannot drift
  from the code.
- A magnitude of the catalog is explained as the sum of four columns, with a figure that follows one magnitude of a toy star
  through the three post-processing steps: the absolute magnitude that Galaxia gives (kept in `<band>_Intrinsic`), the
  distance modulus (`dmod`), the extinction (`A_<band>`) and the drawn error (`<band>_Err`, with the standard deviation in
  `<band>_Sig`). It is the first subsection of "What's under the hood" of the README, which also says in which order the
  steps run, when each of them runs, and how the astrometry has the same columns, with `_Clean` for its value without the
  error. The Notes of `Ananke.run` are laid out around the three steps (what each does, and the columns that it
  makes), then the sum with the figure, where they listed the columns apart from the steps that make them. The figure is drawn by `docs/make_magnitude_figures.py`
  from the three steps themselves, run on a toy star, and tests redraw it, check the names of the columns and of the steps
  against the code, and check what the README says of when the steps run and do not redo what is done.
- A short "Errors" subsection closes "What's under the hood" of the README, after the extinction: what the error model gives, the
  default model of Gaia DR2 with the properties and the ranges that it covers, how to give your own model or to switch it off
  with `err_params`, and that a fuller description is coming. Tests run its examples against the driver and check the
  properties and the ranges against the code of the default model.
- A short "Stars" subsection of "What's under the hood" of the README, between the age windows and the extinction, which says
  in a few lines what Galaxia does with a particle and sends to the under the hood section of the `py-Galaxia-ananke` README for
  the rest. Its figure, a sketch with toy numbers in the style of the figure of the kernels (the stars of a particle in its
  kernel, those of all the particles, and the stars that a survey keeps), is drawn by `docs/make_stars_figures.py` (from no
  code of the package, since the step is Galaxia's), and tests redraw it and check what it shows. The axes of the figure of
  the kernels are labeled $p_x$ and $v_x$.

### Changed

- The versioning statements say that the interface is stable since `1.0.0`: a change that
  breaks it is a new major version, where the changelog and the contributing guide said that
  the major number was still `0` and a minor version could change it. The security policy
  says that security fixes go into the latest release only, and no longer that the package is in
  initial development.
- The two siblings are pinned at `py-EnBiD-ananke` 1.0.0 and `py-Galaxia-ananke` 1.0.0.
  What reaches whoever uses py-ananke, as the changelog of py-Galaxia-ananke tells it:
  **Breaking:** the list of the partition ids of a survey, which the output files held in
  their metadata, is a dataset of its own, `partition_id`, in a new HDF5 group,
  `Partitioning`; a survey parameter that does not exist is refused with a `TypeError`,
  where it used to be ignored; `append_hash` defaults to `True`, where it defaulted to the
  value of `caching`, so the names of the input and of the survey carry the first seven
  characters of their hash; and the isochrones of several photometric systems, `GAIA__DR2`
  among them, are replaced by those of a newer release of the CMD service, so that the
  catalogs they give differ from those of 0.6.0; every HDF5 file of the output has a fourth
  root group, `PhotoSystems`, the legend of the photometric systems (one row for each
  magnitude column of `StarCatalog`), and two more root attributes, `Photometric_system_legend`
  and `Photometric_system_legend_source`, so that a reader that expects exactly three groups
  breaks; the number of neighbours is no longer a parameter of the backend, so the file of the
  kernels is named `<name>_d<dim>_den.ebf`, without it, and the hash of a survey, and the names
  that carry it, change; and a run asks the SVO filter profile service for the filters, once
  for each photometric system, which it did not before (without the network it still works,
  with a warning).
- `fsample` is deprecated in favour of `sampling_factor`, the sampling factor of the whole
  survey: py-Galaxia-ananke still accepts `fsample`, with a warning, and with one
  generation, the default, the two mean the same. The docstrings, the example test and
  the example notebook use `sampling_factor`, and `IntegratedLightDriver` reads the
  sampling factor of the survey from `sampling_factor`.
- **Breaking:** the class `LinearNDInterpolatorExtrapolator` of `ananke.utils`, which
  extrapolates to the nearest neighbour, is named `LinearNDInterpolatorNNExtrapolator`.
- The Marshall et al. 2006 map is queried from VizieR with astroquery (through the server
  of the CfA), where it was queried with pyvo from the registry. The requirements gain
  astroquery, scipy 1.8 or later, and opencv-python 4.9 or later, below 6.
- The source file headers say AGPL v3.0 or later (AGPL-3.0-or-later), as the `COPYRIGHT`
  file and the package metadata do.
- The `CI/CD` workflow is now two: `CI` and `CD`. `stable` is moved forward to a commit
  that passed CI by a fast-forward, the actions are pinned to commit SHAs, and the
  workflows only get the permissions they need. The CD workflow looks up the CI run of
  the tagged commit directly, waits for it up to an hour, and builds with Python 3.12.
- The CD workflow refuses a tag that is not a plain PEP 440 version, and for a release it
  checks that `CHANGELOG.md` has the dated section of that version before anything is
  built or published.
- The CD workflow lists what it built in the summary of the run.
- The install job of CI fetches the siblings, and the C++ backend that py-Galaxia-ananke
  holds, in its checkout, shallow (only the commits this repository pins), instead of
  leaving the installer to clone them whole, and runs Python 3.9 on `ubuntu-22.04`.
- CI installs the tools it uses, ruff and pytest, from the hash-locked requirements: pip
  refuses anything that is not what the lock says. So does the CD workflow with the tools
  that build the package.
- Python 3.9 to 3.14 is supported: the Pythons that the tests of CI run on, where a failure
  holds a release back (it was `>=3.8` with no ceiling); the classifiers name them, so
  that PyPI shows them; and the README says so too, where it said Python above 3.7.12 and
  below 3.11. `python_requires` is `>=3.9,<3.16`: Python 3.15 is allowed and not supported yet.
- Python 3.15 is allowed and not supported yet: the classifiers, the README and the range of Pythons that are
  supported stay at 3.9 to 3.14. It is experimental in CI (`experimental: true` in the matrix of the install job, the only job
  that may fail without holding `stable` back), as two requirements have no release for it: `h5py` has no wheel for it and is
  built from source, and `dill` reads `code.co_lnotab`, which 3.15 removed, and is installed from its git master, at a commit
  that is known to work, where that is fixed. The README says how, the two steps of CI that do it say that they go when a
  release has what is missing, and [issue 18](https://github.com/athob/py-ananke/issues/18) follows them, with [the issue of py-Galaxia-ananke](https://github.com/athob/py-Galaxia-ananke/issues/9):
  3.15 is then supported. The package takes pandas 3 as well (`pandas>=2,<4`, it was `<3`): which one is installed is up to
  vaex 4.20, which requires 3.1 or later on 3.15 and below 3 on the other Pythons.
- The workflow that drafts the JOSS paper follows the example of the JOSS documentation: it
  uploads the PDF as it is (`archive: false`, which `upload-artifact` 7 allows) and uses the
  current versions of `checkout` and `upload-artifact`. It only runs when the paper or the
  workflow changes, or by hand, with a read-only token and its actions pinned to commits
  (the draft action to its `v1.0`).
- The citing instructions of the README follow `CITATION.cff`: the article first, then the
  Zenodo record of py-ananke, with the BibTeX entry of the article.
- The introduction, the installation and the usage of the README are rewritten in plainer
  language. It now says what installing costs (two C++ builds, the tools they need, disk
  space, Unix only), and what to do when the import fails after an installation that seemed
  to work.
- The project genesis in the README tells the earlier work on mock catalogs from
  simulations, and what the first ananke data made possible; it comes after the description
  of the pipeline.
- The roadmap of the README is replaced by a few lines on what comes next, and its sections
  follow the layout of the READMEs of the siblings: citing, dissemination, contributing and
  license are sections of their own.
- The links of the README to papers go to SciX, and none of them ends in /abstract; the
  BibTeX entry of the article is the one that SciX gives, the genesis lists Nikakhtar et al.
  2021 among the works that used the first ananke data, and the Roman program that the
  README mentions has a link.
- The dissemination section of the README links the list of all the papers that cite the
  article, which SciX keeps up to date, next to a selection of papers in a cleaner format,
  with three new ones and a line on what each did with py-ananke; the talks and posters gain
  the Roman Galactic Plane Survey page, a poster at the Cosmic Cartography with Roman
  meeting, and the Roman Infrared Nearby Galaxy Survey application with the five meetings
  that discussed it.
- The warning that the caching mode is experimental is a `UserWarning` and no longer a
  `DeprecationWarning`, which Python does not show by default outside the main script, and
  which says that something will be removed when this says that something may misbehave.
- `Ananke.run` refuses at once, before it does anything, and says where they are given, the
  keywords of Galaxia for the shell and the observer (`r_min`, `r_max`, `rSun0` to `rSun2`,
  `vSun0` to `vSun2`), where it used to fail with a `TypeError` about multiple values for a
  keyword, after the kernels had been estimated and the input and the survey made.
- The module of the extinction coefficients no longer imports `pyvo`, which it has not used
  since the map of Marshall et al. is queried with the Vizier of `astroquery`.
- The universal law of extinction gives not-a-number, with a warning that names the
  wavelengths, outside of its range of 0.3 to 3.33 micron (the ends are in it), where it
  gave 0, as nothing is known there. A band of a photometric system without default
  coefficients that is outside of it, in the ultraviolet or in the mid infrared like the
  bands of WISE, has an extinction and a magnitude that are not-a-number, where its
  magnitude was not extinguished, silently. The warning of the system without coefficients
  says that the universal law is used, which the documentation did not say: it said that
  extinction was filled with not-a-number.
- The map of Marshall et al. is no longer got from a server that is written in the code
  (`vizier.cfa.harvard.edu`): the servers are asked in turn until one gives the map, the
  server that astroquery is configured to use, which can be chosen in the section `[vizier]`
  of `~/.astropy/config/astroquery.cfg`, then the fastest mirror, with an astroquery that
  can find it (0.4.12 and later), then the mirrors that the CDS lists, leaving out those
  that do not respond to a request within three seconds, so that the map can be got while
  the servers of Strasbourg are down, and a server that responds with an error, as they did,
  is not the end of it. A warning says so for each server that could not give the map, and
  when the map is got from another server than the first, a warning says how to ask that one
  first, with the keyword `vizier_server` or the file. When it cannot be got, the error says
  what each server was asked and why, and how to choose another, with the documentation. No
  requirement on astroquery changes.
- The age windows of the kernels are built from bins, with the edges as what a window is
  made around: the window of a bin is the profile of its `kind` placed on the node of the
  bin and scaled so that the profile is 1/2 at the two edges of the bin, so that the edges
  are where two windows hand over to each other, whatever the kind, with a `width` of 1. The
  bins of `edges` have a node at the middle of each, as the documentation said and the code
  did not do, and the bins of `nodes` have their edges at the middle of the nodes, which
  gives the windows that they always gave. A piecewise constant window is exactly its bin,
  `[ei, ei+1)`, for any edges. The weights of a particle are normalized, so that two windows
  that meet at an edge are equal there, and 1/2 each where no other window reaches the edge,
  which is always the case for a hat and a little less for a gaussian, whose tails are never
  0. A hat reaches across an edge as far as the narrower of the two bins at that edge is
  wide, so that a wide bin does not leak into the neighbors of its narrow neighbors, and is
  flat at 1 where its peak would have been; the keyword `reach`, a number above 0 and up to
  1 (1 by default), takes that distance down to a fraction of it, and a piecewise constant
  window ignores it. A callable `kind` is given a coordinate that is 0 along the flat part
  of the window and ±0.5 at the edges of the bin, which was ±0.5 at the middles between
  nodes, and it should be 1/2 there. The structures and the field are given as before.
- The home page of the documentation is the README, included. It was a title and a table of contents, and the README, the
  example notebook and the LICENSE file were pages of their own, made at build time from the links of the README, with the
  `markdown` and `lxml` packages (no longer needed): the table of contents (the example notebook and the API reference) is now
  under the README, whose links to the notebook and to the LICENSE file are addresses on GitHub. The title of the
  documentation no longer says "documentation", which the header of its theme prints.
- A particle whose age is exactly an edge of a piecewise constant window is in the bin above
  the edge, as `numpy.digitize` has it, where it went to the nearest node, and to the lower
  one when both were as near.

### Removed

- The keywords `r_min`, `r_max`, `rSun0`, `rSun1`, `rSun2`, `vSun0`, `vSun1` and `vSun2`,
  and the keys `pos` and `vel` of the dictionary of the observer, are no longer accepted by
  `Ananke`: they raise an error that names what replaces them (the keywords `rshell` and
  `observer`, the keys `pos3` and `vel3`). Galaxia takes the keywords by itself, so they won
  in Galaxia over the shell and the observer of the object, without it knowing, and the
  survey was made around other positions than the extinctions and the observed distances;
  the deprecation warnings that announced some of them were never given to those who used
  them, and were given to those who did not.
- The property `galaxia_isochrones` of `Ananke`, that was replaced by `galaxia_photosystems`
  and announced as deprecated since v0.2.0-beta.
- The private property `Ananke._output`, the private static methods
  `ErrorModelDriver.__missing_default_error_model_for_isochrone` and
  `ExtinctionDriver.__missing_default_extinction_coeff_for_isochrone`, and the private
  method `KernelsDriver._run_enbid`, that were aliases of `Ananke._galaxia_output`, of the
  static methods for the photometric system, and of `KernelsDriver._compute_kernels`, and
  announced as deprecated.
- The requirement on `pyvo`, that nothing in the package uses any more: the map of Marshall
  et al. is queried with the Vizier of `astroquery`, which requires `pyvo` itself, so that
  it stays installed with it.

### Fixed

- The Zenodo record declared the license GPL-3.0-or-later: the package is
  AGPL-3.0-or-later.
- The CI badge of the README pointed at a workflow that no longer exists, and showed the
  branch that CI never runs on: it shows the `CI` workflow on `develop`.
- `CITATION.cff` gave the date of the article as a date where the format expects text.
- The README tells what to do with an installation that has no C++ programs, where it said to run the installation again
  with `--no-cache-dir`: `pip` does nothing for a package that is already installed, so the command has `--force-reinstall`
  too.
- Three tests looked for a bare address (`https://vizier.cds.unistra.fr`, `raw.githubusercontent.com`)
  in a text, which CodeQL reads as an incomplete check of a URL: they look for the words that go
  with it, or use a regular expression.
- The documentation of `Ananke.run`, a line of the README and the example notebook named the column density of
  the catalog `log10_NH`, which is the key of the particles: the catalog has it as `col_NH`, in cm^-2 and not as a
  logarithm. The notebook also lists the columns `{X}_Clean` and `partitionid` of the catalog and the keys
  `partitionid` and `mass` of the particles, says which parameters of `run` are not implemented (it said that some
  are) and has two typos fewer.
- The dummy input of `Ananke.make_dummy_particles_input` draws its column densities with a scatter of 0.2 dex around 1e22
  cm^-2 instead of 1 dex, which gave a few particles an extinction of thousands of magnitudes and more: the example run
  made magnitudes so large that numpy warned of an overflow in the default error model.
- An error model that the driver is told to ignore (`err_params={'ignore': True}`) is no longer checked when the
  driver is made: a photometric system without a default error model no longer warns that it has none, for a model that
  the run does not apply.
- The warnings that a photometric system without a default extinction coefficient function or error model gives (and
  the one of the universal law of extinction for a band outside of its range) are no longer given again by each
  worker of the post-processing: the process that made the function gives them, once.
- A run with a `partitioning_rule` no longer stops when its first generations sampled no star: py-Galaxia-ananke 1.0.0
  leaves the file of a generation without stars only logged, where the redefinition of the partitions failed on it with
  `ValueError: zero-size array to reduction operation maximum which has no identity`. With a small `sampling_factor` the first
  generations sample few stars or none, so that the runs that did not fail had enough sampling for their first generation.
- The helpers of `ananke.utils` force quantities into numpy arrays, because astropy does
  not implement `tolist` for them, and a functionality of scipy's interpolation that scipy
  deprecated is no longer used, which is why scipy 1.8 or later is required.
- The `caching` option reaches the kernels driver.
- The README linked the workflow file that the rename made disappear, and asked contributors
  from a fork for workflow permissions that the workflow now requests itself: its contributing
  paragraph points to the contributing guide instead.
- The README stated the GNU General Public License version 3, where the license is the GNU
  Affero General Public License version 3 or later; it also has a license badge now, and
  names the licenses of the two siblings.
- The acknowledgements of the README link a personal page for Andrew Eden, in place of an
  e-mail address, and the ORCID record of Farnik Nikakhtar, whose link no longer worked.
- A run of the pipeline no longer gives three times the warning of pandas that columns
  cannot be created via a new attribute name. `ananke.utils.RecordingDataFrame` is now the
  class of `galaxia_ananke.utils`, which does not warn, and no longer a copy of an older
  version of it.
- The test that runs the whole pipeline no longer leaves its files in the directory that
  pytest runs from: py-Galaxia-ananke fixes its default directory when it is imported, which
  the other tests do when they are collected, so the test now gives `run` its own directory.
- The tests of the pins no longer ask for the signing key of the user: the git that they run
  does not read the configuration of the user or of the system, which signed the commits and
  the tags that they make in temporary repositories, and a test checks it with a
  configuration that signs everything.
- A query exactly at the center of `LinearNDInterpolatorLOSExtrapolator` (the origin, in
  cartesian coordinates) no longer makes the other queries of its group of lines of sight
  take the miss value, silently: having no direction, it made the cone of the group
  not-a-number, with a warning of invalid values in a division, which left every face of the
  hull out of the search; it is now left out of the cone.
- The extinction pipeline no longer fails with an `UnboundLocalError` on a catalogue that
  already has the column density, the reddening or `A_0` (what a run that stopped leaves)
  and lacks a later quantity: each is made from the one before it, read from the catalogue,
  so that a catalogue that has the first part of what the pipeline makes ends as one that
  has none, and what it already has is used and not made again.
- The prefilter of the hull faces of `LinearNDInterpolatorLOSExtrapolator` no longer leaves
  out of its search the lines of sight that are at the edge of the footprint of a map of
  large distances (thousands of the unit of the map and more), which were silently taken for
  misses: the circle that encloses a group of them is found by OpenCV in float32, whose
  rounding is relative to the coordinates, while the padding that it puts on the radius is a
  fixed 1e-4, so that the circle did not contain its own points. It is now found around the
  mean of the points, and its radius is the distance to the farthest point from its center,
  in float64.
- The universal law of extinction no longer gives a coefficient of 0 for a wavelength of
  exactly 1 micron, where the optical and the infrared laws of Wang and Chen (2019) join and
  give 0.371 and 0.372: both ranges excluded it, and a band at that wavelength was given no
  extinction, silently. The optical range now includes it.
- A particle whose age windows all weigh the `epsilon` of the age window or less is no
  longer given a kernel of exactly 0, silently, which the check that every particle has a
  kernel did not find as it looks for not-a-number: it keeps its largest window. The
  piecewise constant windows now ignore `epsilon` as the documentation says, where an
  `epsilon` of 1 or more left all their particles without a kernel.
- Explicit edges of the age window may be given with the domain boundary at an end (`+inf`,
  and `-inf` in a log scale), as the documentation says: the finiteness of the edges was
  checked before the boundaries were taken out, so that the boundary was refused with a
  message that said that it refused the values other than the boundaries. Infinite values
  anywhere else, and not-a-number, are still refused.
- The error pipeline no longer fails with an `AttributeError` on a pandas frame, as it says
  that it works with: it read `column_names` to know whether to keep a clean copy of a
  property that is not a magnitude, which only a vaex frame has. It reads the names of all
  the columns of either kind of frame, so that the virtual columns of a vaex frame, that its
  columns do not list, are still found.
- An extinction coefficient that is a number, in a dictionary of the numbers of each band or
  returned by a function, is accepted as the type of the coefficients says, and is the same
  for all the stars: it was refused with an `AttributeError` as the code asked of whatever
  was not an array to be a column.
- `extract_parameters_from_docstring` and `extract_notes_from_docstring` give an empty
  string, and no longer fail with an `IndexError`, when there is nothing to extract (a
  selection of parameters that leaves none, a docstring without notes): such a docstring is
  composed without the header that they split at, which would have kept the package from
  being imported with a version of Galaxia whose documentation left it nothing to take.
- The extinction coefficients and the error model can be given as a dictionary on its own,
  as they could in a list: a dictionary was iterated as a list of its keys, and failed with
  an `AttributeError` on the first of them. Their documentation says which forms are
  accepted (a function, a dictionary, or a list of them whose results are merged).
- The universal law of extinction takes one wavelength, as a number or a quantity, and gives
  its coefficient as a number, where it failed with an `IndexError`; and it gives the shape
  of the wavelengths that it is given, whatever it is, where it only handled one dimension.
- A position or a velocity of the observer that does not have the shape (3,), and a range of
  distances `rshell` that does not have the shape (2,), are refused with a `ValueError` that
  says which argument it is and what shape it got, where NumPy failed with an `IndexError`
  about a boolean index.
- The extinction and the error pipelines no longer fail on a band whose extinction, or a
  property whose error, is not-a-number for all the stars of a catalogue (a `ValueError` on
  `pandas` 3, and a star at the position -1 on `pandas` 2, whose `argmax` of such a series
  is -1 with a warning): the check that the value has not already been added takes a star
  that has one, and with none it adds the not-a-number, which gives the same magnitudes or
  properties, that are not-a-number, as before. A partition of faint stars, whose radial
  velocity has no error, was an example.
- The bins of `edges` were not the bins that were asked for when the edges were not as far
  from one another: the node of each bin was solved from the relation that made each edge
  the middle of two nodes, which does not have nodes that increase for all edges (for the
  edges 1, 10 and 11, or for the quantiles of ages, in about one sample in twenty from 9
  edges and more than one in three from 15 for ages that are uniform), so that a particle
  was given, with no error, to the windows of other bins. The relation is gone, and with it
  the need of an error.
- The documentation of `field` said that it was the smooth component, and two places still
  named a `catchall` that no longer exists: `field` is the age window of every particle that
  no structure selects, whatever they are.
- The map of Marshall et al. no longer warns, when it is made, that it cannot merge the key
  `null` of the metadata of its columns (`MergeConflictWarning`): the columns of the bins
  that are stacked each have from VizieR a null value that is not-a-number, which is not
  equal to itself, so that two of them were taken for a conflict. They are the same value,
  and the stacking is told so.
- The documentation of `Ananke` told to call `display_kernel_docs` to find the parameters of
  the kernels, which does not exist: the class method is `display_kernels_docs`. A test
  checks every method that the documentation and the README name.
- The `'linear'` scale of an age window converted the ages of the particles with the natural
  exponential, `exp`, while they are decimal logarithms of years, as Galaxia has them: the
  edges and the nodes that were given in years were compared with numbers that were not
  years. It converts them as 10 to their power, so that on the `'linear'` scale edges and
  nodes are in years. This changes the kernels of a run that used the `'linear'` scale; the
  default `'log'` scale is not affected.
- The figures of the README and of the documentation have no fixed width any more, only
  their proportions, so that they take the width of the page that they are shown in, where
  they stopped at 680 pixels. A test checks it for every figure.
- `IntegratedLightDriver`, the experimental driver behind `Ananke.residuals`, read
  `galaxia_output._mini`, which the output of Galaxia does not have, so that its residual
  distributions failed with an `AttributeError`: it reads `_minit`, the key of the initial
  masses. The residual distributions of all the particles were that of the last one, because
  the functions shared the variables of the loop that made them: each has its own. A
  particle that has no star in the catalogue got a function that was bound to the driver, so
  that it failed when it was called, and the integral of a flux failed with a `TypeError`
  on NumPy 2.4 and later, which no longer convert an array of one number to a scalar: both
  work. The estimate of the distribution of the masses of a particle held more stars than
  it had when its mass range was widened to reach masses beyond it, with numpy 1.26 on
  Python 3.9: points of the same mass were ordered as the sort pleased, and now they stay in
  the order that they were made in. The driver is still experimental: it was not run on a
  real survey.
- Building the package from files that have no git information, such as an archive of a commit
  that no tag names or a copy of the files made without `.git`, failed for want of a date, and so
  did importing a package built from them. The date is that of now when versioneer has none, and
  the version `0+unknown`: releases, which have both, are not affected.
- The type hints of the keyword arguments of `Ananke`, `Observer`, `Universe` and of the drivers
  said that each one is a dictionary: they are now `Any`, as they are. Nothing changes for the
  user.
- The package could not be imported where Python removes the docstrings (`python -OO`): it fills some of
  its docstrings with its defaults when it is imported, and builds its own from those of Galaxia, and
  there were none to fill or to read. A function that has no docstring is now left as it is, and what
  is taken from the docstring of Galaxia is nothing where there is none. A dependency can still fail
  there: `pyvo`, which `astroquery` imports, does.
- When git cannot initialise the submodules of sources that are a git repository, the installation
  stops with an error about git (the command, the directory and its exit status, with what git says
  above) and no longer with an error about a source file of a submodule that is not there. The
  submodules are cloned only when the sources are not a git repository.
- A commit of a submodule that cannot be checked out after the clone is now an error that names
  the commit, and no longer a build from the latest commit of the default branch of the submodule
  without a word.
- A clone of a submodule that fails is now an error that gives the last lines of what git said,
  and no longer goes on to a checkout that fails on a directory that is not there. The error of
  the rate limit of GitHub, which the installation meant to report as an error of the build, now
  is one. The pipe from which the output of the clone is read is closed when it is over.
- A GitHub that cannot be asked for the commit of a submodule to clone (no network, a proxy, a
  certificate, a timeout, a refusal, an answer that is not GitHub's) is now an error of the build
  that says what GitHub answered or what to check, and no longer a bare error of `urllib`.
- Building the wheel from the unpacked sdist (`python -m build`, and pip building from the sdist) runs `setup.py` more than once in the same
  sources, and the later runs no longer clone again the submodules that the first one cloned: a submodule that is already
  cloned is only checked out at the commit that the revision pins. The second clone failed on the folder that was there,
  which the installation did not report before the clone errors above, and the build now stops at it without this.
- The documentation build warned of duplicate section labels, for the License section of the README and the title of the page of
  the LICENSE file: the labels are now made of the name of the page and the title of the section.
- The documentation build gave a warning for the example notebook, whose title was followed by a horizontal rule.
- Statements of the docstrings that the code did not bear out, or that said TODO, are corrected. `Ananke` says that
  `caching` defaults to False, where it said True; that `append_hash` is whether the names of the files of the input end
  with the first 7 characters of the hash of the data, which they do whether or not caching is active, and not only when it
  is, and that it defaults to True (in the constructor and in `run`, with the words of py-Galaxia-ananke). `KernelsDriver`
  says how its `kernels_estimator` is called and what it gives, where it said TODO. `ErrorModelDriver` says that a
  photometric system that has no default error model gets standard deviations of zero, with a warning, where it said
  not-a-number, and documents its `ignore` keyword.
- The first step of the pipeline in the README said that EnBiD estimates the density of the particle in phase space and
  that it gives the kernel from it: EnBiD runs three times, on the positions, on the velocities and on both, and what
  the particle is given is two sizes, one in position and one in velocity.
- `Ananke` says in its docstring that `ngb` defaults to 64, and that it is also given to Galaxia, which records it and
  does not use it.
- The docstrings that `utils.format_docstring` fills in give what they are filled in with by their placeholders, where
  they wrote some of it out: the key `_Err` in `Ananke.run`, and `A_0` and `log10_NH` in `ExtinctionDriver`. The values of
  the placeholders of `Ananke.run` are read from the drivers (the suffixes and prefixes of the columns, `E(B-V)`, `A_0`)
  where they were written a second time, and `dmod` and the number of neighbors have placeholders. A test checks that none
  of these docstrings writes out what it is filled in with.

## [0.6.0] - 2026-08-10

### Changed

- **Breaking:** the submodule `py-Galaxia-ananke` is at its 0.8.0. `Ananke` takes the
  initial mass of the particles under a new key, `massinit`, and `mass` stands for their
  present-day mass; the key of the initial mass in the output catalog is renamed. A script
  that passes only `mass` fails. The output files hold their catalog in a group of the
  HDF5 structure, rather than at its root: whoever reads them directly will not find the
  former flat layout. The release notes warn that these two changes are strongly backward
  incompatible.
- The submodule `py-EnBiD-ananke` is at its 0.3.3, which brings newer mass density
  estimators in 3D and 6D. The kernels of the particles are derived from the mass density,
  where they were derived from the number density, and follow a prescription for the real
  phase-space densities, which uses the 6D densities.

### Added

- `Ananke.particle_initialmasses`, the initial mass of the particles, next to their
  current mass.

## [0.5.0] - 2026-04-15

### Added

- Support of surveys that come out empty: the pipeline goes through instead of failing.
- Metadata in the output files, which `Ananke` updates in the post-processing.
- A `pyproject.toml` that declares the build requirements, a COPYRIGHT file, and a
  copyright notice in every source file.
- A GitHub Actions workflow that publishes to TestPyPI and PyPI.

### Changed

- **Breaking, the release notes say it may be:** the kernels of the particles are given by
  their characteristics, not by density estimates. `DensitiesDriver` is replaced by
  `KernelsDriver`, and `display_density_docs` by `display_kernels_docs`; a later commit of
  the same work adds a warning for backward compatibility.
- The Marshall et al. 2006 extinction map is computed in a cached function when it is
  needed, rather than once when the package is imported.
- The license is the GNU Affero General Public License v3.0, as it should have been from
  the start: the `LICENSE` file and the metadata say AGPL, where they had said GPL v3 or
  later.
- numpy 2 is allowed (`numpy<3`), and the tests of CI run on Python 3.9 to 3.12 where they
  ran on 3.8 to 3.10.

## [0.4.0] - 2025-06-28

### Added

- The package is published on PyPI, and the README says so. Its source was adapted to
  that: the installation takes what was learnt with py-EnBiD-ananke and py-Galaxia-ananke,
  the submodules are used under their new names, `enbid_ananke` and `galaxia_ananke`, and
  building a distribution sets the version of the submodules to their latest publication.
- The installation stops with an error on Windows, which is not supported.

### Changed

- Corrections to the extinction driver, which was made to match the literature of ananke
  more closely.

## [0.3.0] - 2025-05-28

### Added

- Checkpointing, in the package and in both submodules: the work of a run can be cached,
  and the names of the input and of the survey carry a hash.
- The Marshall et al. 2006 extinction map as a choice for the extinction driver, which
  queries it with pyvo, and a new interpolation scheme for the column densities.
- An integrated light driver that helps determine the residual photometry of each parent
  particle: it is experimental, and still in progress.
- A flag that makes `Ananke` skip all the post-processing that follows Galaxia.

### Changed

- The submodules are updated to use their newer features.
- `rho_vel` is optional: Galaxia can work from `rho_pos` alone.
- The article is edited for its publication in the Journal of Open Source Software.

## [0.2.0] - 2024-10-17

### Added

- Documentation, built with Sphinx and published on Read the Docs, and a `CITATION.cff`.
- A `.zenodo.json`, which the Zenodo record is made from.
- The version of the package comes from its git tags, with versioneer.

### Fixed

- A reference of the article (Ferreira et al. 2022), duplicated references, and a typo of
  the acknowledgements, thanks to a first contribution of @warrickball.

## Before 0.2.0

The package was developed from June 2022, with a first tag on 2023-04-07. Its pre-releases
were tagged, and four of them, `v0.0.0-alpha`, `v0.0.1-alpha`, `v0.0.2-beta2` and
`v0.1.0-beta2`, have a GitHub release with no notes but a link. What they hold, as far
as the commits say:

- `v0.0.0-alpha`, 2023-04-07, and `v0.0.1-alpha`, 2023-04-12: the first versions, which
  pull in the two submodules.
- `v0.0.2-alpha`, 2023-07-05: a class for the densities and a module for the extinction,
  with support of the Euclid and JWST systems added to Galaxia, and a call of Galaxia that
  uses an object for each survey.
- `v0.0.2-beta`, 2023-07-05, and `v0.0.2-beta2`, 2023-07-06: compatibility of the Python
  versions, which the package declares to be above 3.7.12, and an extinction that is only
  used when a column density is given.
- `v0.1.0-beta`, 2023-11-23, and `v0.1.0-beta2`, 2023-11-30: the drivers
  (`ErrorModelDriver`, `DensitiesDriver` and `ExtinctionDriver`), type hints in the
  constructors, a CI workflow, the draft of the article, the Gaia DR2 photometric system,
  better I/O support, and the possibility to give one's own phase-space densities. The
  second is a hot fix of the error models and of the extinction.
- `v0.2.0-beta`, 2024-08-16, and `v0.2.0-beta2`, 2024-08-21: the observer's velocity can be
  given; Python 3.8 is the oldest supported, with the versions of numpy, scipy and pandas
  constrained; a universal extinction model (Wang & Chen 2019) is the default for the
  extinction coefficients, with the wavelengths of the instruments pulled from the SVO
  Filter Profile Service, and the zero points that can be queried; the post-processing is
  adapted to the multi-threaded Galaxia; the metadata of the submodules is read at
  installation; the first Sphinx documentation, on Read the Docs.
- `v0.2.0b3`, 2024-09-01: the documentation is built from the README, the docstrings of
  Galaxia and a notebook, a first `CITATION.cff` is added, and so are the first
  functionality test, which pytest runs, and versioneer.

[Unreleased]: https://github.com/athob/py-ananke/compare/v1.0.1...develop
[1.0.1]: https://github.com/athob/py-ananke/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/athob/py-ananke/compare/v0.6.0...v1.0.0
[0.6.0]: https://github.com/athob/py-ananke/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/athob/py-ananke/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/athob/py-ananke/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/athob/py-ananke/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/athob/py-ananke/compare/v0.1.0-beta2...v0.2.0
