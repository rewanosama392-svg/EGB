#!/usr/bin/env python3
"""
visualizer_node.py
==================
يعرض كل الأشياء المكتشفة مع:
  - اسم الكائن
  - المسافة بالمتر أو سنتيمتر
  - الزاوية الحقيقية بالدرجات (رقم)
  - لون مختلف للأشياء الخطيرة
"""
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
import numpy as np
import threading
import time

try:
    from blind_assist.msg import DetectedObject
    HAS_MSG = True
except ImportError:
    HAS_MSG = False

# ── الأشياء الخطيرة (لون مختلف في الـ visualizer) ──────────────────────────
DANGER_CLASSES = {
    'car', 'truck', 'bus', 'motorcycle', 'bicycle', 'train',
    'person', 'fire hydrant', 'stop sign', 'parking meter',
    'chair', 'couch', 'dining table', 'bed', 'toilet',
    'potted plant', 'bench',
}


class VisualizerNode(Node):

    def __init__(self):
        super().__init__('visualizer_node')

        self.declare_parameter('mirror_image', True)
        self.mirror_image = bool(self.get_parameter('mirror_image').value)

        self.bridge       = CvBridge()
        self.latest_frame = None
        # key = position grid عشان كل object في مكان مستقل
        self.detections   = {}
        self.lock         = threading.Lock()

        sensor_qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST, depth=5)

        self.create_subscription(
            Image, '/camera/color/image_raw',
            self.image_callback, sensor_qos)

        if HAS_MSG:
            self.create_subscription(
                DetectedObject, '/detected_objects',
                self.detection_callback, 50)

        self.get_logger().info('VisualizerNode ready')

    def image_callback(self, msg):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, 'bgr8')
            with self.lock:
                self.latest_frame = frame.copy()
        except Exception as e:
            self.get_logger().warn(f'Image error: {e}')

    def detection_callback(self, msg):
        with self.lock:
            # key بالموقع عشان نفس النوع في أماكن مختلفة يبقى boxes مستقلة
            key = f'{msg.class_name}_{msg.center_x // 60}_{msg.center_y // 60}'
            self.detections[key] = {
                'name':    msg.class_name,
                'dist':    msg.distance_meters,
                'angle':   msg.angle_degrees,
                'conf':    msg.confidence,
                'cx':      msg.center_x,
                'cy':      msg.center_y,
                'danger':  msg.class_name in DANGER_CLASSES,
                'time':    time.monotonic(),
            }

    def run(self):
        cv2.namedWindow('Blind Assist', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('Blind Assist', 860, 640)

        while rclpy.ok():
            with self.lock:
                frame = (self.latest_frame.copy()
                         if self.latest_frame is not None else None)
                now = time.monotonic()
                # احذف الـ detections القديمة > 0.4 ثانية
                self.detections = {
                    k: v for k, v in self.detections.items()
                    if now - v['time'] < 0.4
                }
                detections = list(self.detections.values())

            if frame is None:
                blank = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(blank, 'Waiting for camera...',
                            (100, 240), cv2.FONT_HERSHEY_SIMPLEX,
                            1.0, (0, 255, 255), 2)
                cv2.imshow('Blind Assist', blank)
            else:
                if self.mirror_image:
                    frame = cv2.flip(frame, 1)

                h, w = frame.shape[:2]

                for det in detections:
                    cx     = det['cx']
                    cy     = det['cy']
                    dist   = det['dist']
                    name   = det['name']
                    angle  = det['angle']
                    conf   = det['conf']
                    danger = det['danger']

                    # ── لون: أحمر للخطير، أخضر للعادي ────────────────────────
                    if danger:
                        color = (0, 0, 255) if dist < 1.5 else (0, 100, 255)
                    else:
                        color = (0, 220, 0)

                    # ── رسم الـ box ────────────────────────────────────────────
                    sz = 70
                    x1 = max(0,   cx - sz)
                    y1 = max(0,   cy - sz)
                    x2 = min(w-1, cx + sz)
                    y2 = min(h-1, cy + sz)

                    thickness = 3 if danger else 2
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
                    cv2.circle(frame, (cx, cy), 4, color, -1)

                    # ── Label: اسم | مسافة | زاوية° ───────────────────────────
                    if dist < 1.0:
                        dist_str = f'{int(dist * 100)}cm'
                    else:
                        dist_str = f'{dist:.2f}m'

                    # الزاوية بالدرجات — موجب يمين، سالب شمال
                    angle_str = f'{angle:+.1f}deg'

                    label     = f'{name} | {dist_str} | {angle_str}'
                    conf_str  = f'{conf:.0%}'

                    (lw, lh), _ = cv2.getTextSize(
                        label, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)

                    ty = max(lh + 6, y1 - 4)
                    # خلفية الـ label
                    cv2.rectangle(frame,
                                  (x1, ty - lh - 4),
                                  (x1 + lw + 6, ty + 2),
                                  color, -1)
                    cv2.putText(frame, label,
                                (x1 + 3, ty - 2),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.52,
                                (0, 0, 0), 2)

                    # confidence صغيرة تحت الـ box
                    cv2.putText(frame, conf_str,
                                (x1 + 3, y2 + 14),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.40,
                                color, 1)

                # ── Header bar ────────────────────────────────────────────────
                danger_count = sum(1 for d in detections if d['danger'])
                safe_count   = len(detections) - danger_count

                cv2.rectangle(frame, (0, 0), (w, 34), (20, 20, 20), -1)
                cv2.putText(frame,
                            f'Objects: {len(detections)}  '
                            f'| Danger: {danger_count}  '
                            f'| Safe: {safe_count}  '
                            f'| Q=quit',
                            (8, 23),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.58,
                            (255, 255, 255), 2)

                # ── Legend ────────────────────────────────────────────────────
                cv2.rectangle(frame, (0, h - 24), (w, h), (20, 20, 20), -1)
                cv2.rectangle(frame, (6, h-18), (22, h-6), (0, 0, 255), -1)
                cv2.putText(frame, 'DANGER',
                            (26, h - 7),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                            (0, 0, 255), 1)
                cv2.rectangle(frame, (110, h-18), (126, h-6), (0, 220, 0), -1)
                cv2.putText(frame, 'SAFE',
                            (130, h - 7),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                            (0, 220, 0), 1)
                cv2.putText(frame,
                            'angle: + = right  - = left',
                            (210, h - 7),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                            (200, 200, 200), 1)

                # ── Warning bar للخطيرة القريبة ────────────────────────────────
                close_danger = [d for d in detections
                                if d['danger'] and d['dist'] < 1.5]
                if close_danger:
                    # رتّب بالمسافة
                    close_danger.sort(key=lambda x: x['dist'])
                    top = close_danger[0]
                    warn = (f"WARNING: {top['name']} "
                            f"{top['dist']*100:.0f}cm "
                            f"@ {top['angle']:+.1f}deg")
                    cv2.rectangle(frame, (0, 34), (w, 62), (0, 0, 180), -1)
                    cv2.putText(frame, warn,
                                (8, 54),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                                (255, 255, 255), 2)

                cv2.imshow('Blind Assist', frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), 27):
                break

        cv2.destroyAllWindows()


def main(args=None):
    rclpy.init(args=args)
    node = VisualizerNode()
    spin_thread = threading.Thread(
        target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()
    try:
        node.run()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
