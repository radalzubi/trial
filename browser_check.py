"""Exercise the release gate, saved state and recovered crash in Chrome."""

from chrome_flow import check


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


if __name__ == "__main__":
    check(8715, exercise)
