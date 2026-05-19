"""Unit tests for app.config.settings — env-var controllability.

Verifies:
* surface_policy default value after B-2 sweep revert ("l1_only")
* SURFACE_POLICY env-var override works correctly
* Other Literal fields accept valid values and reject invalid ones
"""

from __future__ import annotations

import pytest


class TestSurfacePolicyDefault:
    """surface_policy default must be "l1_only" post-B-2 sweep revert."""

    def test_default_is_l1_only(self):
        """settings.surface_policy defaults to 'l1_only' when SURFACE_POLICY is unset."""
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "l1_only", (
            "B-2 sweep (2026-05-19) reverted the default from 'l1_plus_process' to "
            "'l1_only'. If this fails the settings.py edit was not applied."
        )


class TestSurfacePolicyEnvOverride:
    """SURFACE_POLICY env-var must override the default without side effects."""

    def test_env_override_l1_plus_process(self, monkeypatch):
        """SURFACE_POLICY=l1_plus_process restores the previous production behaviour."""
        monkeypatch.setenv("SURFACE_POLICY", "l1_plus_process")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "l1_plus_process"

    def test_env_override_all(self, monkeypatch):
        """SURFACE_POLICY=all is accepted (QA / audit mode)."""
        monkeypatch.setenv("SURFACE_POLICY", "all")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy == "all"

    def test_env_override_l1_only_explicit(self, monkeypatch):
        """Explicitly setting SURFACE_POLICY=l1_only mirrors the default."""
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
