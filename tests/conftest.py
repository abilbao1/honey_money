import os

# Set SECURITY_MASTER_ENV to TEST for pytest execution by default
os.environ.setdefault("SECURITY_MASTER_ENV", "TEST")
