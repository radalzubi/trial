"""Render the synthetic North crash trace for static offline playback."""
import json
from contextlib import closing
from pathlib import Path
import erp
from trial import Trial, configure


def capture():
    with Trial(dict(suite="month", agent="workflow")) as run:
        events = run.inspect("north", "d08")["candidate"]["events"]
    sample = Path(__file__).with_name("workflow.sample.json").read_text()
    request = dict(suite="public", agent="import", tenant="north", workflow=sample)
    with Trial(configure(request)) as run:
        with closing(erp.connect(run.path / "candidate.db")) as db, db:
            try:
                erp.deliver(db, "south", "exact")
            except PermissionError:
                denial = "Denied · PermissionError when South retries exact on a North-only database."
            else:
                raise AssertionError("Cross-customer retry succeeded")
            assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 9
    return ("const crashTrace = " + json.dumps(events, indent=2) + ";\n"
            + "const isolatedRetry = " + json.dumps(denial) + ";\n")


if __name__ == "__main__":
    print(capture(), end="")
