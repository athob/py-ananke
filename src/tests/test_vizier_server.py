#!/usr/bin/env python
#
# Author: Adrien CR Thob
# Copyright (C) 2026  Adrien CR Thob
#
# This file is part of the py-ananke project,
# <https://github.com/athob/py-ananke>, which is licensed
# under the GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later).
#
# The full copyright notice, including terms governing use, modification,
# and redistribution, is contained in the files LICENSE and COPYRIGHT,
# which can be found at the root of the source code distribution tree:
# - LICENSE <https://github.com/athob/py-ananke/blob/main/LICENSE>
# - COPYRIGHT <https://github.com/athob/py-ananke/blob/main/COPYRIGHT>
#
"""
Tests of how the map of Marshall et al. chooses the VizieR server that it is got from, and of what a user is told when it
cannot be got: the server that is asked for is used as it is, otherwise the one that astroquery is configured to use if it
answers, and if it does not the fastest mirror, with an astroquery that can find it, or the first that answers of the mirrors
that the CDS lists. No network is used: the servers and their answers are made up.
"""
import socket
import urllib.error
from types import SimpleNamespace

import pytest

from ..ananke import _default_extinction_coeff as extinction
from ..ananke._default_extinction_coeff import marshall2006

CONFIGURED = "configured.example.org"
MIRRORS = extinction._VIZIER_MIRRORS


class FakeVizier:
    """The service of VizieR as astroquery makes it: it has the server that it asks, the one of the configuration unless it
    is given one, or the fastest when it is asked to find a mirror."""
    instances = []
    fastest = "fastest.example.org"
    configured = CONFIGURED
    failure = None
    catalogs = None

    def __init__(self, **keywords):
        self.keywords = keywords
        self.VIZIER_SERVER = keywords.get("vizier_server", FakeVizier.configured)
        if keywords.get("find_mirror"):
            self.VIZIER_SERVER = FakeVizier.fastest
        FakeVizier.instances.append(self)

    def get_catalogs(self, name):
        if FakeVizier.failure is not None:
            raise FakeVizier.failure
        return FakeVizier.catalogs if FakeVizier.catalogs is not None else ["a table"]


@pytest.fixture
def servers(monkeypatch):
    """VizieR made up: which servers answer is a set that a test changes, and whether astroquery can find a mirror."""
    FakeVizier.instances, FakeVizier.failure, FakeVizier.catalogs = [], None, None
    state = SimpleNamespace(answering={CONFIGURED, *MIRRORS}, finds_a_mirror=True, asked=[])

    def answers(server, timeout=3.0):
        state.asked.append(server)
        return server in state.answering

    monkeypatch.setattr(extinction.vizier, "Vizier", FakeVizier)
    monkeypatch.setattr(extinction, "_server_answers", answers)
    monkeypatch.setattr(extinction, "_astroquery_finds_a_mirror", lambda: state.finds_a_mirror)
    marshall2006.cache_clear()
    yield state
    marshall2006.cache_clear()


def chosen(vizier_server=None):
    """The server that the VizieR chosen asks, and how it was made."""
    service = extinction._vizier(vizier_server)
    return service.VIZIER_SERVER, service.keywords


# -- the choice of the server -------------------------------------------------------------------------------------

def test_the_server_that_is_asked_for_is_used_as_it_is_without_asking_whether_it_answers(servers):
    servers.answering = set()
    assert chosen("mirror.example.org") == ("mirror.example.org", {"columns": ["**"], "row_limit": -1,
                                                                    "vizier_server": "mirror.example.org"})
    assert servers.asked == []


def test_the_server_of_the_configuration_of_astroquery_is_used_when_it_answers_even_if_a_mirror_could_be_found(servers):
    server, keywords = chosen()
    assert server == CONFIGURED and keywords == {"columns": ["**"], "row_limit": -1}         # (no server, no mirror to find)
    assert servers.asked == [CONFIGURED]


def test_when_the_configured_server_does_not_answer_the_fastest_mirror_is_found_if_astroquery_can_find_it(servers):
    servers.answering = set(MIRRORS)
    server, keywords = chosen()
    assert server == FakeVizier.fastest and keywords["find_mirror"] is True and "vizier_server" not in keywords


def test_when_astroquery_cannot_find_a_mirror_the_first_that_answers_of_the_mirrors_of_the_cds_is_used(servers):
    servers.finds_a_mirror = False
    servers.answering = {MIRRORS[1], MIRRORS[3]}                                               # (not the first, nor the third)
    server, keywords = chosen()
    assert server == MIRRORS[1] and keywords["vizier_server"] == MIRRORS[1] and "find_mirror" not in keywords
    assert servers.asked == [CONFIGURED, MIRRORS[0], MIRRORS[1]]                  # (it stops at the one that answers)


def test_the_mirrors_are_asked_in_the_order_of_the_cds_and_the_configured_server_is_not_asked_twice(servers, monkeypatch):
    servers.finds_a_mirror, servers.answering = False, {MIRRORS[-1]}
    monkeypatch.setattr(FakeVizier, "configured", MIRRORS[0])                                   # (it is one of the mirrors)
    assert chosen()[0] == MIRRORS[-1]
    assert servers.asked == list(MIRRORS)                                                      # (once each, in the order)


def test_when_no_server_answers_the_configured_one_is_given_and_the_query_says_what_went_wrong(servers):
    servers.finds_a_mirror, servers.answering = False, set()
    server, keywords = chosen()
    assert server == CONFIGURED and keywords == {"columns": ["**"], "row_limit": -1}
    assert servers.asked == [CONFIGURED, *MIRRORS]


def test_the_catalogue_is_asked_with_all_its_columns_and_all_its_rows(servers):
    assert chosen()[1]["columns"] == ["**"] and chosen("x.example.org")[1]["row_limit"] == -1


# -- whether a server answers -------------------------------------------------------------------------------------

class Answer:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def web(monkeypatch):
    """What urlopen does: a request is kept, and then it answers, or it raises what a test says."""
    state = SimpleNamespace(requests=[], outcome=Answer())

    def urlopen(request, timeout=None):
        state.requests.append((request, timeout))
        if isinstance(state.outcome, BaseException):
            raise state.outcome
        return state.outcome

    monkeypatch.setattr(extinction.urllib.request, "urlopen", urlopen)
    return state


def test_a_server_that_answers_is_asked_with_a_head_request_for_the_votable_service_within_the_time_given(web):
    assert extinction._server_answers("mirror.example.org", timeout=2.5) is True
    ((request, timeout),) = web.requests
    assert request.get_method() == "HEAD" and request.full_url == "https://mirror.example.org/viz-bin/votable"
    assert timeout == 2.5 and web.outcome.closed


def test_a_server_that_answers_with_an_error_of_the_request_is_there(web):
    web.outcome = urllib.error.HTTPError("https://x/viz-bin/votable", 405, "Method Not Allowed", {}, None)
    assert extinction._server_answers("mirror.example.org") is True


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_a_server_that_answers_with_an_error_of_the_server_is_not_usable(web, code):
    web.outcome = urllib.error.HTTPError("https://x/viz-bin/votable", code, "Server Error", {}, None)
    assert extinction._server_answers("mirror.example.org") is False


@pytest.mark.parametrize("failure", [urllib.error.URLError("Network is unreachable"), socket.timeout("timed out"),
                                     TimeoutError("timed out"), ConnectionRefusedError("refused"), OSError("no route")],
                         ids=["URLError", "socket timeout", "TimeoutError", "refused", "OSError"])
def test_a_server_that_cannot_be_reached_does_not_answer(web, failure):
    web.outcome = failure
    assert extinction._server_answers("mirror.example.org") is False


def test_the_time_to_answer_is_a_few_seconds_by_default_and_not_the_minute_of_astroquery(web):
    extinction._server_answers("mirror.example.org")
    assert web.requests[0][1] == pytest.approx(3.0)


# -- what is said when the map cannot be got ---------------------------------------------------------------------

def test_when_the_map_cannot_be_got_the_error_says_where_it_was_asked_why_and_how_to_choose_another_server(servers):
    FakeVizier.failure = ConnectionError("Network is unreachable")
    with pytest.raises(RuntimeError) as raised:
        marshall2006()
    message = str(raised.value)
    assert f"at {CONFIGURED}" in message and "J/A+A/453/635" in message
    assert "ConnectionError: Network is unreachable" in message
    assert "e_params={'vizier_server': 'vizier.cfa.harvard.edu'}" in message
    assert "vizier_server = vizier.cfa.harvard.edu" in message and "[vizier]" in message
    assert "~/.astropy/config/astroquery.cfg" in message
    assert "https://docs.astropy.org/projects/astroquery/en/latest/configuration.html" in message
    assert "https://vizier.cds.unistra.fr" in message
    assert isinstance(raised.value.__cause__, ConnectionError)                                 # (the cause is kept)


def test_the_error_names_the_server_that_was_asked_for(servers):
    FakeVizier.failure = TimeoutError("timed out")
    with pytest.raises(RuntimeError, match="at mirror.example.org: TimeoutError: timed out"):
        marshall2006("mirror.example.org")


def test_the_error_names_the_mirror_that_was_found(servers):
    servers.answering = set(MIRRORS)
    FakeVizier.failure = TimeoutError("timed out")
    with pytest.raises(RuntimeError, match=f"at {FakeVizier.fastest}"):
        marshall2006()


def test_a_catalogue_that_the_mirror_does_not_have_is_an_error_that_says_so(servers):
    FakeVizier.catalogs = []
    with pytest.raises(RuntimeError, match="LookupError: the catalogue is not in the mirror configured.example.org"):
        marshall2006()


def test_when_no_mirror_can_be_chosen_the_error_says_so(servers, monkeypatch):
    def refuse(vizier_server=None):
        raise ConnectionError("no mirror answers")
    monkeypatch.setattr(extinction, "_vizier", refuse)
    with pytest.raises(RuntimeError, match=r"\(no mirror could be chosen\): ConnectionError: no mirror answers"):
        marshall2006()


def test_an_error_is_not_kept_and_the_map_is_asked_again_the_next_time(servers):
    FakeVizier.failure = ConnectionError("down")
    for _ in range(2):
        with pytest.raises(RuntimeError):
            marshall2006()
    assert len(FakeVizier.instances) == 2


def test_the_extinction_driver_gives_the_server_that_it_is_given_to_the_map(monkeypatch):
    from ..ananke import ExtinctionDriver as driver_module
    from .fakes import FakeAnanke
    asked = []
    monkeypatch.setattr(driver_module, "marshall2006", lambda *args: asked.append(args) or "the map")
    coefficients = {"g": 0.8, "r": 0.6}                                                       # (so that no system is asked)
    with_server = driver_module.ExtinctionDriver(FakeAnanke(), extinction_coeff=coefficients, mw_model="Marshall2006",
                                                 vizier_server="mirror.example.org")
    without = driver_module.ExtinctionDriver(FakeAnanke(), extinction_coeff=coefficients, mw_model="Marshall2006")
    assert with_server.vizier_server == "mirror.example.org" and without.vizier_server is None
    assert with_server._marshall2006 == "the map" and without._marshall2006 == "the map"
    assert asked == [("mirror.example.org",), ()]


def test_the_documentation_of_the_extinction_says_how_to_choose_the_server_of_the_map():
    from ..ananke.ExtinctionDriver import ExtinctionDriver
    documentation = ExtinctionDriver.__init__.__doc__
    assert "vizier_server : str" in documentation and "~/.astropy/config/astroquery.cfg" in documentation
    assert "https://vizier.cds.unistra.fr" in documentation and "0.4.12" in documentation


if __name__ == '__main__':
    pass
