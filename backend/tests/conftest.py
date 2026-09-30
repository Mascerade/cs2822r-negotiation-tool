from __future__ import annotations

import pytest

from app.schemas import RoleConfig, RunSetup, SetupDocument


@pytest.fixture
def setup_factory():
    def make(**overrides) -> RunSetup:
        data = dict(
            roles={
                "a": RoleConfig(name="FWB", description="Humanitarian NGO", goals="Deliver food", red_lines="No militia hires"),
                "b": RoleConfig(name="Camp Commander", description="Runs the camp"),
            },
            role_of_interest="a",
            opening_role="a",
            max_rounds=3,
            documents=[
                SetupDocument(id="1", filename="Rolecard.docx", text="FWB private brief", visibility="a"),
                SetupDocument(id="2", filename="News.docx", text="Public news about the camp", visibility="shared"),
            ],
        )
        data.update(overrides)
        return RunSetup(**data)

    return make
