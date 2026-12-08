from pathlib import Path

import pytest


@pytest.fixture
def local_ses_samples() -> None:
    if not Path("SES Version 4.1/Samples").is_dir():
        pytest.skip("requires separately supplied SES 4.1 sample models")
