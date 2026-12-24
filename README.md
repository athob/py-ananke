# py-ananke

[![PyPI - Version](https://img.shields.io/pypi/v/ananke)](https://pypi.org/project/ananke/)
[![Documentation Status](https://readthedocs.org/projects/py-ananke/badge/?version=latest)](https://py-ananke.readthedocs.io/en/latest/?badge=latest)
[![CI](https://github.com/athob/py-ananke/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/athob/py-ananke/actions/workflows/ci.yml)
[![status](https://joss.theoj.org/papers/357c0445d891fc10e1b0ca4dba1e3cc0/status.svg)](https://joss.theoj.org/papers/357c0445d891fc10e1b0ca4dba1e3cc0)
[![arXiv](https://img.shields.io/badge/arXiv-2312.02268-b31b1b.svg?style=flat)](https://arxiv.org/abs/2312.02268)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.13942954.svg)](https://doi.org/10.5281/zenodo.13942954)
[![License](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18021/badge)](https://www.bestpractices.dev/projects/18021)
[![Slack](https://img.shields.io/badge/slack-chat-green.svg)](https://join.slack.com/t/ananke-users/shared_invite/zt-37wmyn7ki-kmroxUul2W_VdFlEt0qCig)

`py-ananke` turns the star particles of a galaxy simulation into a catalog of individual synthetic stars, with the astrometry and photometry that a given survey would measure. It began as a packaging of the pipeline that [Sanderson et al. (2020)](https://scixplorer.org/abs/2020ApJS..246....6S) built for Gaia, and it now works with other instruments too, among them Euclid, Rubin, JWST, Roman and HST.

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

Python 3.15 is allowed but not supported yet ([issue 18](https://github.com/athob/py-ananke/issues/18) follows what it waits for). To install the package on it, `pip` builds `h5py` from source, which needs the HDF5 library with its headers (the package `libhdf5-dev` on Debian and Ubuntu) and a C compiler, and `dill` has to come from its git master, where `code.co_lnotab` is handled: `pip install git+https://github.com/uqfoundation/dill.git`.

Running a survey needs the network too: Galaxia asks the SVO filter profile service, once for each photometric system, for what it records about the filters. Without the network the run still works, with a warning, and what comes from the service is `NaN` in the output files.

### Troubleshooting installation

If importing the package fails after an installation that seemed to work, or if you install into a second environment, `pip` may have reused a wheel that it built and cached for another environment, where the C++ programs were built. `pip` does nothing for a package that is already installed, so install it again over the installation, with `--no-cache-dir` so that they are built again:

```bash
pip install --no-cache-dir --force-reinstall ananke
```

With `uv`, the same failure has a cause of its own: `uv` builds `py-Galaxia-ananke` in a temporary environment that it deletes afterwards, so the installation completes and the C++ programs are not in the environment that it installs into. Give the path of that environment (the one that `sys.prefix` gives in it) in the environment variable `ANANKE_SYSTEM_PREFIX`, and remove first the wheel that `uv` may have kept from a build for another environment, as it installs a wheel that it kept without building it again:

```bash
uv cache clean galaxia-ananke
ANANKE_SYSTEM_PREFIX=/path/to/environment uv pip install --python /path/to/environment/bin/python ananke
```

The [troubleshooting notes of `py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#troubleshooting-installation) cover the other usual failures: an empty submodule folder, a missing write permission in `sys.prefix`, and where to find the build logs. They also say how far the steps for `uv` were checked. The [README of `py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke#requirements) lists what its build needs.

### Usage

The [example notebook](jupyter/example_notebook.ipynb) walks through a complete run on a dummy set of random particles. Opening it needs Jupyter, which `py-ananke` does not install, because the package itself does not use it: follow the [Project Jupyter instructions](https://jupyter.org/install) to install JupyterLab or Jupyter Notebook. The [documentation](https://py-ananke.readthedocs.io) has the reference of the API.

## What's under the hood

A simulated galaxy has no individual stars: each star particle stands for thousands to millions of them, all with the same age and metallicity. `py-ananke` breaks every particle back into individual stars, then observes them the way a survey would. A run goes through four steps, drawn below and described after the drawing.

![The steps of a py-ananke run: Kernels, Stars, Extinction and Errors, from the star particles and the survey settings to a catalog](docs/source/_static/pipeline.svg)

*The four steps of a run, from the star particles and the survey settings to the catalog. [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) and [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke) wrap the C++ programs of the first two steps; the last two are Python, in `py-ananke`.*

1. **Kernels.** For each particle, [EnBiD](http://ascl.net/1109.012) estimates the density around it from its nearest neighbors (64 by default), in positions, in velocities and in phase space. That gives two kernel sizes, one in position and one in velocity, the scales over which the stars of the particle will be spread. You can also give your own estimator, or your own kernels.
2. **Stars.** [Galaxia](http://ascl.net/1101.007) uses the kernels to place stars around each particle, draws their masses from an initial mass function, and reads their photometry from isochrones at the age and metallicity of the particle. It observes them from the position and velocity of the observer that you give, within the shell of distances you set, and keeps the stars that are inside your color-magnitude limits.
3. **Extinction.** From the hydrogen column density between the observer and each particle, which you provide or which a dust map of the Milky Way gives ([Marshall et al. 2006](https://scixplorer.org/abs/2006A&A...453..635M)), `py-ananke` works out a reddening and an extinction in every band.
4. **Errors.** An instrument error model draws errors on the astrometry and the photometry of each star, and records their standard errors. A default model exists for Gaia DR2, and you can supply your own for any other survey.

What comes out is a table with a row per star: its astrometry, its intrinsic and apparent magnitudes, its extinctions and its errors.

The two C++ programs, EnBiD and a modified version of Galaxia called [Galaxia-ananke](https://github.com/athob/Galaxia-ananke), come wrapped in two packages of their own, [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) and [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke), which are git submodules of this repository. That keeps the C++ out of `py-ananke`, which is pure Python and takes care of the inputs and the outputs.

Galaxia-ananke includes isochrones for several photometric systems, made with the [CMD web interface](http://stev.oapd.inaf.it/cgi-bin/cmd) (the Padova isochrones): HST, Gaia, Euclid, Rubin, JWST and Roman, among others.

### Anatomy of a magnitude

Every magnitude of the catalog is the sum of four numbers, and the catalog keeps each of them in a column of its own, named after the band. The figure follows the G band of Gaia DR2 (`gaia__dr2_g`) for a toy star: another band, or another photometric system, has its columns named in the same way after it.

![The magnitude of a star in four stages, from the absolute magnitude that Galaxia gives to the magnitude with the distance modulus, the extinction and an error drawn from a gaussian, with the column and the post-processing step of each](docs/source/_static/magnitude_anatomy.svg)

*A magnitude from Galaxia to the catalog, with the numbers of a toy star: the numbers are those that the three post-processing steps make of its absolute magnitude, with a distance of 1 kpc, an extinction $A_0$ of 0.75 and an error that is drawn as 0.8 standard deviation.*

- $M$ is the absolute magnitude, which Galaxia reads from its isochrones, and the catalog keeps it in `gaia__dr2_g_Intrinsic`.
- $\mu$ is the distance modulus of the star, which Galaxia makes with the star, in `dmod`.
- $A$ is the extinction in the band, in `A_gaia__dr2_g`: the coefficient of the band times the extinction $A_0$, which the catalog keeps in `A_0`, next to the reddening `E(B-V)` and the column density `col_NH` (see Extinction).
- $\epsilon$ is the error that is drawn for the star, in `gaia__dr2_g_Err`, from a gaussian whose standard deviation $\sigma$ is in `gaia__dr2_g_Sig`.

The column `gaia__dr2_g` is their sum, $m = M + \mu + A + \epsilon$. Galaxia writes it as $M$, and `run` then goes through three post-processing steps, in this order, which its progress messages name. `observed_magnitudes` keeps $M$ in `gaia__dr2_g_Intrinsic` and adds $\mu$. `extinctions` adds $A$, if the particles have a column density `log10_NH` or `e_params` has an `mw_model`: without either there is no dust, and no `A_` column. `error_modeling` adds $\epsilon$, unless `err_params` has `'ignore': True`. With `run(no_post_processing=True)` the magnitude stays the absolute one. A step does not redo what it finds already done, so that a step that stopped part of the way can be run again without a magnitude getting its distance modulus, its extinction or its error twice.

The error model covers the astrometry too, with the same columns: a property such as `dec` has `dec_Sig` and `dec_Err`, and, as it is not a magnitude, `dec_Clean`, which keeps its value without the error, so that `dec` is `dec_Clean` plus `dec_Err`. A magnitude has no `_Clean` column: its value without the error is `gaia__dr2_g_Intrinsic + dmod + A_gaia__dr2_g`.

### Kernels

A kernel is made of two sizes: $k_x$, in kpc, in the space of the positions, and $k_v$, in km/s, in the space of the velocities. They are the scales over which [Galaxia](http://ascl.net/1101.007) spreads the stars of the particle, so they set where the stars are. By default [EnBiD](http://ascl.net/1109.012) makes them in three runs, with the present-day masses $m$ of the particles (not their initial masses) and, for each particle, its `ngb` nearest neighbors (64 by default). How EnBiD turns those neighbors into a density is told in the [What's under the hood](https://github.com/athob/py-EnBiD-ananke#whats-under-the-hood) section of the `py-EnBiD-ananke` README. The first run, on the positions, gives the density $\rho_x$ in the space of the positions, and the second, on the velocities, the density $\rho_v$ in the space of the velocities: each gives the radius of the ball that holds the mass $m$ of the particle at that density, $r_x$ in kpc and $r_v$ in km/s. The third run, on the positions and the velocities together, gives the density $\rho_{xv}$ in phase space, and settles the size of the kernel: the two radii are multiplied by one same factor $f$, which is the one that makes the kernel hold the mass of the particle at that density.

$$
\frac{4}{3}\pi r_x^3 = \frac{m}{\rho_x}, \qquad
\frac{4}{3}\pi r_v^3 = \frac{m}{\rho_v}, \qquad
k_x = f\,r_x, \qquad
k_v = f\,r_v, \qquad
\frac{\pi^3}{6}\,k_x^3 k_v^3 = \frac{m}{\rho_{xv}}
$$

The last equation is what fixes $f$. Its left side is the volume of the kernel, that of the ellipsoid with $k_x$ for its three semi-axes of position and $k_v$ for its three of velocity, in $\text{kpc}^3\,(\text{km/s})^3$, as the density in phase space $\rho_{xv}$ is a mass per such volume.

![How the kernel of a particle is made: the density of its positions and the density of its velocities give two balls, and the density of both rescales them into the kernel](docs/source/_static/kernels_estimation.svg)

*How the kernel of a particle is made, with the numbers of a toy particle: the density of the positions gives a ball of radius $r_x$, that of the velocities a ball of radius $r_v$, and the density of both together, in phase space, scales the two radii by one factor into the sizes $k_x$ and $k_v$ of the kernel. EnBiD is not run to draw it: the figure gives the estimator of the package the densities of the toy particle.*

The kernels are made when they are first needed, which is when the survey runs, and not when the `Ananke` object is made. EnBiD runs once for each structure of `k_params` and for the field, and once for each window of their age windows (see below), so that more groups take more time. `ngb` and the keys of `k_params` that EnBiD takes, which `Ananke.display_EnBiD_docs()` lists, change what it estimates, and the keyword `k_factor` of `run` multiplies every kernel by one same number, 1 by default. To bring your own kernels, put them in the `particles`, which skips the estimation altogether, or give your own estimator, which takes the place of EnBiD:

```python
import numpy as np
import ananke as an

# your own kernels: for each particle, a size in kpc and a size in km/s
particles['kernels'] = np.column_stack([sizes_in_position, sizes_in_velocity])
ananke = an.Ananke(particles, 'my_galaxy', **survey_settings)  # the other settings of the run

# or your own estimator, which is called with the positions (M, 3), the velocities (M, 3) and the masses (M,) of the
# particles of each group, and the ngb of the run, and gives an array of shape (M, 2) with the same two sizes
def kernels_estimator(positions, velocities, masses, ngb, **kwargs):
    return np.tile([0.1, 10.0], (len(masses), 1))  # 0.1 kpc and 10 km/s for every particle

ananke = an.Ananke(particles_without_kernels, 'my_galaxy', k_params={'kernels_estimator': kernels_estimator}, **survey_settings)
```

### Age windows

By default, the kernel of a particle comes from the particles around it in phase space, whatever their ages. **Age windows** condition the kernels on age: the ages are split into bins, each bin has a window that gives every particle a weight, [EnBiD](http://ascl.net/1109.012) runs once for each window on the masses of the particles multiplied by their weights, and each particle gets the average of its kernels, weighted the same way. The kernel of a particle then comes mostly from particles of similar age. The price is one EnBiD run per window, so that more bins take more time.

You choose the windows with `k_params`, for each structure and for the field. `structures` maps a name to a boolean `mask` over the particles and to the `age_window` of those particles. `field` is the age window of every particle that no structure selects, which is all of them when there is no structure. A group without an age window is a single run, with no age conditioning. For example, to cut a halo in three bins of age, and the rest of the galaxy in four bins with soft windows:

```python
import ananke as an

# the ages of the particles are decimal logarithms of years: 9.5 is 3.2 Gyr, and 10 is 10 Gyr
k_params = {'structures': {'halo': {'mask': is_halo,
                                    'age_window': {'edges': [9.5, 10.0]}}},
            'field': {'edges': [8.5, 9.5, 10.0], 'kind': 'hat'}}
ananke = an.Ananke(particles, 'my_galaxy', k_params=k_params, **survey_settings)  # the other settings of the run
```

The keys of an age window are:

- `edges`, the edges between the bins: N edges make N+1 bins, the first up to the first edge and the last from the last edge, with at least 2 edges. An integer gives that many edges at equal-count quantiles of the ages.
- `nodes`, instead of `edges` (the two cannot be given together), the points where the windows peak: the edge between two bins is then at the middle of their two nodes. An integer gives that many nodes at quantiles, and the default is 1, a single bin.
- `kind`, the shape of the windows: `'piecewise_constant'` (the default, hard bins: each particle is in exactly one window), the soft `'hat'` and `'gaussian'`, or a function of your own.
- `reach`, from 0 to 1 and 1 by default, for the soft kinds: how far two windows reach across the edge where they meet, as a fraction of how wide the narrower of the two bins at that edge is. With 1, a hat is 0 beyond that distance, so that a wide bin does not leak into the neighbors of its narrow neighbors; with less, the windows hand over over a shorter stretch centered on the edge, and are flat in between. A piecewise constant window ignores it.
- `width`, `epsilon` and `scale`: how wide the windows are compared with their bins, the weight below which a window is dropped, and the scale of the edges and nodes: `'log'` by default, that of the ages as the particles are given, which are decimal logarithms of years (9.5 is 3.2 Gyr), or `'linear'`, for edges and nodes in years.

Whatever the kind, **the edges are where two windows hand over to each other**. The window of a bin is a profile placed on the node of the bin, which is its middle when you give edges, and scaled so that it is 1/2 at the two edges of the bin. With the default windows, a window is then exactly its bin, from its lower edge up to its upper edge, so that a particle whose age is an edge is in the bin above it.

![Six bins from five edges and their windows, piecewise constant, hat and gaussian: the solid lines are the weights, the dashed lines the profiles before the weights of every age are made to sum to 1](docs/source/_static/age_windows_edges.svg)

*Five edges make six bins. A solid line is the weight of a window, which sums to 1 with the others for every age, and a dashed line is its profile before that, 1/2 at the two edges of its bin. The piecewise constant windows are the bins.*

The weights of an age are made to sum to 1. The two windows that meet at an edge are 1/2 each there, because no other window reaches the edge: that is always so for a hat with the default `width` of 1, whose `reach` stops it as far beyond an edge as the narrower of the two bins at that edge is wide, and a gaussian leaves a little for the others, as its tails are never zero. Where two bins are of very different widths, the window of the wide one is then flat at 1 where its peak would have been, and, with the default `width` of 1, the hat windows sum to 1 on their own, with 2 at the most over any age: a larger `width` makes them overlap more, so that they sum to more than 1 and three or more cover an age, and a smaller one makes them sum to less than 1.

![Hat windows, with a reach of 1 and of 0.5, and gaussian windows of a bin three times wider than its neighbors](docs/source/_static/age_windows_uneven.svg)

*A bin three times wider than its neighbors reaches no further across its edges than they do: the hat is flat at 1 in the middle of the wide bin, and with a `reach` of 0.5 the handing over at each edge is half as long. The gaussian still gives a little weight to all the others.*

With `nodes`, the windows peak where you put them and the edges are the middles between consecutive nodes.

![Four bins from the nodes 0, 1, 3 and 4 and their windows, piecewise constant and hat: the edges are the middles between the nodes](docs/source/_static/age_windows_nodes.svg)

*Four nodes make four bins: the edges, 0.5, 2 and 3.5, are the middles between the nodes 0, 1, 3 and 4, and each window peaks on its node. The solid lines and the dashed lines are those of the figures above.*

The nodes are a way of its own, not the reverse of `edges`: the node that `edges` gives a bin is at the middle of its two edges, and the middles between those nodes are the edges that you gave only when the bins have equal widths. To choose the bins, give `edges`. Every key is documented by the class method `Ananke.display_kernels_docs()`.

### Stars

This step is Galaxia's, and not `py-ananke`'s. For each particle, [Galaxia](http://ascl.net/1101.007) spreads stars over its kernel, draws their masses from an initial mass function and reads their magnitudes from isochrones at the age and metallicity of the particle. It then looks at the stars from the observer that you give and keeps those that are in the shell of distances and inside the color-magnitude limits of the survey.

![What Galaxia does with a particle: it spreads stars over the kernel of the particle, then keeps those that the observer sees in its shell of distances and inside the color-magnitude limits](docs/source/_static/stars_galaxia.svg)

*What Galaxia does with a particle, as a sketch with toy numbers: the stars, larger when they are more massive, are spread over the kernel of the particle, and the survey keeps those that are in the shell of distances around the observer and bright enough.*

How Galaxia does it is described in the [Stellar Population Synthesis](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis) part of the under the hood section of the `py-Galaxia-ananke` README, and what it does with the stars once they are made in its [Output catalogue](https://github.com/athob/py-Galaxia-ananke#output-catalogue) part. The temperature, the luminosity, the gravity and the masses of a star (`teff`, `lum`, `grav`, `mact` and `mtip`) come from the isochrone of the first photometric system that you give: the other systems add magnitudes only.

### Observer and frames

Where you look from, how far you look and in which frame you give the particles decide which stars a run keeps and how its coordinates read.

![The observer and the frames of a run: the input frame, with the particles, the observer and the shell of distances around it, and the output frame, which is the input frame shifted so that the observer is the origin, with the stars of the catalog, for an observer inside the simulated galaxy and for one far from it, and the columns of the catalog](docs/source/_static/observer_frames.svg)

*The observer and the frames of a run, with toy particles and stars. Left, the input frame, seen from its pole: the particles of the simulation, the origin of the frame, and the observer with its velocity and the shell of distances around it. Middle, the output frame, which is the input frame shifted so that the observer is the origin, with the stars of the catalog that are in the shell. The observer can be inside the simulated galaxy, where it is by default (top, with a shell of 4 to 11 kpc), or far from it (bottom, 28 to 46 kpc); the default shell is 0 to 500 kpc. Right, the columns of the catalog.*

**The frame of your input particles.** Give the positions of the particles, in kpc, and their velocities, in km/s, in one Cartesian frame whose origin is the center of the galaxy, and put the observer in it. By default the observer is the Sun of the default Galactocentric frame of `astropy`: on the negative x axis, at about (-8.122, 0, 0.021) kpc, and moving at (12.9, 245.6, 7.78) km/s. The keyword `observer` gives another one: a position of shape (3,), in kpc, or a dictionary with the keys `pos3` and `vel3` for its position and its velocity. A coordinate that you leave out, or give as nan, keeps its default.

**The shell.** The keyword `rshell=[r_min, r_max]` gives the range of distances from the observer, in kpc, 0 and 500 by default. The survey keeps the stars whose distance is greater than `r_min` and not more than `r_max`, and leaves a particle out when no star of its kernel can be in the shell. The survey is of the whole sky, as the other footprints are not implemented yet: to have a footprint, cut the catalog on `glon` and `glat`, or on `ra` and `dec`.

**The frame of the output catalog.** The catalog is relative to the observer: its positions `px`, `py` and `pz` and its velocities `vx`, `vy` and `vz` are those of the stars minus those of the observer, along the axes of your input frame, which are taken as the Galactic ones: x towards the Milky Way galactic center (the longitude 0), y towards the longitude 90 degrees and z towards the north Galactic pole. So rotate a simulation into such a frame before you give it. From these columns `astropy` makes, in this order, the Galactic ones, `glon` (in degrees, from -180 excluded to 180), `glat`, `rad` (the distance, in kpc), the proper motions `mul` and `mub` and the radial velocity `vr`, then the equatorial (ICRS) ones, `ra`, `dec`, `mura` and `mudec`, and the parallax `pi` is `1 / rad`, in milliarcseconds for a distance in kpc. As the velocities are relative to the observer, the proper motions and the radial velocities are those that an observer who moves as you said would measure.

**Reproducibility.** The stars come from the seed `rand_seed` of Galaxia, 17052 by default, which each generation shifts by its number: the same particles and the same seed make the same stars. The errors do not come from it. The error step draws them from the global generator of `numpy`, which `py-ananke` does not seed, so call `np.random.seed(seed)` before `run` to draw the same errors again, with the default of one worker for the post-processing (`max_pp_workers`). The dummy particles of `Ananke.make_dummy_particles_input` are drawn from the same generator.

### Extinction

The extinction step takes the hydrogen column density between the observer and each star, works out the extinction in every band from it, and adds that extinction to the magnitudes. It runs when the particles carry a column density (the key `log10_NH`) or when you ask for a dust map of the Milky Way (`mw_model`), and not otherwise: with neither, the catalog has no extinction and its magnitudes are those of stars without dust. You set it up with `e_params`.

![The extinction from the column density to the magnitudes: the column density of a star is divided by q_dust to give its reddening, multiplied by total_to_selective to give its reference extinction, and multiplied by the coefficient of each band to give the extinction of the band, which is added to the magnitude](docs/source/_static/extinction_chain.svg)

*From a column density to a magnitude: what each step makes, and below it the parameter of `e_params` that sets it, with its default. The column density comes from your particles or from a dust map.*

The column density `col_NH` of a star, in cm^-2 (the hydrogen of its atoms and of its molecules, N_HI + 2 N_H2), becomes its reddening `E(B-V)` when it is divided by `q_dust`, and then its reference extinction `A_0` when that is multiplied by `total_to_selective`. The extinction `A_<band>` of each band is `A_0` multiplied by a coefficient of the band. It is added once to the magnitude of the band, which was the intrinsic magnitude plus the distance modulus, so that a run that stopped and goes on does not add it twice. The catalog has the reddening `E(B-V)`, the reference extinction `A_0` and the extinction `A_<band>` of every band, and the intrinsic magnitudes in the columns suffixed `_Intrinsic`.

For example, with a column density for each of your particles, interpolated in distance and angles around the observer, and the default ratios written out:

```python
import ananke as an

# the decimal logarithm of the hydrogen column density between the observer and each particle, in cm^-2
particles['log10_NH'] = log10_nh
e_params = {'q_dust': 2.5e22,                 # N_H / E(B-V), in cm^-2 per magnitude
            'total_to_selective': 3.1,        # A_V / E(B-V)
            'spherical_interpolation': True}
ananke = an.Ananke(particles, 'my_galaxy', e_params=e_params, **survey_settings)  # the other settings of the run
```

The keys of `e_params` are:

- `q_dust`, the ratio N_H / E(B-V) between the column density and the reddening, 2.5e+22 by default.
- `total_to_selective`, the ratio A_V / E(B-V) between the extinction and the reddening, 3.1 by default.
- `mw_model`, to take the column densities from a dust map of the Milky Way instead of the particles, for example `'Marshall2006'`, the map of Marshall et al. (2006), which is the only one for now.
- `vizier_server`, with an `mw_model`, the mirror of VizieR that the map is got from, such as `'vizier.cfa.harvard.edu'`. By default the server that `astroquery` is configured to use is asked first, and the others in turn if it cannot give the map, with a warning for each that could not.
- `spherical_interpolation`, to interpolate the column densities of the particles along distance, longitude and latitude from the observer, and not in cartesian coordinates, which is the default.
- `no_extrapolation`, to give a column density, and with it an extinction, of nan where the interpolation has no data (beyond the particles, or beyond the last bin of a map and outside of it), instead of extrapolating, which is the default.
- `extinction_coeff`, the coefficients of the bands, which by default are those of the photometric system of each band.

**The column density of your particles.** Give each particle, in the key `log10_NH`, the decimal logarithm of the column density between the observer and itself, in cm^-2. The column density of a star is then interpolated from those of the particles around it, in three steps.

1. The particles of the shell of distances of the run (`rshell`), widened by 10% on each side, are the corners of a mesh of cells that fills the space between them without overlapping: their Delaunay triangulation, made of triangles in the figure below, which is in two dimensions, and of tetrahedra in the three dimensions of the run. The observer is one more corner, with a column density of 0, since it sees no dust: the column density grows from nothing.
2. A star is in one of the cells. Its column density is linear inside of the cell: the average of the column densities of the corners, each weighted by how close the star is to it. The result is continuous from one cell to the next.
3. A star beyond the particles is in no cell. It takes the value where its line of sight, from the observer, leaves the mesh, which is that of the last particles along it. With `no_extrapolation` its column density is nan instead.

![The mesh of triangles that joins particles and an observer, in two cases: the observer among the particles and far from them, each with a star inside of a triangle and a star beyond the particles](docs/source/_static/extinction_particles.svg)

*The mesh of the column densities of the particles, in two dimensions, with the observer among the particles (a survey of the inside of a galaxy) and far from them (a survey of a galaxy nearby). The corners are the observer, with no dust, and the particles. The star inside of the shaded triangle has the weighted average of its three corners, and the star beyond the particles has the value where its line of sight leaves the mesh.*

With `spherical_interpolation` the mesh is made in distance, longitude and latitude from the observer, and not in cartesian coordinates.

**The column density of a dust map.** A dust map of the Milky Way gives the column density along lines of sight instead of at the positions of particles, so it has a scheme of its own. `mw_model='Marshall2006'` takes the three-dimensional map of the inner Galaxy of [Marshall et al. (2006)](https://scixplorer.org/abs/2006A&A...453..635M): a line of sight every 15 arcminutes in the region within 100 degrees of the Galactic center in longitude and within 10 degrees of the Galactic plane in latitude, each with the extinction in bins of distance. It is the catalogue J/A+A/453/635 of VizieR, which a run asks for over the network when it needs it. Its extinction, in the Ks band, is converted to the V band with the universal law of extinction below, and to a column density with `q_dust` and `total_to_selective`, so that the `A_0` of a star is the extinction of the map at its position, whatever the two ratios. When both a map and the `log10_NH` of the particles are given, the map is used. The column density of a star comes in three steps again.

1. The lines of sight are points on the sky, in longitude and latitude, and their Delaunay triangulation makes triangles of three of them. The direction of a star is in one of the triangles, or in none.
2. Along each line of sight the column density goes linearly from 0 at the observer through the bins of the map, and holds the value of its last bin beyond it. At the distance of the star, the column density of the star is the average of those of the three lines of sight of its triangle, each weighted by how close the direction of the star is to it.
3. A star in no triangle, outside of the map, has no dust. With `no_extrapolation` its column density is nan, as it is for a star beyond the last bin of the nearest of the three lines of sight of its triangle.

![The triangles that join the lines of sight of a map on the sky, and the column density along the three lines of sight of the triangle of a star and along its own](docs/source/_static/extinction_sightlines.svg)

*The mesh of the lines of sight of a toy map. On the left, the sky: the star inside of a triangle has the weighted average of its three corners. On the right, the column density along the three lines of sight, and along the star, which is their average: the lines of sight stop at different distances, and the star keeps the last value beyond them, up to a nan beyond the nearest last bin with `no_extrapolation` (the open circle). The star outside of the map has no dust.*

**The coefficients of the bands.** The extinction of a band is `A_0` multiplied by a coefficient that depends on the band, which each photometric system gives its own way. The coefficients of Gaia DR2 come from the [Gaia Collaboration, Babusiaux et al. (2018)](https://scixplorer.org/abs/2018A&A...616A..10G), the paper of the observational Hertzsprung-Russell diagrams of Gaia DR2 (its Table 1 and Equation 1): they are empirical polynomials in the intrinsic color BP-RP of the star and in `A_0` itself, so that a coefficient depends on the star and on how dusty its line of sight is. Every other photometric system uses the universal law of extinction of [Wang and Chen (2019)](https://scixplorer.org/abs/2019ApJ...877..116W), at the effective wavelength of the band. They derived it from red clump stars, with the surveys APOGEE, Gaia DR2, Pan-STARRS1, SDSS, APASS, 2MASS and WISE, as an adjustment of the classical R_V = 3.1 curve in the optical (a polynomial in 1/wavelength, from 0.3 to 1 micron: their Equation 9) and a power law of index 2.07 in the near-infrared (from 1 to 3.33 micron: their Equation 10). It gives `A_lambda / A_V`, so it takes no account of the star. It has nothing to say outside of 0.3 to 3.33 micron: a band beyond it has an extinction of nan, and so magnitudes of nan, with a warning.

![The universal law of extinction against wavelength, from 0.3 to 3.33 micron, with its optical and near-infrared laws and nan outside](docs/source/_static/extinction_universal_law.svg)

*The universal law of extinction: the optical law and the near-infrared law join at 1 micron, and the law is nan outside of 0.3 to 3.33 micron.*

To use other coefficients, give `extinction_coeff` as a function of the catalog that returns a dictionary with the coefficient of each band, or as such a dictionary, whose values are numbers, or arrays with a coefficient for each star, or as a list of them, that are merged, the last one winning for a band. The keys are the names of the bands of the catalog (`ananke.galaxia_catalogue_mag_names`), all of them, and the function is given the columns of the catalog, among them `E(B-V)` and `A_0`. For example, to take the dust from the map of Marshall et al. through a mirror of VizieR of your choice, with coefficients of your own in the bands of Gaia DR2:

```python
e_params = {'mw_model': 'Marshall2006',
            'vizier_server': 'vizier.cfa.harvard.edu',
            'extinction_coeff': {'gaia__dr2_g': 0.85, 'gaia__dr2_gbp': 1.05, 'gaia__dr2_grp': 0.6}}
ananke = an.Ananke(particles, 'my_galaxy', e_params=e_params, **survey_settings)
```

Every key is documented by the class method `Ananke.display_extinction_docs()`.

### Errors

The error step gives the stars the errors that a survey would make on their magnitudes and their astrometry, so that the catalog holds what the survey measures: the true value plus an error that depends on the star.

![The error step, with toy stars: the positions of the stars of a catalog before the step, five of them followed through the three steps, which are the standard deviation that the error model gives each star, the error that is drawn from a bell of that width, and the position with its error, and the columns of the dataset that the steps make](docs/source/_static/error_model.svg)

*The error step, with toy stars. Left, the positions of the stars of a catalog before the step, five of them followed as a to e. Middle, the three steps for their positions: the error model gives each star a standard deviation (here that of the position in the model of Gaia DR2, as a function of the magnitude $G$), an error is drawn for each star from a bell of that width, and it is added to the position, shown with the errors enlarged. Right, the columns that the steps make in the dataset.*

**The error model of `py-ananke`.** In `py-ananke`, an error model is a function of the catalog, a pandas or vaex dataframe with all the columns that the earlier steps made (the apparent magnitudes, with their distance modulus and their extinction, the positions, `teff`, `lum` and the others). It gives the standard deviation $\sigma$ of the error of each property that it covers, as a dictionary by the name of the property, with a number or one value for each star. As the function reads the whole catalog, $\sigma$ can depend on anything of the star: its magnitude, its color, its temperature, its position. A dictionary of numbers or of arrays can stand in for the function, and a list of functions and dictionaries is merged, the last one counting for a property. A model can cover the magnitudes and the astrometric properties of the catalog (`ra`, `dec`, `pi`, `mura`, `mudec` and `vr`, listed with the magnitudes by `Ananke.galaxia_catalogue_mag_and_astrometrics`) and no other property, and a property that it does not cover has no error. A $\sigma$ of nan says that the model does not hold for the star: its property is nan in the catalog, and the star stays in it. Each photometric system can have a default model, which a run uses unless `err_params` gives one; a system that has none has errors of zero on its magnitudes, with a warning.

**The columns of the step.** For each property that the model covers, the step adds `<property>_Sig`, the standard deviation, and `<property>_Err`, the error, which is $\sigma$ times a draw of the standard normal distribution. One draw is made for each star and for each property, so that the errors of two properties are independent, even when the model gives them the same $\sigma$: there is no covariance between them. The error is then added to the property, in its unit (a magnitude in magnitudes, `ra` and `dec` in degrees). The value without the error is the column `<property>_Clean` for a property that is not a magnitude, and `<property>_Intrinsic + dmod + A_<property>` for a magnitude (see "Anatomy of a magnitude"). Nothing is truncated, so a parallax can be negative, and no star is selected again: Galaxia applied the limits of the survey to the magnitudes before the extinction and the errors. The distance `rad` and the Cartesian positions and velocities get no error, and the Galactic columns `glon`, `glat`, `mul` and `mub` are made again from the equatorial ones, so that they carry the errors of `ra`, `dec`, `mura` and `mudec`. The draws come from the global generator of `numpy` (see "Reproducibility" above).

**Existing models in `py-ananke`.** The photometric systems that `py-ananke` has a model for are listed here, and the list will receive updates.

- **Gaia DR2** (`padova/GAIA__DR2`), an approximation based on the papers of the release. It reads the magnitudes `gaia__dr2_g` and `gaia__dr2_grp`, the effective temperature `teff` and the declination `dec`.
  - The magnitudes and the radial velocity follow $\sigma(x) = c_0 + c_1 e^{x / c_2}$, fitted to Table 3 of the release paper ([Gaia Collaboration, Brown et al. 2018](https://scixplorer.org/abs/2018A&A...616A...1G)), with the coefficients below, of $x = G$ for the magnitudes and of $x = G_\text{RVS}$ for the radial velocity. $G_\text{RVS}$ comes from $G$ and $G_\text{RP}$ by the relations of that paper (its equations 2 and 3), and a floor of 0.11 km/s is added in quadrature to the radial velocity.

    | Property | Unit | $c_0$ | $c_1$ | $c_2$ |
    | --- | --- | --- | --- | --- |
    | `gaia__dr2_g` | mag | 0.000214143 | 1.07523e-7 | 1.75147 |
    | `gaia__dr2_gbp` and `gaia__dr2_grp` | mag | 0.00162729 | 2.52848e-8 | 1.25981 |
    | `vr` (with $x = G_\text{RVS}$) | km/s | 0.278939 | 0.0000355589 | 1.10179 |

  - The astrometry (`pi`, `ra`, `dec`, `mura` and `mudec`) follows the median uncertainties of the catalog of Gaia given by magnitude (from $G = 12$ to 21, in mas, and in mas/yr for the proper motions) in Table B.1 of [Lindegren et al. 2018](https://scixplorer.org/abs/2018A&A...616A...2L), interpolated linearly in their logarithm. The standard deviations of `ra` and `dec` are converted to degrees, and that of `ra` is divided by the cosine of the declination of the star, because the `ra_error` of the catalog is that of $\alpha \cos\delta$ (Appendix A of the same paper) and `ra` is an angle along a parallel.
  - The model gives nan outside of the range where it holds: stars with $3 < G < 21$ for the magnitudes and the astrometry, and, for the radial velocity, those with $G_\text{RVS} < 14$ and an effective temperature from 3550 to 6900 K.

**Your own model.** You set the error model up with `err_params`, for any photometric system:

```python
# your own standard deviations, as a dictionary of numbers or of arrays with one for each star,
# or as a function of the stars that returns such a dictionary (or as a list of them, the last one counting for a property)
err_params = {'error_model': {'gaia__dr2_g': 0.01}}
ananke = an.Ananke(particles, 'my_galaxy', err_params=err_params, **survey_settings)

# or no errors at all
ananke = an.Ananke(particles, 'my_galaxy', err_params={'ignore': True}, **survey_settings)
```

A model may cover only some of the properties, but a property that the catalog does not have is refused. Every key is documented by the class method `Ananke.display_errormodel_docs()`.

### Assumptions and limits

What a catalog holds depends on a few choices that a run makes for you. These are the ones to know when you read a catalog, each with the place where it is described.

| Assumption | What it means | Where |
| --- | --- | --- |
| The whole sky | The survey has no footprint: the stars fill a shell of distances around the observer, in every direction. | "Observer and frames", the shell |
| Single, constant stars | No star is a binary and none varies. | "What comes next", below |
| One initial mass function | The masses follow a [Kroupa](https://scixplorer.org/abs/2001MNRAS.322..231K) function from 0.01 to 120 solar masses for every particle, and no keyword changes it. | [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis), step 3 |
| The nearest isochrone | A particle takes the isochrone of the grid point nearest to its age and `feh`, and nothing is interpolated between isochrones. | [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis), step 1 |
| The edge of the grid | A particle outside of the grid takes the isochrone at its edge, with no warning. The grid of Gaia DR2 goes from 4 Myr to 13.2 Gyr in age and from -2.18 to 0.30 in `feh`. | [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis), step 1 |
| One population for each particle | All the stars of a particle have its age, its metallicity and its abundances, and their number is rounded from its mass, not drawn. | [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke#stellar-population-synthesis), steps 2 and 4 |

## Project genesis

[![Gaia mock star survey from FIRE](https://bpb-us-e1.wpmucdn.com/sites.northwestern.edu/dist/6/84/files/2018/06/m12f-lsr1-threecolor-medfilt-crop-50-28irpjo.png)](https://fire.northwestern.edu/ananke/)
*RGB flux map of a synthetic survey of the FIRE-2 simulated galaxy m12f (image credit: [Sanderson et al. 2020](https://scixplorer.org/abs/2020ApJS..246....6S)).*

A cosmological simulation of a galaxy cannot resolve individual stars: its star particles are far too massive. To compare such a simulation with a survey, each particle has to be broken back into stars. [Sanderson et al. (2020)](https://scixplorer.org/abs/2020ApJS..246....6S) did this for the latte suite of FIRE simulations, and built the `ananke` pipeline to make mock Gaia surveys from them. The pipeline estimates phase-space densities with the [`EnLink`](https://scixplorer.org/abs/2009ApJ...703.1061S)/[`EnBiD`](http://ascl.net/1109.012) C++ software and uses them to set the kernels of the particles, which [`Galaxia`](http://ascl.net/1101.007) then takes to generate the stars and their mock photometry from isochrones.

`ananke` was powerful, but hard to install and hard to extend beyond Gaia. `py-ananke` packages it so that it installs with one command, runs from Python, and handles other photometric systems.

The idea of breaking simulation particles into stars is older than `ananke`. [Lowing et al. (2015)](https://scixplorer.org/abs/2015MNRAS.446.2274L) built mock catalogs of the stars of stellar halos from cosmological simulations, keeping the phase-space structure of their parent populations. [Hunt et al. (2015)](https://scixplorer.org/abs/2015MNRAS.450.2132H) turned the particles of an N-body simulation of a Milky-Way-like barred spiral galaxy into mock Gaia observations, with dust extinction and Gaia errors, in their SNAPDRAGONS code. [Grand et al. (2018)](https://scixplorer.org/abs/2018MNRAS.481.1726G) used both approaches to make mock Gaia DR2 catalogs of the Auriga simulations.

The mock Gaia catalogs of Sanderson et al. (2020) have been public for several years. They led to the discovery of a stellar stream ([Necib et al. 2020](https://scixplorer.org/abs/2020NatAs...4.1078N)), to tests of machine-learning methods that infer where stars were born ([Ostdiek et al. 2020](https://scixplorer.org/abs/2020A%26A...636A..75O)), to insights into the formation history of the Milky Way ([Nikakhtar et al. 2021](https://scixplorer.org/abs/2021ApJ...921..106N)), to searches for dark matter subhalos ([Bazarov et al. 2022](https://scixplorer.org/abs/2022A%26C....4100667B)) and to a map of the interstellar dust of the Milky Way ([Miller et al. 2022](https://scixplorer.org/abs/2022arXiv220206797M)). Other groups adapted the pipeline to their own instruments: [Shipp et al. (2023)](https://scixplorer.org/abs/2023ApJ...949...44S) made mock catalogs of DECam photometry for the Dark Energy Survey, and [Nguyen et al. (2024)](https://scixplorer.org/abs/2024ApJ...966..108N) made synthetic Gaia DR3 surveys. Each adaptation took significant effort, which `py-ananke` is designed to remove.

## Development

`py-ananke` is [published in The Journal of Open Source Software](https://joss.theoj.org/papers/10.21105/joss.06234), and the article is also on [arXiv](https://arxiv.org/abs/2312.02268).

What comes next: stellar variability from pulsating stars and binaries, and direct access to isochrone databases such as [Padova](http://stev.oapd.inaf.it/cgi-bin/cmd) or [MIST](https://waps.cfa.harvard.edu/MIST/), both as part of [an approved Roman Cycle I program](https://roman.ipac.caltech.edu/cycle1-approved-programs/19066); more dust models of the Milky Way than [Marshall et al. (2006)](https://scixplorer.org/abs/2006A&A...453..635M), and a way to seed the interpolation of the dust with more than the particles you give; error models beyond Gaia DR2 (you can already supply your own); more choices of kernels, such as anisotropic ones, and of initial mass functions.

## Citing

If you use `py-ananke` in your work, please cite, in this order:

1. The `py-ananke` article ([Thob et al. 2024](https://doi.org/10.21105/joss.06234)): this is the main citation. GitHub's "Cite this repository" button gives it in the usual formats, from [`CITATION.cff`](CITATION.cff).
2. The Zenodo record of `py-ananke` itself ([10.5281/zenodo.13942954](https://doi.org/10.5281/zenodo.13942954)). That DOI stands for all versions of the software; each release also has a DOI of its own on Zenodo, which is the one to cite to name the version you used.

This is the BibTeX entry of the article, as [The SAO/NASA Astrophysics Data System](https://scixplorer.org/abs/2024JOSS....9.6234T/exportcitation/bibtex) lists it:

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
       adsurl = {https://scixplorer.org/abs/2024JOSS....9.6234T},
      adsnote = {Provided by the SAO/NASA Astrophysics Data System}
}
```

## Dissemination

These papers and talks show `py-ananke` at work. SciX keeps the [list of all the papers that cite the `py-ananke` article](https://scixplorer.org/abs/2024JOSS....9.6234T/citations) up to date; below is a selection of those that used the software.

### Papers

- [Gray et al. (2025)](https://scixplorer.org/abs/2025MNRAS.539.1167G), “EDGE: a new model for nuclear star cluster formation in dwarf galaxies”, *Monthly Notices of the Royal Astronomical Society* 539, 1167.
  `py-ananke` made the mock color–magnitude diagram of the simulated dwarf (stars within 400 pc of its center, in the Gaia photometric system), where two main-sequence turn-offs reveal the two stellar populations of its nuclear star cluster.
- [Zhang et al. (2026)](https://scixplorer.org/abs/2026ApJ..1003..101Z), “Reconstructing the Stripping History of the Sagittarius Stream with Neural Networks”, *The Astrophysical Journal* 1003, 101.
  `py-ananke` turned an N-body simulation of the Sagittarius stream into a noisy mock catalog with Gaia-like astrometry and photometry, on which the authors retrained their neural network to check that their result holds up against observational noise.
- [Pearson et al. (2026)](https://scixplorer.org/abs/2026arXiv260900526P), “Extragalactic Stellar Streams in Time-Dependent Cosmological Halos”, [arXiv:2609.00526](https://arxiv.org/abs/2609.00526).
  `py-ananke` mock-observed the FIRE-2 m12m galaxy in Euclid photometry, placed at the distance of Centaurus A, which shows that three of its stellar streams are visible in the Euclid Wide and Deep surveys.
- [Kundu et al. (2026)](https://scixplorer.org/abs/2026arXiv261036056K), “Prospects for Near-Far Constraints on Reionization from Simulated LSST Observations of Milky Way Dwarf Galaxies and Stellar Streams”, [arXiv:2610.36056](https://arxiv.org/abs/2610.36056).
  `py-ananke` generated the mock LSST catalogs, with photometry in the six LSST bands, of the satellites, stellar streams, phase-mixed galaxies and field galaxies around 13 Milky-Way-mass hosts of the FIRE-2 simulations, which the paper releases publicly.

### Talks and posters

`py-ananke` has also been presented at workshops and conferences.

- [`py-ananke_v0.0.2-beta2`](https://github.com/athob/py-ananke/releases/tag/v0.0.2-beta2) was featured at [EAS 2023 in Krakow](https://eas2023programme.kuoni-congress.info/presentation/generating-mock-euclid-and-roman-surveys-of-stellar-halos-of-simulated-nearby-galaxies-using-the-py-ananke-pipeline) as an [e-poster](https://k-poster.kuoni-congress.info/eas-2023/poster/5bf40113-efa9-4bfc-89a5-b67ebd81f7dd).
- [`py-ananke_v0.1.0-beta2`](https://github.com/athob/py-ananke/releases/tag/v0.1.0-beta2) was featured at the [243rd AAS meeting in New Orleans](https://aas.org/meetings/aas243).
- An application of `py-ananke` to the [Roman Galactic Plane Survey](https://science.nasa.gov/mission/roman-space-telescope/galactic-plane-general-astrophysics-survey/) was featured at:
    1. the [Roman@Yerkes workshop on Galactic Science with the Nancy Grace Roman Space Telescope](https://sites.google.com/cfa.harvard.edu/romanyerkes/home),
    2. [EAS 2024 in Padova](https://eas2024programme.kuoni-congress.info/presentation/synthetic-survey-catalogs-for-the-galactic-roman-infrared-plane-survey-grips-using-py-ananke), as an [e-poster](https://k-poster.kuoni-congress.info/eas-2024/poster/749fd8f1-ec4c-4167-911f-914e2215eeab),
    3. the [Challenging Theory with Roman meeting at Caltech](https://conference.ipac.caltech.edu/roman2024/) (see the [recording](https://youtu.be/93hF1ZCDzw8)),
    4. the [2024 IAU GA in Cape Town](https://astronomy2024.org/) (see the [live stream](https://m.youtube.com/watch?v=8R-Wc9tGWcg&t=7218s)),
    5. the New England FOLIAGE (FIRE mOdeLIng & Galaxy Evolution) workshop,
    6. the [245th AAS meeting in National Harbor](https://aas.org/meetings/aas245),
    7. the [Cosmic Cartography with Roman meeting at STScI](https://www.stsci.edu/contents/events/stsci/2025/july/cosmic-cartography-with-roman-advances-in-galaxy-structures-distributions-dark-matter-dark-energy), as a poster.
- An application of `py-ananke` to the [Roman Infrared Nearby Galaxy Survey](https://science.nasa.gov/mission/roman-space-telescope/roman-infrared-nearby-galaxies-survey/) was discussed at:
    1. the [246th AAS meeting in Anchorage](https://aas.org/meetings/aas246),
    2. the [Near-field science with the Roman HLWAS meeting at Caltech](https://web.sas.upenn.edu/dynamics/news/near-field-roman-hlwas/),
    3. the [247th AAS meeting in Phoenix](https://aas.org/meetings/aas247),
    4. the [Empowering Science in the Data-rich Era of Astronomy meeting in Tucson](https://noirlab.edu/science/events/websites/data-rich-astronomy),
    5. the [BUGS2026: Building Galaxies from Scratch II meeting in Heidelberg](https://wwwmpa.mpa-garching.mpg.de/conf/bugs2026/index.html).

## Contributing

You can readily access the code in the [main GitHub repository](https://github.com/athob/py-ananke), as well as its submodules repositories. Bug reports and feature requests go to the [issue tracker](https://github.com/athob/py-ananke/issues), which has a form for each (a problem with one of the two submodules themselves goes to the issues of its own repository). Contributions are welcome: [CONTRIBUTING.md](CONTRIBUTING.md) says how to set up a copy, what the automatic checks do and how releases work, and everyone taking part is expected to follow the [code of conduct](CODE_OF_CONDUCT.md). Please report security problems privately, as described in [SECURITY.md](SECURITY.md).

## License

`py-ananke` is licensed under the [GNU Affero General Public License v3.0 or later](LICENSE): see also [COPYRIGHT](COPYRIGHT). The two siblings that it installs have licenses of their own: [`py-Galaxia-ananke`](https://github.com/athob/py-Galaxia-ananke) is under the same AGPL v3.0 or later, and [`py-EnBiD-ananke`](https://github.com/athob/py-EnBiD-ananke) is under the GNU General Public License v2.0 or later.

## Acknowledgements

Thanks to [Robyn Sanderson (UPenn)](https://live-sas-physics.pantheon.sas.upenn.edu/people/standing-faculty/robyn-sanderson), [Andrew Eden (Florida Tech)](https://andrew-eden.com), [Farnik Nikakhtar (Yale)](https://orcid.org/0000-0002-3641-4366), [Nondh Panithanpaisal (UPenn/Carnegie Observatories)](https://nonsk131.github.io) and [Nicolás Garavito-Camargo (Flatiron CCA)](https://jngaravitoc.github.io/Garavito-Camargo/) for their contributions to this package (the affiliations are those at the time of the work), and to the wider community for its feedback, including the [Galaxy Dynamics @ UPenn group](https://web.sas.upenn.edu/dynamics/) and the participants of the "anankethon" workshops.
