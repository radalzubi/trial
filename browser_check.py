"""Exercise the release gate, saved state and recovered crash in Chrome."""

import json
from chrome_flow import check
from trial import reproduce


def exercise(d):
    d.wait("#cards", "3 fixed")
    d.wait("#cards", "3 regressed")
    d.capture("gate")
    d.click(".card.active .brief-open")
    d.wait("#brief-body", "$42 more")
    d.capture("brief")
    d.click("#brief-dialog .cancel")
    d.click("#trace .accent")
    d.wait(".reversal", "Received 95 → 96")
    d.click('[data-suite="month"]')
    d.wait(".card.active .tile:nth-child(23)")
    d.click(".card.active .tile:nth-child(8)")
    d.wait("#event-list", "code 86")
    d.click(".card.active .tile:nth-child(23)")
    d.wait("#event-list", "No retry")
    d.click('[data-suite="public"]')
    d.wait("#cards", "3 regressed")
    d.click("#open-import")
    d.upload_fixture("#file")
    d.click("#import-form .solid")
    d.wait("#special", "Only North authorized")
    verdict = json.loads(d.download("#export", "trial-*.json"))
    if (
        verdict["config"]["tenant"] != "north"
        or reproduce(verdict) != verdict["replay_id"]
    ):
        raise AssertionError("Imported verdict failed to replay")


if __name__ == "__main__":
    check(8715, exercise)
