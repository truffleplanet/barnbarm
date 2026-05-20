"""Unit tests for app.config.settings — env-var controllability.

Verifies:
* surface_policy default value (Track-C 2026-05-19 restored to "all")
* SURFACE_POLICY env-var override works correctly
* Other Literal fields accept valid values and reject invalid ones
"""

from __future__ import annotations

import pytest


class TestSurfacePolicyDefault:
    """surface_policy default must surface every diagnosis (wording-branching).

    Track-C 2026-05-19 reverted B-2's "l1_only" default after the FP signal
    that motivated B-2 was found to come from a non-representative native
    baseline.  The binary filter remains for env-var rollback, but the
    production behaviour is now "all" so universal (process / generic)
    wording surfaces for L1-mismatched errors as well as L1-matched ones.
    """

    def test_default_is_all(self):
        """settings.surface_policy defaults to 'all' when SURFACE_POLICY is unset."""
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "all", (
            "Track-C 2026-05-19 restored the default to 'all' so the binary "
            "filter no longer hides universal wording. If this fails the "
            "settings.py edit was not applied or was reverted."
        )


class TestSurfacePolicyEnvOverride:
    """SURFACE_POLICY env-var must override the default without side effects."""

    def test_env_override_l1_plus_process(self, monkeypatch):
        """SURFACE_POLICY=l1_plus_process restores the WS1 behaviour."""
        monkeypatch.setenv("SURFACE_POLICY", "l1_plus_process")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "l1_plus_process"

    def test_env_override_all_explicit(self, monkeypatch):
        """Explicitly setting SURFACE_POLICY=all mirrors the default."""
        monkeypatch.setenv("SURFACE_POLICY", "all")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "all"

    def test_env_override_l1_only(self, monkeypatch):
        """SURFACE_POLICY=l1_only restores the B-2 conservative behaviour."""
        monkeypatch.setenv("SURFACE_POLICY", "l1_only")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "l1_only"

    def test_invalid_value_raises(self, monkeypatch):
        """An unrecognised SURFACE_POLICY value must be rejected by Pydantic."""
        monkeypatch.setenv("SURFACE_POLICY", "bogus_policy")
        from app.config.settings import Settings
        import pydantic

        with pytest.raises((pydantic.ValidationError, ValueError)):
            Settings()


class TestOnsetBlankPenalty:
    """ONSET_BLANK_PENALTY env knob — the LM-free onset-deletion fix toggle."""

    def test_default_is_zero(self):
        """Default 0.0 = vanilla greedy, no behavioral change for non-adopters."""
        from app.config.settings import Settings

        s = Settings()
        assert s.onset_blank_penalty == 0.0
        assert s.onset_blank_window == 8

    def test_env_override(self, monkeypatch):
        """ONSET_BLANK_PENALTY / ONSET_BLANK_WINDOW are env-overridable."""
        monkeypatch.setenv("ONSET_BLANK_PENALTY", "1.0")
        monkeypatch.setenv("ONSET_BLANK_WINDOW", "6")
        from app.config.settings import Settings

        s = Settings()
        assert s.onset_blank_penalty == pytest.approx(1.0)
        assert s.onset_blank_window == 6
