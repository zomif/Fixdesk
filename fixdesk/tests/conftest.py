import os
import tempfile

# Use a throwaway database so tests never touch servicedesk.db. Must be set before app import.
_tmp = tempfile.mkdtemp(prefix="fixdesk-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
