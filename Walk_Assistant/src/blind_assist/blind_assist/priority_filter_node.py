#!/usr/bin/env python3
"""
priority_filter_node.py
=======================
- كل الأشياء → /detected_objects_all (للـ visualizer)
- الخطيرة فقط → /priority_objects (للـ solenoid والـ alert)
- الترتيب: tier ثم أقرب مسافة
"""
import rclpy
from rclpy.node import Node
import threading
from blind_assist.msg import DetectedObject

# ── Tier 0 = أعلى خطورة ──────────────────────────────────────────────────────
DANGER_TIERS = [
    # Tier 0 — مركبات (أعلى خطر)
    {'car', 'truck', 'bus', 'motorcycle', 'bicycle', 'train'},
    # Tier 1 — حواجز تسبب إصابة
    {'person', 'fire hydrant', 'stop sign', 'parking meter'},
    # Tier 2 — أثاث وعقبات كبيرة
    {'chair', 'couch', 'dining table', 'bed', 'toilet',
     'potted plant', 'bench'},
]

DANGER_CLASSES = {c for tier in DANGER_TIERS for c in tier}


def get_tier(name: str) -> int:
    for i, s in enumerate(DANGER_TIERS):
        if name in s:
            return i
    return 99


class PriorityFilterNode(Node):

    def __init__(self):
        super().__init__('priority_filter_node')

        self.declare_parameter('window_seconds', 0.15)
        self.declare_parameter('max_publish',    10)

        self.window_sec  = float(self.get_parameter('window_seconds').value)
        self.max_publish = int(self.get_parameter('max_publish').value)

        self._buffer = []
        self._lock   = threading.Lock()

        self.create_subscription(
            DetectedObject, '/detected_objects',
            self.cb, 50)

        self.priority_pub = self.create_publisher(
            DetectedObject, '/priority_objects', 20)
        self.all_pub = self.create_publisher(
            DetectedObject, '/detected_objects_all', 50)

        self.create_timer(self.window_sec, self.flush)

        self.get_logger().info(
            f'PriorityFilterNode | '
            f'danger_classes={len(DANGER_CLASSES)} | '
            f'window={self.window_sec}s')

    def cb(self, msg: DetectedObject):
        with self._lock:
            self._buffer.append(msg)
        # كل الأشياء للـ visualizer
        self.all_pub.publish(msg)

    def flush(self):
        with self._lock:
            batch = list(self._buffer)
            self._buffer.clear()

        if not batch:
            return

        # فلتر الخطيرة فقط
        danger = [m for m in batch if m.class_name in DANGER_CLASSES]
        if not danger:
            return

        # رتّب: tier أولاً ثم مسافة
        danger.sort(key=lambda m: (get_tier(m.class_name), m.distance_meters))

        for msg in danger[:self.max_publish]:
            self.priority_pub.publish(msg)
            self.get_logger().debug(
                f'[PRIORITY] {msg.class_name} '
                f'tier={get_tier(msg.class_name)} '
                f'dist={msg.distance_meters:.2f}m '
                f'angle={msg.angle_degrees:+.1f}°')


def main(args=None):
    rclpy.init(args=args)
    node = PriorityFilterNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
