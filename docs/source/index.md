<!-- markdownlint-disable MD041 -->

% The home page is the README, included: to change what it says, edit the README and not this file. The relative links of the README
% are made absolute, and its images get the class dark-light, where the include is, when the page is read (`put_readme_in_home_page` in conf.py), so the include has to stay as it is.
% (markdownlint is told not to expect a heading on the first line: the heading comes with the include.)

```{include} ../../README.md
```

```{toctree}
:hidden:
:maxdepth: 2
:caption: Contents:

example_notebook.ipynb
reference.rst
```
