"""Tests for the result-level LRU cache around ``to_g2p_result``.

Track N (analysis speedup) bolted a per-process memoization layer on
top of ``to_g2p_result`` so repeat-prompt utterances skip the g2pk2 +
mecab + table walk. These tests cover:

* Cache hits: same input text returns the cached G2PResult instance.
* Cache info: ``g2p_cache_info`` exposes hit/miss counters for ops.
* Cache reset: ``reset_g2p_result_cache`` flushes the cache cleanly.
* Disabled cache: ``BAREUN_G2P_CACHE_SIZE=0`` makes the wrapper a
  passthrough (no memoization, no info object).

The tests don't rely on g2pk2 itself behaving — they stub
``to_g2p_result`` so the cache wrapper is the only logic under test.
"""

from __future__ import annotations

import importlib
import unittest.mock as mock


def _reload_frontend(cache_size: str | None):
    """Reload bareun_g2p.frontend with a specific BAREUN_G2P_CACHE_SIZE.

    The cache size is evaluated at import time, so we have to reimport
    the module to flip between enabled/disabled regimes. Returns the
    reloaded module.
    """
    import os
    import sys

    env_key = "BAREUN_G2P_CACHE_SIZE"
    if cache_size is None:
        os.environ.pop(env_key, None)
    else:
        os.environ[env_key] = cache_size

    # Drop the cached module so the next import re-evaluates the env.
    for mod_name in list(sys.modules):
        if mod_name == "bareun_g2p" or mod_name.startswith("bareun_g2p."):
            del sys.modules[mod_name]
    return importlib.import_module("bareun_g2p.frontend")


def test_cache_hit_returns_same_result_without_recomputing():
    """Second call with the same text returns identity-equal G2PResult.

    The underlying ``to_g2p_result`` must be invoked only once across
    two calls with identical input — that's the whole point of the
    cache.
    """
    fe = _reload_frontend("256")

    real_to_g2p = fe.to_g2p_result
    with mock.patch.object(fe, "to_g2p_result", wraps=real_to_g2p) as spy:
        # Use a short text we can run g2pk2 on cheaply.
        out1 = fe.to_g2p_result_cached("안녕")
        out2 = fe.to_g2p_result_cached("안녕")
        assert out1 is out2, "cache hit should return the same object"
        assert spy.call_count == 1, "underlying to_g2p_result invoked once"


def test_cache_info_tracks_hits_and_misses():
    """``g2p_cache_info`` reports hit / miss counters after calls."""
    fe = _reload_frontend("256")
    fe.reset_g2p_result_cache()

    fe.to_g2p_result_cached("학교")  # miss
    fe.to_g2p_result_cached("학교")  # hit
    fe.to_g2p_result_cached("학교")  # hit
    info = fe.g2p_cache_info()
    assert info is not None, "cache_info must return a CacheInfo when enabled"
    assert info.misses == 1
    assert info.hits == 2


def test_reset_clears_cache():
    """``reset_g2p_result_cache`` empties the cache.

    After reset, the next call must miss again — useful for tests that
    want to isolate themselves from any earlier test's residue.
    """
    fe = _reload_frontend("256")

    fe.to_g2p_result_cached("학교")
    fe.to_g2p_result_cached("학교")
    assert fe.g2p_cache_info().hits >= 1

    fe.reset_g2p_result_cache()
    info_after_reset = fe.g2p_cache_info()
    assert info_after_reset.hits == 0
    assert info_after_reset.misses == 0


def test_disabled_cache_passes_through_without_memoization():
    """When BAREUN_G2P_CACHE_SIZE=0, the wrapper just calls the inner fn.

    Each call must invoke ``to_g2p_result`` afresh and the info hook
    must return None so callers know caching isn't active.
    """
    fe = _reload_frontend("0")

    real_to_g2p = fe.to_g2p_result
    with mock.patch.object(fe, "to_g2p_result", wraps=real_to_g2p) as spy:
        fe.to_g2p_result_cached("안녕")
        fe.to_g2p_result_cached("안녕")
        assert spy.call_count == 2, "disabled cache must invoke each time"
    assert fe.g2p_cache_info() is None
