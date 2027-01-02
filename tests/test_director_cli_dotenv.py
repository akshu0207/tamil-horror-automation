"""The Director CLI must load local .env settings before selecting providers."""
import sys
from unittest.mock import patch

import pytest

from modules.production_manager import director_cli


def test_director_cli_loads_dotenv_before_argument_processing(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["director_cli", "--help"])
    with patch("modules.production_manager.director_cli.load_dotenv") as load:
        with pytest.raises(SystemExit) as result:
            director_cli.main()
    assert result.value.code == 0
    load.assert_called_once_with(override=False)
