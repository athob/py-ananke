# py-ananke

[![PyPI - Version](https://img.shields.io/pypi/v/ananke)](https://pypi.org/project/ananke/)
[![Documentation Status](https://readthedocs.org/projects/py-ananke/badge/?version=latest)](https://py-ananke.readthedocs.io/en/latest/?badge=latest)
[![CI](https://github.com/athob/py-ananke/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/athob/py-ananke/actions/workflows/ci.yml)
[![status](https://joss.theoj.org/papers/357c0445d891fc10e1b0ca4dba1e3cc0/status.svg)](https://joss.theoj.org/papers/357c0445d891fc10e1b0ca4dba1e3cc0)
[![arXiv](https://img.shields.io/badge/arXiv-2312.02268-b31b1b.svg?style=flat)](https://arxiv.org/abs/2312.02268)
[![DOI](https://zenodo.org/badge/498927304.svg)](https://zenodo.org/badge/latestdoi/498927304)
[![License](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](https://github.com/athob/py-ananke/blob/main/LICENSE)
[![Slack](https://img.shields.io/badge/slack-chat-green.svg)](https://join.slack.com/t/ananke-users/shared_invite/zt-37wmyn7ki-kmroxUul2W_VdFlEt0qCig)

`py-ananke` turns the star particles of a galaxy simulation into a catalog of individual synthetic stars, with the astrometry and photometry that a given survey would measure. It began as a packaging of the pipeline that [Sanderson et al. (2020)](https://ui.adsabs.harvard.edu/abs/2020ApJS..246....6S/abstract) built for Gaia, and it now works with other instruments too, among them Euclid, Rubin, JWST, Roman and HST.

## Getting started

### Installation

`py-ananke` is on PyPI:

```bash
pip install ananke
```

To run the latest release from the repository instead, install from its `main` branch (the `develop` branch holds the work in progress, and you can replace `main` below by any branch):

```bash
pip install git+https://github.com/athob/py-ananke@main
```

You can also clone the repository and install from your copy:

```bash
git clone https://github.com/athob/py-ananke
cd py-ananke
pip install .
```

Then `import ananke` in Python. Installing builds two C++ programs on your machine, which takes some preparation: see the requirements below.

### Requirements

Python 3.9 to 3.14, on a Unix system: Windows is not supported.

Installing `py-ananke` also installs its two siblings, [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) and [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke), and each of them builds a C++ program on your machine: EnBiD, and a modified version of Galaxia called Galaxia-ananke. You need:

- network access, git and `tar`;
- GNU make (4.2 or later) and g++ (8.5 or later);
- a lot of disk space: the Galaxia-ananke repository is about 7.4 GB at the time of writing, mostly isochrone data, and the installation copies that data into a cache directory under `sys.prefix`. Make sure there is room there before you install.

The build takes a few minutes.

### Troubleshooting installation

If importing the package fails after an installation that seemed to work, or if you install into a second environment, `pip` may have reused a wheel that it built and cached for another environment, where the C++ programs were built. Run the installation again with `--no-cache-dir`, so that they are built again:

```bash
pip install --no-cache-dir ananke
```

The [troubleshooting notes of `py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#troubleshooting-installation) cover the other usual failures: an empty submodule folder, a missing write permission in `sys.prefix`, and where to find the build logs. They also say what to do with `uv`. The [README of `py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke#requirements) lists what its build needs.

### Usage

The [example notebook](jupyter/example_notebook.ipynb) walks through a complete run on a dummy set of random particles. Opening it needs Jupyter, which `py-ananke` does not install, because the package itself does not use it: follow the [Project Jupyter instructions](https://jupyter.org/install) to install JupyterLab or Jupyter Notebook. The [documentation](https://py-ananke.readthedocs.io) has the reference of the API.

## What's under the hood

A simulated galaxy has no individual stars: each star particle stands for thousands to millions of them, all with the same age and metallicity. `py-ananke` breaks every particle back into individual stars, then observes them the way a survey would. A run goes through four steps:

1. **Kernels.** For each particle, [EnBiD](http://ascl.net/1109.012) estimates the phase-space density from its nearest neighbors (64 by default). That gives a kernel size, the scale over which the stars of the particle will be spread. You can also give your own estimator.
2. **Stars.** [Galaxia](http://ascl.net/1101.007) uses the kernels to place stars around each particle, draws their masses from an initial mass function, and reads their photometry from isochrones at the age and metallicity of the particle. It observes them from the position and velocity of the observer that you give, within the shell of distances you set, and keeps the stars that are inside your color-magnitude limits.
3. **Extinction.** From the hydrogen column density between the observer and each particle, which you provide or which a dust map of the Milky Way gives ([Marshall et al. 2006](https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/A+A/453/635)), `py-ananke` works out a reddening and an extinction in every band.
4. **Errors.** An instrument error model draws errors on the astrometry and the photometry of each star, and records their standard errors. A default model exists for Gaia DR2, and you can supply your own for any other survey.

What comes out is a table with a row per star: its astrometry, its intrinsic and apparent magnitudes, its extinctions and its errors.

The two C++ programs, EnBiD and a modified version of Galaxia called [Galaxia-ananke](https://github.com/athob/Galaxia-ananke), come wrapped in two packages of their own, [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) and [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke), which are git submodules of this repository. That keeps the C++ out of `py-ananke`, which is pure Python and takes care of the inputs and the outputs.

Galaxia-ananke includes isochrones for several photometric systems, made with the [CMD web interface](http://stev.oapd.inaf.it/cgi-bin/cmd) (the Padova isochrones): HST, Gaia, Euclid, Rubin, JWST and Roman, among others.

## Project genesis

[![Gaia mock star survey from FIRE](https://bpb-us-e1.wpmucdn.com/sites.northwestern.edu/dist/6/84/files/2018/06/m12f-lsr1-threecolor-medfilt-crop-50-28irpjo.png)](https://fire.northwestern.edu/ananke/)
*RGB flux map of a synthetic survey of the FIRE-2 simulated galaxy m12f (image credit: [Sanderson et al. 2020](https://ui.adsabs.harvard.edu/abs/2020ApJS..246....6S/abstract)).*

A cosmological simulation of a galaxy cannot resolve individual stars: its star particles are far too massive. To compare such a simulation with a survey, each particle has to be broken back into stars. [Sanderson et al. (2020)](https://ui.adsabs.harvard.edu/abs/2020ApJS..246....6S/abstract) did this for the latte suite of FIRE simulations, and built the `ananke` pipeline to make mock Gaia surveys from them. The pipeline estimates phase-space densities with the [`EnLink`](https://ui.adsabs.harvard.edu/abs/2009ApJ...703.1061S/abstract)/[`EnBiD`](http://ascl.net/1109.012) C++ software and uses them to set the kernels of the particles, which [`Galaxia`](http://ascl.net/1101.007) then takes to generate the stars and their mock photometry from isochrones.

`ananke` was powerful, but hard to install and hard to extend beyond Gaia. `py-ananke` packages it so that it installs with one command, runs from Python, and handles other photometric systems.

The idea of breaking simulation particles into stars is older than `ananke`. [Lowing et al. (2015)](https://scixplorer.org/abs/2015MNRAS.446.2274L/abstract) built mock catalogs of the stars of stellar halos from cosmological simulations, keeping the phase-space structure of their parent populations. [Hunt et al. (2015)](https://scixplorer.org/abs/2015MNRAS.450.2132H/abstract) turned the particles of an N-body simulation of a Milky-Way-like barred spiral galaxy into mock Gaia observations, with dust extinction and Gaia errors, in their SNAPDRAGONS code. [Grand et al. (2018)](https://scixplorer.org/abs/2018MNRAS.481.1726G/abstract) used both approaches to make mock Gaia DR2 catalogs of the Auriga simulations.

The mock Gaia catalogs of Sanderson et al. (2020) have been public for several years. They led to the discovery of a stellar stream ([Necib et al. 2020](https://doi.org/10.1038/s41550-020-1131-2)), to tests of machine-learning methods that infer where stars were born ([Ostdiek et al. 2020](https://doi.org/10.1051/0004-6361/201936866)), to searches for dark matter subhalos ([Bazarov et al. 2022](https://doi.org/10.1016/j.ascom.2022.100667)) and to a map of the interstellar dust of the Milky Way ([Miller et al. 2022](https://doi.org/10.48550/arXiv.2202.06797)). Other groups adapted the pipeline to their own instruments: [Shipp et al. (2023)](https://doi.org/10.3847/1538-4357/acc582) made mock catalogs of DECam photometry for the Dark Energy Survey, and [Nguyen et al. (2024)](https://doi.org/10.3847/1538-4357/ad35ba) made synthetic Gaia DR3 surveys. Each adaptation took significant effort, which `py-ananke` is designed to remove.

## On-going development

`py-ananke` is now [published in The Journal of Open Source Software](https://joss.theoj.org/papers/10.21105/joss.06234). You can also access the associated [arXiv publication](https://arxiv.org/abs/2312.02268).

### Upcoming updates

We have an exciting roadmap of upcoming updates planned, which we aim to implement prior to or following the submission. Here are some of the planned updates in no particular order:

- **Improving Extinction**: The extinction feature is currently in an experimental state, and we have identified areas for significant improvement. Firstly, while the user can supply their own extinction coefficients Aλ/A0 for any photometric system, only GAIA currently has default coefficients. Future updates will expand the range of default extinction coefficients for different systems. Secondly, the estimation of dust column density maps per particle currently requires user input. Our plan is to incorporate a treatment that directly computes dust column densities from the simulated metal-enriched gas provided by the user.
- **Implementing Error Modelling**: The original `ananke` framework ([Sanderson et al. 2020](https://ui.adsabs.harvard.edu/abs/2020ApJS..246....6S/abstract)) featured error modelling as a significant component. In future updates, we will introduce a framework that allows for the incorporation of simple error models into the pipeline, enhancing the robustness of the generated mock surveys.
- **Interfacing with Isochrone Databases**: `py-ananke` currently includes pre-loaded isochrones for a chosen photometric system (some of which are listed in the introduction section). Our plan is to implement a direct interface with established isochrone databases such as [Padova](http://stev.oapd.inaf.it/cgi-bin/cmd) or [MIST](https://waps.cfa.harvard.edu/MIST/), enabling users to download available photometric systems on-the-fly. Additionally, we aim to develop a framework that allows `py-ananke` to output photometry in a range of commonly used calibration standards.
- **Additional Modularization**: While [`EnBiD`](http://ascl.net/1109.012) serves as the density estimation routine of choice, we plan to expand the options by adding more choices such as [`EnLink`](https://ui.adsabs.harvard.edu/abs/2009ApJ...703.1061S/abstract). Furthermore, we intend to diversify the selection of kernel functions for density estimation and sampling mock stars in phase space, making it possible to utilize anisotropic kernel functions. Additionally, we will enhance the flexibility of `py-ananke` by incorporating a wider range of initial mass functions (IMFs) and allowing mass sampling based on present mass functions, particularly for generating mock stars in globular clusters.
- **Quality of Life Updates**: We are dedicated to enhancing the user experience and overall usability of `py-ananke`. To that end, we will be implementing various quality of life updates, refining the software interface, improving documentation, and streamlining the overall workflow.

These upcoming updates signify our commitment to continuously improve `py-ananke` and address the evolving needs of the community. We encourage users to stay engaged with the project, provide feedback, and contribute to its development as we work towards a more comprehensive and user-friendly tool for generating mock surveys.

### Contributing

You can readily access the code in the [main GitHub repository](https://github.com/athob/py-ananke), as well as its submodules repositories. Bug reports and feature requests go to the [issue tracker](https://github.com/athob/py-ananke/issues), which has a form for each (a problem with one of the two submodules themselves goes to the issues of its own repository). Contributions are welcome: [CONTRIBUTING.md](https://github.com/athob/py-ananke/blob/main/CONTRIBUTING.md) says how to set up a copy, what the automatic checks do and how releases work, and everyone taking part is expected to follow the [code of conduct](https://github.com/athob/py-ananke/blob/main/CODE_OF_CONDUCT.md). Please report security problems privately, as described in [SECURITY.md](https://github.com/athob/py-ananke/blob/main/SECURITY.md).

## `py-ananke` & the community

### License

`py-ananke` is licensed under the [GNU Affero General Public License v3.0 or later](LICENSE): see also [COPYRIGHT](https://github.com/athob/py-ananke/blob/main/COPYRIGHT). The two siblings that it installs have licenses of their own: [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke) is under the same AGPL v3.0 or later, and [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) is under the GNU General Public License v2.0 or later.

### Citing `py-ananke`

If you use `py-ananke` in your work, please cite, in this order:

1. The `py-ananke` article ([Thob et al. 2024](https://doi.org/10.21105/joss.06234)): this is the main citation. GitHub's "Cite this repository" button gives it in the usual formats, from [`CITATION.cff`](https://github.com/athob/py-ananke/blob/main/CITATION.cff).
2. The Zenodo record of `py-ananke` itself ([10.5281/zenodo.13942954](https://doi.org/10.5281/zenodo.13942954)). That DOI stands for all versions of the software; each release also has a DOI of its own on Zenodo, which is the one to cite to name the version you used.

This is the BibTeX entry of the article, as [The SAO/NASA Astrophysics Data System](https://ui.adsabs.harvard.edu/abs/2024JOSS....9.6234T/exportcitation) lists it:

```text
@ARTICLE{2024JOSS....9.6234T,
       author = {{Thob}, Adrien and {Sanderson}, Robyn and {Eden}, Andrew and {Nikakhtar}, Farnik and {Panithanpaisal}, Nondh and {Garavito-Camargo}, Nicol{\'a}s and {Sharma}, Sanjib},
        title = "{Generating synthetic star catalogs from simulated data for next-gen observatories with py-ananke}",
      journal = {The Journal of Open Source Software},
     keywords = {C++, astronomy, galaxies, stars, simulations, mock observations, Jupyter Notebook, Python, Astrophysics - Astrophysics of Galaxies, Astrophysics - Instrumentation and Methods for Astrophysics},
         year = 2024,
        month = oct,
       volume = {9},
       number = {102},
          eid = {6234},
        pages = {6234},
          doi = {10.21105/joss.06234},
archivePrefix = {arXiv},
       eprint = {2312.02268},
 primaryClass = {astro-ph.GA},
       adsurl = {https://ui.adsabs.harvard.edu/abs/2024JOSS....9.6234T},
      adsnote = {Provided by the SAO/NASA Astrophysics Data System}
}
```

### Dissemination

Below, you will find a selection of scientific papers that showcase the potential and capabilities of py-ananke. These papers serve as valuable resources for understanding the practical implementation and impact of py-ananke in various domains.

- Gray et al. 2025, “EDGE: A new model for Nuclear Star Cluster formation in dwarf galaxies”, *Monthly Notices of the Royal Astronomical Society*, Volume 539, Issue 2, May 2025, Pages 1167–1179, [https://doi.org/10.1093/mnras/staf521](https://doi.org/10.1093/mnras/staf521)

`py-ananke` has also been discussed extensively in various workshops and conferences.

- [`py-ananke_v0.0.2-beta2`](https://github.com/athob/py-ananke/releases/tag/v0.0.2-beta2) was featured at [EAS 2023 in Krakow](https://eas2023programme.kuoni-congress.info/presentation/generating-mock-euclid-and-roman-surveys-of-stellar-halos-of-simulated-nearby-galaxies-using-the-py-ananke-pipeline) as an e-poster, check it at [this URL](https://k-poster.kuoni-congress.info/eas-2023/poster/5bf40113-efa9-4bfc-89a5-b67ebd81f7dd).
- [`py-ananke_v0.1.0-beta2`](https://github.com/athob/py-ananke/releases/tag/v0.1.0-beta2) was featured at the [243rd AAS meeting in New Orleans](https://aas.org/meetings/aas243).
- a Nancy Grace Roman Space Telescope Galactic Plane Survey application of `py-ananke` was featured at:
    1. the [Roman@Yerkes workshop on Galactic Science with the Nancy Grace Roman Space Telescope](https://sites.google.com/cfa.harvard.edu/romanyerkes/home),
    2. [EAS 2024 in Padova](https://eas2024programme.kuoni-congress.info/presentation/synthetic-survey-catalogs-for-the-galactic-roman-infrared-plane-survey-grips-using-py-ananke) as an e-poster (available at [this link](https://k-poster.kuoni-congress.info/eas-2024/poster/749fd8f1-ec4c-4167-911f-914e2215eeab)),
    3. the [Challenging Theory with Roman meeting at Caltech](https://conference.ipac.caltech.edu/roman2024/) (recording available at [this link](https://youtu.be/93hF1ZCDzw8)),
    4. the [2024 IAU GA in Cape Town](https://astronomy2024.org/) (live streamed at [this link](https://m.youtube.com/watch?v=8R-Wc9tGWcg&t=7218s)),
    5. the New England FOLIAGE (FIRE mOdeLIng & Galaxy Evolution) workshop,
    6. the [245th AAS meeting in National Harbor](https://aas.org/meetings/aas245).

## Acknowledgements

We extend our sincere gratitude to [Robyn Sanderson (UPenn)](https://live-sas-physics.pantheon.sas.upenn.edu/people/standing-faculty/robyn-sanderson), [Andrew Eden (FloridaTech)](mailto:Andrew%20Eden%20<aeden2019@my.fit.edu>), [Farnik Nikakhtar (Yale)](https://physics.yale.edu/people/farnik-nikakhtar), [Nondh Panithanpaisal (UPenn/CarnegieObs)](https://nonsk131.github.io), and [Nicolas Garavito-Camargo (FlatironCCA)](https://jngaravitoc.github.io/Garavito-Camargo/) for their invaluable contributions and support during the development of this package. Their expertise, guidance, and collaboration have been instrumental in shaping the vision and advancement of this project. We also appreciate the valuable feedback and suggestions provided by the wider community, including the extended [Galaxy Dynamics @ UPenn group](https://web.sas.upenn.edu/dynamics/) and the participants of the "anankethon" workshop, which have significantly contributed to the refinement and enhancement of the package.
