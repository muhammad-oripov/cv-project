import unittest

from backend.app.services.presence import (
    EVENT_ABSENCE_ALERT,
    EVENT_ABSENCE_REMINDER,
    EVENT_RECOVERED,
    STATUS_ALERT,
    STATUS_OK,
    STATUS_PENDING,
    Detection,
    PresenceStateMachine,
    Zone,
    bbox_center_inside_zone,
    count_people_in_zone,
    has_person_in_zone,
)


class PresenceGeometryTests(unittest.TestCase):
    def test_bbox_center_inside_zone(self) -> None:
        zone = Zone(id="z1", x=0.25, y=0.25, width=0.5, height=0.5)
        detection = Detection("person", 0.9, x1=0.3, y1=0.3, x2=0.4, y2=0.4)
        self.assertTrue(bbox_center_inside_zone(detection, zone))

    def test_bbox_center_outside_zone(self) -> None:
        zone = Zone(id="z1", x=0.25, y=0.25, width=0.5, height=0.5)
        detection = Detection("person", 0.9, x1=0.8, y1=0.8, x2=0.9, y2=0.9)
        self.assertFalse(bbox_center_inside_zone(detection, zone))

    def test_has_person_in_zone_requires_person_label_and_confidence(self) -> None:
        zone = Zone(id="z1", x=0, y=0, width=1, height=1)
        detections = [
            Detection("forklift", 0.99, 0.1, 0.1, 0.2, 0.2),
            Detection("person", 0.2, 0.1, 0.1, 0.2, 0.2),
        ]
        self.assertFalse(has_person_in_zone(detections, zone, min_confidence=0.35))

    def test_count_people_in_zone(self) -> None:
        zone = Zone(id="z1", x=0.25, y=0.25, width=0.5, height=0.5)
        detections = [
            Detection("person", 0.9, 0.3, 0.3, 0.4, 0.4),
            Detection("person", 0.8, 0.5, 0.5, 0.6, 0.6),
            Detection("person", 0.95, 0.8, 0.8, 0.9, 0.9),
            Detection("forklift", 0.99, 0.3, 0.3, 0.4, 0.4),
            Detection("person", 0.2, 0.3, 0.3, 0.4, 0.4),
        ]

        self.assertEqual(count_people_in_zone(detections, zone, min_confidence=0.35), 2)


class PresenceStateMachineTests(unittest.TestCase):
    def test_absence_alert_only_after_threshold(self) -> None:
        machine = PresenceStateMachine(absence_threshold_seconds=30, notification_cooldown_seconds=300)
        first = machine.update(100.0, person_present=False)
        self.assertEqual(first.status, STATUS_PENDING)
        self.assertIsNone(first.event_type)

        before_threshold = machine.update(129.0, person_present=False)
        self.assertEqual(before_threshold.status, STATUS_PENDING)
        self.assertIsNone(before_threshold.event_type)

        at_threshold = machine.update(130.0, person_present=False)
        self.assertEqual(at_threshold.status, STATUS_ALERT)
        self.assertEqual(at_threshold.event_type, EVENT_ABSENCE_ALERT)
        self.assertTrue(at_threshold.should_notify)

    def test_recovery_event_when_person_returns(self) -> None:
        machine = PresenceStateMachine(absence_threshold_seconds=30, notification_cooldown_seconds=300)
        machine.update(0.0, person_present=False)
        machine.update(30.0, person_present=False)

        recovered = machine.update(45.0, person_present=True)
        self.assertEqual(recovered.status, STATUS_OK)
        self.assertEqual(recovered.event_type, EVENT_RECOVERED)
        self.assertEqual(recovered.duration_seconds, 45.0)

    def test_cooldown_prevents_duplicate_alert_notifications(self) -> None:
        machine = PresenceStateMachine(absence_threshold_seconds=30, notification_cooldown_seconds=300)
        machine.update(0.0, person_present=False)
        alert = machine.update(30.0, person_present=False)
        self.assertEqual(alert.event_type, EVENT_ABSENCE_ALERT)

        duplicate = machine.update(60.0, person_present=False)
        self.assertIsNone(duplicate.event_type)
        self.assertFalse(duplicate.should_notify)

        reminder = machine.update(330.0, person_present=False)
        self.assertEqual(reminder.event_type, EVENT_ABSENCE_REMINDER)
        self.assertTrue(reminder.should_notify)


if __name__ == "__main__":
    unittest.main()
