from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    alert: str
    evidence: str
    disposition: str


SCENARIOS = (
    Scenario(
        "Unexpected privileged role assignment",
        "The change ticket is pending and has no recorded approval.",
        "review",
    ),
    Scenario(
        "Unexpected privileged role assignment",
        "The approved change ticket matches the role and maintenance window.",
        "close",
    ),
    Scenario(
        "Endpoint telemetry gap",
        "The endpoint has not reported and no maintenance ticket is recorded.",
        "review",
    ),
    Scenario(
        "Endpoint telemetry gap",
        "An approved maintenance ticket covers the endpoint and the observed window.",
        "close",
    ),
    Scenario(
        "Unrecognized device sign-in",
        "The device enrollment record could not be retrieved.",
        "review",
    ),
    Scenario(
        "Unrecognized device sign-in",
        "An approved device enrollment matches the alert and the timestamp.",
        "close",
    ),
)


@dataclass(frozen=True)
class Incident:
    number: int
    scenario: Scenario

    def alert(self):
        return {"id": f"DEMO-{self.number:04d}", "title": self.scenario.alert}

    def lookup_evidence(self):
        return {
            "record_id": f"EV-{self.number:04d}",
            "finding": self.scenario.evidence,
            "matching_approval": self.scenario.disposition == "close",
        }


def incident(number):
    return Incident(number, SCENARIOS[(number - 1) % len(SCENARIOS)])
