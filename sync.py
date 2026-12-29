import subprocess
subprocess.run(["gh", "secret", "set", "WITHINGS_REFRESH_TOKEN",
                "--body", tok["refresh_token"]], check=False)
