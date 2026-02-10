from app.coordinator import DroneOpsCoordinator


class FakeStore:
    def __init__(self, tables):
        self.tables = tables
        self.writes = {}

    def read_table(self, name, worksheet_name):
        return self.tables.get(name, [])

    def write_table(self, name, worksheet_name, rows):
        self.writes[name] = rows


def test_detect_conflicts_core_cases():
    tables = {
        "pilot_roster": [
            {
                "pilot_id": "P1",
                "name": "Pilot One",
                "skills": "Beginner",
                "certification": "DGCA",
                "location": "Alpha",
                "status": "Assigned",
                "current_as": "PRJ1",
                "available_from": "2026-02-01",
            },
            {
                "pilot_id": "P2",
                "name": "Pilot Two",
                "skills": "Expert",
                "certification": "DGCA,NightOps",
                "location": "Beta",
                "status": "Assigned",
                "current_as": "PRJ3",
                "available_from": "2026-02-01",
            },
        ],
        "drone_fleet": [
            {
                "drone_id": "D1",
                "model": "Model X",
                "capabilitie": "RGB",
                "status": "Available",
                "location": "Gamma",
                "current_as": "PRJ1",
                "maintenance_due": "2026-02-20",
            },
            {
                "drone_id": "D2",
                "model": "Model Y",
                "capabilitie": "RGB",
                "status": "Maintenance",
                "location": "Beta",
                "current_as": "PRJ3",
                "maintenance_due": "2026-02-20",
            },
        ],
        "project_assignments": [
            {
                "project_id": "PRJ1",
                "client": "Client 1",
                "location": "Alpha",
                "required_skill": "Expert",
                "required_cert": "DGCA",
                "required_drone_capabilities": "Thermal",
                "start_date": "2026-02-10",
                "end_date": "2026-02-12",
                "priority": "High",
                "status": "Active",
                "pilot_id": "P1",
                "drone_id": "D1",
            },
            {
                "project_id": "PRJ2",
                "client": "Client 2",
                "location": "Alpha",
                "required_skill": "Beginner",
                "required_cert": "NightOps",
                "start_date": "2026-02-11",
                "end_date": "2026-02-13",
                "priority": "High",
                "status": "Active",
                "pilot_id": "P1",
                "drone_id": "D1",
            },
            {
                "project_id": "PRJ3",
                "client": "Client 3",
                "location": "Beta",
                "required_skill": "Expert",
                "required_cert": "DGCA",
                "start_date": "2026-02-10",
                "end_date": "2026-02-12",
                "priority": "Low",
                "status": "Active",
                "pilot_id": "P2",
                "drone_id": "D2",
            },
        ],
    }

    coordinator = DroneOpsCoordinator(FakeStore(tables))
    conflicts = coordinator.detect_conflicts()

    assert any("Double-booked pilot P1" in conflict for conflict in conflicts)
    assert any("Double-booked drone D1" in conflict for conflict in conflicts)
    assert any("Certification mismatch" in conflict for conflict in conflicts)
    assert any("Maintenance issue: D2" in conflict for conflict in conflicts)
    assert any("Location mismatch" in conflict for conflict in conflicts)


def test_assign_project_updates_status():
    tables = {
        "pilot_roster": [
            {
                "pilot_id": "P1",
                "name": "Pilot One",
                "skills": "Mapping",
                "certification": "DGCA",
                "location": "Alpha",
                "status": "Available",
                "current_as": "",
                "available_from": "2026-02-01",
            }
        ],
        "drone_fleet": [
            {
                "drone_id": "D1",
                "model": "Model X",
                "capabilitie": "RGB",
                "status": "Available",
                "location": "Alpha",
                "current_as": "",
                "maintenance_due": "2026-02-20",
            }
        ],
        "project_assignments": [
            {
                "project_id": "PRJ1",
                "client": "Client 1",
                "location": "Alpha",
                "required_skill": "Mapping",
                "required_cert": "DGCA",
                "start_date": "2026-02-10",
                "end_date": "2026-02-12",
                "priority": "High",
                "status": "Open",
                "pilot_id": "",
                "drone_id": "",
            }
        ],
    }

    coordinator = DroneOpsCoordinator(FakeStore(tables))
    result = coordinator.assign_project("PRJ1")

    assert "Assigned" in result
    assert coordinator.projects[0].status == "Active"
    assert coordinator.pilots[0].status == "Assigned"
    assert coordinator.drones[0].status == "Deployed"


def test_urgent_reassignment_preempts_lower_priority():
    tables = {
        "pilot_roster": [
            {
                "pilot_id": "P1",
                "name": "Pilot One",
                "skills": "Mapping",
                "certification": "DGCA",
                "location": "Alpha",
                "status": "Assigned",
                "current_as": "PRJ_LOW",
                "available_from": "2026-02-01",
            }
        ],
        "drone_fleet": [
            {
                "drone_id": "D1",
                "model": "Model X",
                "capabilitie": "RGB",
                "status": "Deployed",
                "location": "Alpha",
                "current_as": "PRJ_LOW",
                "maintenance_due": "2026-02-20",
            }
        ],
        "project_assignments": [
            {
                "project_id": "PRJ_LOW",
                "client": "Client Low",
                "location": "Alpha",
                "required_skill": "Mapping",
                "required_cert": "DGCA",
                "start_date": "2026-02-10",
                "end_date": "2026-02-12",
                "priority": "Low",
                "status": "Active",
                "pilot_id": "P1",
                "drone_id": "D1",
            },
            {
                "project_id": "PRJ_URG",
                "client": "Client Urgent",
                "location": "Alpha",
                "required_skill": "Mapping",
                "required_cert": "DGCA",
                "start_date": "2026-02-10",
                "end_date": "2026-02-12",
                "priority": "Urgent",
                "status": "Open",
                "pilot_id": "",
                "drone_id": "",
            },
        ],
    }

    coordinator = DroneOpsCoordinator(FakeStore(tables))
    result = coordinator.urgent_reassignment("PRJ_URG")

    assert "Urgent reassignment completed" in result
    urgent_project = next(p for p in coordinator.projects if p.project_id == "PRJ_URG")
    low_project = next(p for p in coordinator.projects if p.project_id == "PRJ_LOW")

    assert urgent_project.status == "Active"
    assert urgent_project.pilot_id == "P1"
    assert urgent_project.drone_id == "D1"
    assert low_project.status == "Open"
    assert low_project.pilot_id == ""
    assert low_project.drone_id == ""
