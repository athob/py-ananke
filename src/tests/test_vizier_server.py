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
cannot be got. The server that is asked for is the only one that is asked. Otherwise the servers are asked in turn until one
gives the map: the one that astroquery is configured to use, the fastest mirror (with an astroquery that can find it), and the
mirrors that the CDS lists. Only the query says that a server can give the map: a server that is down can answer a request with
a 404, as those of the CDS did, so that a server that answers is no sign that it works, and the head request that is made to
every server is only there not to wait for those that do not answer at all. No network is used: the servers, what they answer
and what their queries give are made up.
"""
import socket
import urllib.error
from types import SimpleNamespace

import pytest

from ..ananke import _default_extinction_coeff as extinction
from ..ananke._default_extinction_coeff import marshall2006

CONFIGURED = "configured.example.org"
MIRRORS = extinction._VIZIER_MIRRORS


class HTTPError(Exception):
    """What a query of astroquery raises when the server answers with an error (that of requests)."""


class FakeVizier:
    """The service of VizieR as astroquery makes it: it has the server that it asks, the one of the configuration unless it
    is given one, or the fastest when it is asked to find a mirror. What its query gives depends on its server."""
    instances, asked = [], []
    fastest = "fastest.example.org"
    configured = CONFIGURED
    failures = {}                                                    # the error that the query of a server raises
    find_mirror_failure = None                                       # the error that finding a mirror raises
    catalogs = {}                                                    # what the query of a server gives (a table if not here)

    def __init__(self, **keywords):
        self.keywords = keywords
        self.VIZIER_SERVER = keywords.get("vizier_server", FakeVizier.configured)
        if keywords.get("find_mirror"):
            if FakeVizier.find_mirror_failure is not None:
                raise FakeVizier.find_mirror_failure
            self.VIZIER_SERVER = FakeVizier.fastest
        FakeVizier.instances.append(self)

    def get_catalogs(self, name):
        FakeVizier.asked.append(self.VIZIER_SERVER)
        if self.VIZIER_SERVER in FakeVizier.failures:
            raise FakeVizier.failures[self.VIZIER_SERVER]
        return FakeVizier.catalogs.get(self.VIZIER_SERVER, ["a table"])


@pytest.fixture
def servers(monkeypatch):
    """VizieR made up: which servers answer a head request is a set that a test changes, and whether astroquery can find a
    mirror; what the servers are asked, and what they are asked about, is kept."""
    FakeVizier.instances, FakeVizier.asked = [], []
    FakeVizier.failures, FakeVizier.catalogs, FakeVizier.find_mirror_failure = {}, {}, None
    FakeVizier.fastest, FakeVizier.configured = "fastest.example.org", CONFIGURED
    state = SimpleNamespace(answering={CONFIGURED, FakeVizier.fastest, *MIRRORS}, finds_a_mirror=True, probed=[])

    def answers(server, timeout=3.0):
        state.probed.append(server)
        return server in state.answering

    monkeypatch.setattr(extinction.vizier, "Vizier", FakeVizier)
    monkeypatch.setattr(extinction, "_server_answers", answers)
    monkeypatch.setattr(extinction, "_astroquery_finds_a_mirror", lambda: state.finds_a_mirror)
    marshall2006.cache_clear()
    yield state
    marshall2006.cache_clear()


def got(vizier_server=None):
    """The server that gave the catalogue."""
    return extinction._marshall_catalogs(vizier_server)[0]


# -- the choice of the server -------------------------------------------------------------------------------------

def test_the_server_that_is_asked_for_is_the_only_one_that_is_asked_and_it_is_not_probed(servers):
    servers.answering = set()
    assert got("mirror.example.org") == "mirror.example.org"
    assert servers.probed == [] and FakeVizier.asked == ["mirror.example.org"]
    assert FakeVizier.instances[0].keywords == {"columns": ["**"], "row_limit": -1, "vizier_server": "mirror.example.org"}


def test_a_server_that_is_asked_for_and_cannot_give_the_map_is_not_replaced_by_another(servers):
    FakeVizier.failures["mirror.example.org"] = HTTPError("404 Client Error")
    with pytest.raises(RuntimeError, match="mirror.example.org: HTTPError: 404 Client Error"):
        got("mirror.example.org")
    assert FakeVizier.asked == ["mirror.example.org"]


def test_the_server_of_the_configuration_of_astroquery_is_asked_first_and_alone_when_it_gives_the_map(servers):
    assert got() == CONFIGURED
    assert servers.probed == [CONFIGURED] and FakeVizier.asked == [CONFIGURED]
    assert len(FakeVizier.instances) == 1 and "find_mirror" not in FakeVizier.instances[0].keywords
    assert FakeVizier.instances[0].keywords == {"columns": ["**"], "row_limit": -1}


@pytest.mark.parametrize("finds_a_mirror, expected", [(True, "fastest.example.org"), (False, MIRRORS[0])])
def test_a_server_that_answers_a_head_request_and_fails_the_query_is_left_for_the_next_as_those_of_the_cds_did(
        servers, finds_a_mirror, expected):
    # the servers of Strasbourg answered a request, and a query with: 404 Client Error: Not Found for url: .../viz-bin/votable
    servers.finds_a_mirror = finds_a_mirror
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error: Not Found for url: https://x.org/viz-bin/votable")
    assert got() == expected
    assert FakeVizier.asked == [CONFIGURED, expected]


def test_the_mirror_that_astroquery_finds_is_not_asked_again_when_it_is_the_server_that_failed(servers):
    FakeVizier.fastest = CONFIGURED                                         # (the fastest to answer is the one that is down)
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    assert got() == MIRRORS[0]
    assert FakeVizier.asked == [CONFIGURED, MIRRORS[0]]


def test_the_servers_that_do_not_answer_a_head_request_are_not_asked_for_the_map(servers):
    servers.finds_a_mirror, servers.answering = False, {MIRRORS[1]}
    assert got() == MIRRORS[1]
    assert servers.probed == [CONFIGURED, MIRRORS[0], MIRRORS[1]] and FakeVizier.asked == [MIRRORS[1]]


def test_a_server_that_does_not_have_the_catalogue_is_left_for_the_next(servers):
    servers.finds_a_mirror = False
    FakeVizier.catalogs[CONFIGURED], FakeVizier.catalogs[MIRRORS[0]] = [], []
    assert got() == MIRRORS[1] and FakeVizier.asked == [CONFIGURED, MIRRORS[0], MIRRORS[1]]


def test_whatever_a_server_fails_with_the_next_is_asked(servers):
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = TimeoutError("timed out")
    FakeVizier.failures[MIRRORS[0]] = HTTPError("503 Server Error")
    FakeVizier.failures[MIRRORS[1]] = ConnectionError("Network is unreachable")
    assert got() == MIRRORS[2] and FakeVizier.asked == [CONFIGURED, MIRRORS[0], MIRRORS[1], MIRRORS[2]]


def test_the_mirrors_are_asked_in_the_order_of_the_cds_and_the_configured_one_is_not_asked_twice(servers, monkeypatch):
    servers.finds_a_mirror = False
    monkeypatch.setattr(FakeVizier, "configured", MIRRORS[0])                      # (it is one of the mirrors)
    for server in MIRRORS[:-1]:
        FakeVizier.failures[server] = HTTPError("404 Client Error")
    assert got() == MIRRORS[-1]
    assert FakeVizier.asked == list(MIRRORS) and servers.probed == list(MIRRORS)    # (once each, in the order)


def test_a_mirror_that_astroquery_cannot_find_is_left_for_the_mirrors_of_the_cds(servers):
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    FakeVizier.find_mirror_failure = ConnectionError("no mirror answers")
    assert got() == MIRRORS[0] and FakeVizier.asked == [CONFIGURED, MIRRORS[0]]


def test_the_error_names_the_attempt_of_a_mirror_that_astroquery_could_not_find_and_not_the_server_before_it(servers):
    servers.answering = {CONFIGURED}
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    FakeVizier.find_mirror_failure = ConnectionError("no mirror answers")
    with pytest.raises(RuntimeError) as raised:
        got()
    message = str(raised.value)
    assert f"  {CONFIGURED}: HTTPError: 404 Client Error\n" in message
    assert "  the fastest mirror that astroquery finds: ConnectionError: no mirror answers\n" in message
    assert message.count(f"  {CONFIGURED}:") == 1


def test_the_catalogue_is_asked_with_all_its_columns_and_all_its_rows(servers):
    got()
    assert FakeVizier.instances[0].keywords["columns"] == ["**"] and FakeVizier.instances[0].keywords["row_limit"] == -1
    got("x.example.org")
    assert FakeVizier.instances[-1].keywords["columns"] == ["**"] and FakeVizier.instances[-1].keywords["row_limit"] == -1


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


@pytest.mark.parametrize("code", [400, 404, 405, 500, 503])
def test_a_server_that_answers_with_any_error_answers_which_does_not_say_that_it_works(web, code):
    # a 404 is what the servers of the CDS answered while they were down: only the query can say that a server works
    web.outcome = urllib.error.HTTPError("https://x/viz-bin/votable", code, "an error", {}, None)
    assert extinction._server_answers("mirror.example.org") is True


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

def test_when_no_server_gives_the_map_the_error_says_what_each_was_asked_and_how_to_choose_another(servers):
    servers.answering = {CONFIGURED, MIRRORS[1]}
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error: Not Found")
    FakeVizier.failures[MIRRORS[1]] = ConnectionError("Network is unreachable")
    servers.finds_a_mirror = False
    with pytest.raises(RuntimeError) as raised:
        marshall2006()
    message = str(raised.value)
    assert "J/A+A/453/635" in message
    assert f"  {CONFIGURED}: HTTPError: 404 Client Error: Not Found" in message
    assert f"  {MIRRORS[1]}: ConnectionError: Network is unreachable" in message
    assert f"  {MIRRORS[0]}: no answer to a request within 3 seconds" in message
    assert "e_params={'vizier_server': 'vizier.cfa.harvard.edu'}" in message
    assert "vizier_server = vizier.cfa.harvard.edu" in message and "[vizier]" in message
    assert "~/.astropy/config/astroquery.cfg" in message
    assert "https://docs.astropy.org/projects/astroquery/en/latest/configuration.html" in message
    assert "https://vizier.cds.unistra.fr" in message
    assert isinstance(raised.value.__cause__, ConnectionError)                      # (the last error is the cause)


def test_the_error_names_the_server_that_was_asked_for(servers):
    FakeVizier.failures["mirror.example.org"] = TimeoutError("timed out")
    with pytest.raises(RuntimeError, match="mirror.example.org: TimeoutError: timed out"):
        marshall2006("mirror.example.org")


def test_the_error_names_the_mirror_that_astroquery_found_and_not_the_name_of_the_attempt(servers):
    servers.answering = {FakeVizier.fastest}
    FakeVizier.failures[FakeVizier.fastest] = TimeoutError("timed out")
    with pytest.raises(RuntimeError) as raised:
        got()
    assert f"  {FakeVizier.fastest}: TimeoutError: timed out" in str(raised.value)


def test_a_catalogue_that_no_mirror_has_is_an_error_that_says_so(servers):
    servers.finds_a_mirror = False
    for server in (CONFIGURED, *MIRRORS):
        FakeVizier.catalogs[server] = []
    with pytest.raises(RuntimeError, match="LookupError: the catalogue is not in this mirror") as raised:
        got()
    assert isinstance(raised.value.__cause__, LookupError)


def test_a_vizier_that_astroquery_cannot_make_is_an_error_that_says_so(servers, monkeypatch):
    def refuse(**keywords):
        raise TypeError("unexpected keyword")
    monkeypatch.setattr(extinction.vizier, "Vizier", refuse)
    with pytest.raises(RuntimeError, match=r"VizieR as astroquery makes it: TypeError: unexpected keyword") as raised:
        got()
    assert isinstance(raised.value.__cause__, TypeError)


def test_an_error_is_not_kept_and_the_map_is_asked_again_the_next_time(servers):
    servers.finds_a_mirror = False
    for server in (CONFIGURED, *MIRRORS):
        FakeVizier.failures[server] = ConnectionError("down")
    for _ in range(2):
        with pytest.raises(RuntimeError):
            marshall2006()
    assert FakeVizier.asked.count(CONFIGURED) == 2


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


def test_the_documentation_of_the_extinction_says_how_the_server_of_the_map_is_chosen():
    from ..ananke.ExtinctionDriver import ExtinctionDriver
    documentation = " ".join(ExtinctionDriver.__init__.__doc__.split())
    assert "vizier_server : str" in documentation and "~/.astropy/config/astroquery.cfg" in documentation
    assert "https://vizier.cds.unistra.fr" in documentation and "0.4.12" in documentation
    assert "the only one that is asked" in documentation and "cannot give the map" in documentation


if __name__ == '__main__':
    pass
