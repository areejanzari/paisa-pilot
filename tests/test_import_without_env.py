import os
import subprocess
import sys


def test_the_api_imports_without_a_database_configured(tmp_path):
    """CI has no .env: importing the app must not need Postgres settings."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("POSTGRES_", "PAISA_"))}

    result = subprocess.run(
        [sys.executable, "-c", "import paisa_pilot.api"],
        cwd=tmp_path,  # no .env here
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr[-500:]
