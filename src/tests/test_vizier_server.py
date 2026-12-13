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
import io
import pathlib
import socket
import urllib.error
import warnings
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
    """The server that gave the catalogue, when nothing is said: a warning is an error."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return extinction._marshall_catalogs(vizier_server)[0]


def got_and_said(vizier_server=None):
    """The server that gave the catalogue, and what was warned, in order, with the category of each."""
    with warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        server = extinction._marshall_catalogs(vizier_server)[0]
    assert all(issubclass(warning.category, UserWarning) for warning in warned)
    return server, [str(warning.message) for warning in warned]


def failed_and_said(vizier_server=None):
    """The error that was raised when no server gave the catalogue, and what was warned before it."""
    with warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        with pytest.raises(RuntimeError) as raised:
            extinction._marshall_catalogs(vizier_server)
    return raised.value, [str(warning.message) for warning in warned]


# -- the choice of the server -------------------------------------------------------------------------------------

def test_the_server_that_is_asked_for_is_the_only_one_that_is_asked_and_it_is_not_probed(servers):
    servers.answering = set()
    assert got("mirror.example.org") == "mirror.example.org"                        # (and nothing is said)
    assert servers.probed == [] and FakeVizier.asked == ["mirror.example.org"]
    assert FakeVizier.instances[0].keywords == {"columns": ["**"], "row_limit": -1, "vizier_server": "mirror.example.org"}


def test_a_server_that_is_asked_for_and_cannot_give_the_map_is_not_replaced_by_another_and_the_error_says_it(servers):
    FakeVizier.failures["mirror.example.org"] = HTTPError("404 Client Error")
    error, said = failed_and_said("mirror.example.org")
    assert "mirror.example.org: HTTPError: 404 Client Error" in str(error)
    assert FakeVizier.asked == ["mirror.example.org"] and said == []                # (no next server to say that it is tried)


def test_the_server_of_the_configuration_of_astroquery_is_asked_first_and_alone_when_it_gives_the_map(servers):
    assert got() == CONFIGURED                                                      # (and nothing is said)
    assert servers.probed == [CONFIGURED] and FakeVizier.asked == [CONFIGURED]
    assert len(FakeVizier.instances) == 1 and "find_mirror" not in FakeVizier.instances[0].keywords
    assert FakeVizier.instances[0].keywords == {"columns": ["**"], "row_limit": -1}


@pytest.mark.parametrize("finds_a_mirror, expected", [(True, "fastest.example.org"), (False, MIRRORS[0])])
def test_a_server_that_answers_a_head_request_and_fails_the_query_is_left_for_the_next_as_those_of_the_cds_did(
        servers, finds_a_mirror, expected):
    # the servers of Strasbourg answered a request, and a query with: 404 Client Error: Not Found for url: .../viz-bin/votable
    servers.finds_a_mirror = finds_a_mirror
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error: Not Found for url: https://x.org/viz-bin/votable")
    server, said = got_and_said()
    assert server == expected and FakeVizier.asked == [CONFIGURED, expected]
    assert len(said) == 2                                                           # (the server that failed, and the advice)
    assert said[0].startswith(f"VizieR at {CONFIGURED} could not give the map of Marshall et al. (2006)")
    assert "HTTPError: 404 Client Error: Not Found for url: https://x.org/viz-bin/votable" in said[0]
    assert said[0].endswith("; the next server is tried")


def test_the_mirror_that_astroquery_finds_is_not_asked_again_when_it_is_the_server_that_failed(servers):
    FakeVizier.fastest = CONFIGURED                                         # (the fastest to answer is the one that is down)
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    server, said = got_and_said()
    assert server == MIRRORS[0] and FakeVizier.asked == [CONFIGURED, MIRRORS[0]]
    assert len(said) == 2 and CONFIGURED in said[0]                                 # (it is said once)


def test_the_servers_that_do_not_answer_a_head_request_are_not_asked_for_the_map_and_each_is_said(servers):
    servers.finds_a_mirror, servers.answering = False, {MIRRORS[1]}
    server, said = got_and_said()
    assert server == MIRRORS[1]
    assert servers.probed == [CONFIGURED, MIRRORS[0], MIRRORS[1]] and FakeVizier.asked == [MIRRORS[1]]
    assert said[:2] == [f"VizieR at {server_} did not answer a request within 3 seconds, so that the map of Marshall et al. "
                        f"(2006) was not asked of it; the next server is tried" for server_ in (CONFIGURED, MIRRORS[0])]
    assert len(said) == 3


def test_a_server_that_does_not_have_the_catalogue_is_left_for_the_next_and_it_is_said(servers):
    servers.finds_a_mirror = False
    FakeVizier.catalogs[CONFIGURED], FakeVizier.catalogs[MIRRORS[0]] = [], []
    server, said = got_and_said()
    assert server == MIRRORS[1] and FakeVizier.asked == [CONFIGURED, MIRRORS[0], MIRRORS[1]]
    assert said[:2] == [f"VizieR at {server_} does not have the catalogue J/A+A/453/635 of the map of Marshall et al. (2006); "
                        f"the next server is tried" for server_ in (CONFIGURED, MIRRORS[0])]


def test_whatever_a_server_fails_with_the_next_is_asked_and_what_it_failed_with_is_said(servers):
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = TimeoutError("timed out")
    FakeVizier.failures[MIRRORS[0]] = HTTPError("503 Server Error")
    FakeVizier.failures[MIRRORS[1]] = ConnectionError("Network is unreachable")
    server, said = got_and_said()
    assert server == MIRRORS[2] and FakeVizier.asked == [CONFIGURED, MIRRORS[0], MIRRORS[1], MIRRORS[2]]
    assert "TimeoutError: timed out" in said[0] and "HTTPError: 503 Server Error" in said[1]
    assert "ConnectionError: Network is unreachable" in said[2] and len(said) == 4


def test_the_mirrors_are_asked_in_the_order_of_the_cds_and_the_configured_one_is_not_asked_twice(servers, monkeypatch):
    servers.finds_a_mirror = False
    monkeypatch.setattr(FakeVizier, "configured", MIRRORS[0])                      # (it is one of the mirrors)
    for server in MIRRORS[:-1]:
        FakeVizier.failures[server] = HTTPError("404 Client Error")
    server, said = got_and_said()
    assert server == MIRRORS[-1]
    assert FakeVizier.asked == list(MIRRORS) and servers.probed == list(MIRRORS)    # (once each, in the order)
    assert len(said) == len(MIRRORS)                                                # (the failures, and the advice)


def test_a_mirror_that_astroquery_cannot_find_is_left_for_the_mirrors_of_the_cds_and_it_is_said(servers):
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    FakeVizier.find_mirror_failure = ConnectionError("no mirror answers")
    server, said = got_and_said()
    assert server == MIRRORS[0] and FakeVizier.asked == [CONFIGURED, MIRRORS[0]]
    assert said[1] == ("The fastest mirror that astroquery finds could not give the map of Marshall et al. (2006), the "
                       "catalogue J/A+A/453/635: ConnectionError: no mirror answers; the next server is tried")


def test_the_catalogue_is_asked_with_all_its_columns_and_all_its_rows(servers):
    got()
    assert FakeVizier.instances[0].keywords["columns"] == ["**"] and FakeVizier.instances[0].keywords["row_limit"] == -1
    got("x.example.org")
    assert FakeVizier.instances[-1].keywords["columns"] == ["**"] and FakeVizier.instances[-1].keywords["row_limit"] == -1


# -- what is said when the map is got from another server ----------------------------------------------------------

def test_when_the_map_is_got_from_another_server_the_last_thing_that_is_said_is_how_to_ask_that_one_first(servers):
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    server, said = got_and_said()
    assert server == MIRRORS[0]
    advice = said[-1]
    assert advice.startswith(f"The 3D extinction map of Marshall et al. (2006) was got from VizieR at {MIRRORS[0]}, and not "
                             f"from {CONFIGURED}, the server that astroquery is configured to use.")
    assert f"e_params={{'vizier_server': '{MIRRORS[0]}'}} of Ananke" in advice                    # (the server that worked)
    assert f"vizier_server = {MIRRORS[0]} in the section [vizier] of the file ~/.astropy/config/astroquery.cfg" in advice
    assert "https://docs.astropy.org/projects/astroquery/en/latest/configuration.html" in advice


def test_the_advice_is_the_same_whether_the_map_came_after_a_server_that_failed_or_that_did_not_answer(servers):
    servers.finds_a_mirror, servers.answering = False, {MIRRORS[0]}
    advice = got_and_said()[1][-1]
    assert f"was got from VizieR at {MIRRORS[0]}, and not from {CONFIGURED}" in advice and "e_params" in advice


def test_nothing_is_advised_when_the_first_server_gives_the_map_nor_when_the_server_was_asked_for(servers):
    FakeVizier.failures["mirror.example.org"] = HTTPError("404 Client Error")
    assert got_and_said()[1] == []                                                   # (the configured server gives it)
    FakeVizier.failures.clear()
    assert got_and_said("mirror.example.org")[1] == []                               # (the server that was asked for gives it)


def test_every_warning_is_a_user_warning_and_a_warning_that_is_an_error_is_not_a_server_that_failed(servers):
    # (warnings that are errors are what some pipelines ask for: they have to stop the run, not be taken for a failure of the
    # server of the first attempt that would make the next one be tried)
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        with pytest.raises(UserWarning, match=f"VizieR at {CONFIGURED} could not give the map"):
            extinction._marshall_catalogs()
    assert FakeVizier.asked == [CONFIGURED]                                          # (and no other server is asked)


def test_the_advice_that_is_an_error_stops_the_run_and_is_not_taken_for_a_server_that_failed(servers):
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                                  # (what is said of the failures is not an error)
        warnings.filterwarnings("error", message="The 3D extinction map of Marshall")
        with pytest.raises(UserWarning, match=f"was got from VizieR at {MIRRORS[0]}"):
            extinction._marshall_catalogs()
    assert FakeVizier.asked == [CONFIGURED, MIRRORS[0]]                  # (the server that gave the map is the last)


def test_the_warnings_point_at_the_line_that_asked_for_the_map_and_not_at_the_library(servers):
    # (the map is asked for through marshall2006, that the table of the fake catalogue then fails on: after the warnings)
    servers.finds_a_mirror = False
    FakeVizier.failures[CONFIGURED] = HTTPError("404 Client Error")
    with warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        with pytest.raises(Exception):
            marshall2006()
    assert len(warned) == 2
    assert {pathlib.Path(warning.filename).name for warning in warned} == {pathlib.Path(__file__).name}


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
    web.outcome = urllib.error.HTTPError("https://x/viz-bin/votable", code, "an error", {}, io.BytesIO())
    try:
        assert extinction._server_answers("mirror.example.org") is True
    finally:
        # (a response that nobody closes is a ResourceWarning that Python 3.14 gives when found; Python 3.9 can only close one
        # that has a body, which Python 3.11 and up give to an error that has none)
        web.outcome.close()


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
    error, said = failed_and_said()
    message = str(error)
    assert "J/A+A/453/635" in message
    assert f"  {CONFIGURED}: HTTPError: 404 Client Error: Not Found" in message
    assert f"  {MIRRORS[1]}: ConnectionError: Network is unreachable" in message
    assert f"  {MIRRORS[0]}: no answer to a request within 3 seconds" in message
    assert "e_params={'vizier_server': 'vizier.cfa.harvard.edu'}" in message
    assert "vizier_server = vizier.cfa.harvard.edu" in message and "[vizier]" in message
    assert "~/.astropy/config/astroquery.cfg" in message
    assert "https://docs.astropy.org/projects/astroquery/en/latest/configuration.html" in message
    assert "of the CDS, on https://vizier.cds.unistra.fr" in message                  # (the mirrors are listed there)
    assert isinstance(error.__cause__, ConnectionError)                              # (the last error is the cause)
    # every server but the last said that the next one was tried, the last is said by the error, and no advice is given
    assert len(said) == len(MIRRORS) and all(message_.endswith("; the next server is tried") for message_ in said)
    assert not any(MIRRORS[-1] in message_ for message_ in said) and not any("was got from" in message_ for message_ in said)


def test_the_error_names_the_server_that_was_asked_for(servers):
    FakeVizier.failures["mirror.example.org"] = TimeoutError("timed out")
    with pytest.raises(RuntimeError, match="mirror.example.org: TimeoutError: timed out"):
        marshall2006("mirror.example.org")                                           # (and nothing else is said)


def test_the_error_names_the_mirror_that_astroquery_found_and_not_the_name_of_the_attempt(servers):
    servers.answering = {FakeVizier.fastest}
    FakeVizier.failures[FakeVizier.fastest] = TimeoutError("timed out")
    error, said = failed_and_said()
    assert f"  {FakeVizier.fastest}: TimeoutError: timed out" in str(error)
    assert any(message_.startswith(f"VizieR at {FakeVizier.fastest} could not give the map") for message_ in said)


def test_a_catalogue_that_no_mirror_has_is_an_error_that_says_so(servers):
    servers.finds_a_mirror = False
    for server in (CONFIGURED, *MIRRORS):
        FakeVizier.catalogs[server] = []
    error, said = failed_and_said()
    assert "_CatalogueNotInMirror: the catalogue is not in this mirror" in str(error)
    assert isinstance(error.__cause__, LookupError)
    assert len(said) == len(MIRRORS) and all("does not have the catalogue J/A+A/453/635" in message_ for message_ in said)


def test_a_vizier_that_astroquery_cannot_make_is_an_error_that_says_so(servers, monkeypatch):
    def refuse(**keywords):
        raise TypeError("unexpected keyword")
    monkeypatch.setattr(extinction.vizier, "Vizier", refuse)
    error, said = failed_and_said()
    assert "VizieR as astroquery makes it: TypeError: unexpected keyword" in str(error)
    assert isinstance(error.__cause__, TypeError) and said == []


def test_an_error_is_not_kept_and_the_map_is_asked_again_the_next_time(servers):
    servers.finds_a_mirror = False
    for server in (CONFIGURED, *MIRRORS):
        FakeVizier.failures[server] = ConnectionError("down")
    for _ in range(2):
        failed_and_said()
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
    assert "mirrors are listed on https://vizier.cds.unistra.fr)" in documentation and "0.4.12" in documentation
    assert "the only one that is asked" in documentation and "cannot give the map" in documentation
    assert "A warning says so" in documentation and "how to ask the one that worked first" in documentation


if __name__ == '__main__':
    pass
