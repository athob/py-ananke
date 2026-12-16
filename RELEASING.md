# Releasing

How a version of py-ananke gets released. It is a short checklist: the
[CD workflow](.github/workflows/cd.yml) does the publishing, and starts when a tag is
pushed.

## Which tag

A tag is `v` followed by a plain [PEP 440](https://peps.python.org/pep-0440/) version.
What happens depends on its kind:

| Tag                                   | Kind        | Published to                                     |
|---------------------------------------|-------------|--------------------------------------------------|
| `v1.0.0`, `v1.0.0.post1`              | release     | TestPyPI and PyPI, then a GitHub release         |
| `v1.0.0a1`, `v1.0.0b1`, `v1.0.0rc0`   | pre-release | TestPyPI only, once CI has passed on the commit  |
| `v1.0.0.dev0`, `v1.0.0rc0.dev1`       | development | TestPyPI only, straight away                     |

Anything else (`v1.0.0-test`, `v1.0.0dev1`, ...) is refused by the first job of the
workflow, so that nothing that is not a clean release can reach PyPI. Development tags
are for trying the pipeline out. TestPyPI refuses a file name it has already seen, even
after deleting it, so every try needs a new number (`.dev1`, `.dev2`, ...).

## What is published

py-ananke is published as an sdist and a wheel, which `python -m build` makes on the
runner. Both are only Python files: nothing is compiled when they are built, and the
wheel is the same for every platform (`py3-none-any`).

The two programs that py-ananke runs are in two packages of their own, `enbid_ananke` and
`galaxia_ananke`, which are the git submodules `py-EnBiD-ananke` and `py-Galaxia-ananke`
of this repository, and which compile EnBiD and the C++ backend of Galaxia on the machine
of the user when they are installed. py-ananke depends on exactly the version that each
submodule has at the tagged commit: building a distribution writes the requirements
`enbid_ananke==X` and `galaxia_ananke==Y` into it, where X and Y are the versions that
versioneer reads in the submodules (the public part: without what follows a `+`).

Two things follow for a release:

- **Each submodule has to sit exactly on a tag.** One or more commits after a tag, the
  version of the submodule is, say, `1.0.0+2.g8a2bfcb`, and its public part is `1.0.0`: the
  requirement would name the tagged version, which is older than the code that is
  pinned. `git submodule status` shows, in brackets, the tag a submodule sits on (with a
  distance and a hash after it when it is past one).
- **Both versions have to be on PyPI** (not only on TestPyPI) before py-ananke is
  released, because pip has to find them to install py-ananke. Without them,
  `pip install ananke` fails with `No matching distribution found for galaxia_ananke==...`
  (or `enbid_ananke`). Publishing the missing version satisfies the requirement: nothing
  has to be released again.

The CD workflow checks both before it publishes anything, in its `pins` job: it reads what
the built distributions require, and fails if a submodule is not exactly on the tag of that
version (read from GitHub), if that version is not on the index the release needs, or, for a
release, if it is not a final version. What is an error depends on the kind of tag:

| Kind        | Each sibling has to be                         | An error?      |
|-------------|------------------------------------------------|----------------|
| release     | exactly on a tag, a final version, on PyPI     | yes            |
| pre-release | exactly on a tag, on TestPyPI or on PyPI       | yes            |
| development | the same, but only reported                    | no (a warning) |

A run by hand reports it as a warning too.

The sdist also holds `.gitmodules` and the `_version.py` in which versioneer wrote the
version and the full revision id of the tagged commit. It does not hold the submodules.
When pip builds from the sdist rather than installing the wheel, the installer first asks
git for them. An sdist is not a git repository, so that fails, and the installer then asks
the GitHub API which commits the tagged revision pins, and clones them. So the tagged
commit, and the commits of the submodules that it pins, have to be on GitHub: pushing the
tag, after the submodules, does it.

The CD workflow checks out the whole history, and does not fetch the submodules itself:
versioneer reads the tags of the repository and of each submodule, and the installer
fetches the submodules whole, tags included. (CI fetches them shallow, which is fine
there, because the requirements of a build from a clone point at the submodules'
directories and do not need their versions.)

## The name on PyPI

The name `ananke` on PyPI belonged to an unrelated project, whose only release, `0.1`,
dates from 2017. PyPI transferred the name to the maintainer of py-ananke after a
[PEP 541 request](https://github.com/pypi/support/issues/4678), and that `0.1` is yanked,
with a reason that says it is the former package. Nothing of it is part of py-ananke.

## Trying the build

To try a change to the build without publishing anything, run the CD workflow by hand:
from the Actions tab, or with `gh workflow run cd.yml --ref BRANCH`. It builds the
distributions, lists them in the summary of the run and keeps them as the
`python-package-distributions` artifact; it publishes nothing, on any branch or tag. The
`pins` job runs too, and only reports: it is the way to see what a release would be told.
GitHub only offers this for a workflow whose trigger is on the default branch, so `main`
has to have it first.

## Steps

1. Everything for the release is on `develop`, and the CI run of that commit is green
   (`stable` then points at it). Both submodules sit on a tag that is on PyPI (see above).
2. In [`CHANGELOG.md`](CHANGELOG.md), turn `## [Unreleased]` into
   `## [1.0.0] - YYYY-MM-DD`, add a new empty `## [Unreleased]` above it, and update the
   links at the bottom of the file (`[Unreleased]` compares the new tag with `develop`;
   `[1.0.0]` compares the previous tag with the new one). Commit it.
3. Optionally try the pipeline first with a pre-release, `v1.0.0rc0`: it goes to TestPyPI
   after CI, and the release itself then only differs by going to PyPI. To see that it
   installs, do it in a clean environment, on a machine that has git, g++ and make,
   network access and the disk space the backend needs:

   ```bash
   pip install --index-url https://test.pypi.org/simple/ \
               --extra-index-url https://pypi.org/simple/ ananke==1.0.0rc0
   ```

4. Tag the commit and push the tag:

   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

5. Move `main` to the released commit: `git switch main && git merge --ff-only v1.0.0
   && git push`.

The workflow then runs these jobs. A job starts only when the jobs it needs have
succeeded, and the two publishing jobs do not wait for each other:

1. **Classify the tag**: the tag has to be a version as above, and for a release
   `CHANGELOG.md` has to have its dated section. This is the reason to write the
   changelog first: nothing is built or published without it.
2. **Build**: for a pre-release, waits for the CI run of the tagged commit to succeed;
   then builds the sdist and the wheel on the runner.
3. **Pins**: the check of the siblings that the build pins (see above).
4. **TestPyPI** and, for a release only, **PyPI**.
5. **GitHub release**, for a release only: its notes are the changelog section, and the
   sdist and the wheel are attached. Zenodo archives the published release and gives
   that version its DOI.

Publishing uses PyPI's trusted publishing, through the `release` environment: no API
token is stored anywhere. The trusted publisher registered on both PyPI and TestPyPI
names the workflow file, `cd.yml`, and that environment.

## Afterwards

- Check the new version on [PyPI](https://pypi.org/project/ananke/), the
  [release](https://github.com/athob/py-ananke/releases) and its
  [Zenodo record](https://doi.org/10.5281/zenodo.13942954) (that DOI resolves to the
  latest version), and that the documentation built on
  [Read the Docs](https://py-ananke.readthedocs.io).

## If it goes wrong

- A tag refused by the first job, or a job that failed before anything was published:
  fix the cause, delete the tag (`git tag -d v1.0.0 && git push --delete origin v1.0.0`)
  and tag again.
- The **Pins** job failed: its messages say which sibling and why, and nothing has been
  published. Fix it (move the submodule to the commit of the tag, or release the sibling
  first), delete the tag and tag again. If it says that it cannot reach an index or GitHub,
  that says nothing about the pins: use **Re-run failed jobs**.
- A job that failed after the file reached TestPyPI or PyPI: do not tag again, as those
  services never accept the same file twice. Use **Re-run failed jobs** on the run in the
  Actions tab, which only repeats what did not succeed. If the file itself was wrong,
  release a new version instead (`v1.0.0.post1`, or the next one).
- A GitHub release created by hand before the workflow got there is completed by it (its
  notes and files are replaced), not refused.
- An installation from the sdist that fails with `GitHub API rate limit exceeded`: the
  installer asks the API without a token, which allows few requests per hour for an
  address, so a shared network can run out. Waiting is the remedy.
