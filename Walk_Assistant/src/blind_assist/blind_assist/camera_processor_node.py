#!/usr/bin/env python3
import os
os.environ.setdefault("OPENBLAS_CORETYPE", "ARMV8")

import time
import threading
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
import numpy as np
import cv2
from cv_bridge import CvBridge, CvBridgeError
from sensor_msgs.msg import Image
from message_filters import ApproximateTimeSynchronizer, Subscriber
from blind_assist.msg import DetectedObject


class CameraProcessorNode(Node):
    def __init__(self):
        super().__init__('camera_processor_node')

        self.declare_parameter('model_path', os.path.expanduser('~/models/yolov8n.pt'))
        self.declare_parameter('conf_thresh', 0.18)
        self.declare_parameter('max_distance', 3.0)
        self.declare_parameter('display_max_distance', 3.0)
        self.declare_parameter('camera_hfov', 60.0)
        self.declare_parameter('min_bbox_area', 80)
        self.declare_parameter('mirror_image', True)

        self.declare_parameter('yolo_imgsz', 160)
        self.declare_parameter('process_every_n_frames', 3)
        self.declare_parameter('torch_threads', 2)
        self.declare_parameter('max_det', 50)
        self.declare_parameter('distance_scale', 500.0)
        self.declare_parameter('viewer_width', 400)
        self.declare_parameter('viewer_height', 300)
        self.declare_parameter('publish_annotated', False)

        self.model_path = self.get_parameter('model_path').value
        self.conf_thresh = float(self.get_parameter('conf_thresh').value)
        self.max_distance = float(self.get_parameter('max_distance').value)
        self.display_max_distance = float(self.get_parameter('display_max_distance').value)
        self.camera_hfov = float(self.get_parameter('camera_hfov').value)
        self.min_bbox_area = int(self.get_parameter('min_bbox_area').value)
        self.mirror_image = bool(self.get_parameter('mirror_image').value)

        self.yolo_imgsz = int(self.get_parameter('yolo_imgsz').value)
        self.detect_every = max(1, int(self.get_parameter('process_every_n_frames').value))
        self.torch_threads = max(1, int(self.get_parameter('torch_threads').value))
        self.max_det = int(self.get_parameter('max_det').value)
        self.distance_scale = float(self.get_parameter('distance_scale').value)
        self.viewer_width = int(self.get_parameter('viewer_width').value)
        self.viewer_height = int(self.get_parameter('viewer_height').value)
        self.publish_annotated = bool(self.get_parameter('publish_annotated').value)

        self.bridge = CvBridge()
        self._frame_counter = 0
        self._infer_busy = False
        self._last_detections = []
        self._lock = threading.Lock()
        self._last_view_time = time.time()
        self._view_fps = 0.0
        self._dist_history = {}

        try:
            cv2.setNumThreads(1)
        except Exception:
            pass

        self.get_logger().info(f'Loading YOLOv8n: {self.model_path}')
        try:
            import torch
            torch.set_num_threads(self.torch_threads)
            try:
                torch.set_num_interop_threads(1)
            except Exception:
                pass

            from ultralytics import YOLO
            self.model = YOLO(self.model_path)
            try:
                self.model.fuse()
            except Exception:
                pass

            self.get_logger().info('YOLOv8n loaded OK')
        except Exception as e:
            self.get_logger().error(f'YOLO load failed: {e}')
            raise

        sensor_qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=1
        )

        self.color_sub = Subscriber(self, Image, '/camera/color/image_raw', qos_profile=sensor_qos)
        self.depth_sub = Subscriber(self, Image, '/camera/depth/image_raw', qos_profile=sensor_qos)

        self.sync = ApproximateTimeSynchronizer(
            [self.color_sub, self.depth_sub],
            queue_size=2,
            slop=0.10
        )
        self.sync.registerCallback(self.sync_callback)

        self.pub = self.create_publisher(DetectedObject, '/detected_objects', 20)
        self.annotated_pub = self.create_publisher(Image, '/egb/annotated_image', 2)

        self.get_logger().info(
            f'Realtime mode ready | imgsz={self.yolo_imgsz} | detect_every={self.detect_every} | '
            f'conf={self.conf_thresh} | display<={self.display_max_distance}m'
        )

    def sync_callback(self, color_msg, depth_msg):
        self._frame_counter += 1

        try:
            frame = self.bridge.imgmsg_to_cv2(color_msg, 'bgr8')
            depth_array = np.array(self.bridge.imgmsg_to_cv2(depth_msg, '16UC1'), dtype=np.uint16)
        except CvBridgeError as e:
            self.get_logger().warn(f'Bridge error: {e}')
            return

        if self.mirror_image:
            frame = cv2.flip(frame, 1)
            depth_array = cv2.flip(depth_array, 1)

        # Start YOLO in background, but do NOT block live camera.
        if (self._frame_counter % self.detect_every == 0) and (not self._infer_busy):
            self._infer_busy = True
            frame_for_yolo = frame.copy()
            depth_for_yolo = depth_array.copy()
            threading.Thread(
                target=self._run_yolo_background,
                args=(frame_for_yolo, depth_for_yolo),
                daemon=True
            ).start()

        if self.publish_annotated:
            annotated = self._draw_live_overlay(frame)
            annotated = cv2.resize(
                annotated,
                (self.viewer_width, self.viewer_height),
                interpolation=cv2.INTER_AREA
            )

            try:
                out_msg = self.bridge.cv2_to_imgmsg(annotated, encoding='bgr8')
                out_msg.header = color_msg.header
                self.annotated_pub.publish(out_msg)
            except Exception as e:
                self.get_logger().warn(f'Annotated publish failed: {e}')

    def _run_yolo_background(self, frame, depth_array):
        try:
            img_h, img_w = frame.shape[:2]

            results = self.model(
                frame,
                conf=self.conf_thresh,
                iou=0.45,
                imgsz=self.yolo_imgsz,
                max_det=self.max_det,
                agnostic_nms=True,
                verbose=False
            )

            detections = []

            if results and results[0].boxes is not None:
                for box in results[0].boxes:
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

                    x1 = max(0, min(img_w - 1, x1))
                    x2 = max(0, min(img_w - 1, x2))
                    y1 = max(0, min(img_h - 1, y1))
                    y2 = max(0, min(img_h - 1, y2))

                    bbox_area = max(0, x2 - x1) * max(0, y2 - y1)
                    if bbox_area < self.min_bbox_area:
                        continue

                    cx = (x1 + x2) // 2
                    cy = (y1 + y2) // 2

                    cls_id = int(box.cls[0])
                    class_name = (
                        self.model.names.get(cls_id, f'obj_{cls_id}')
                        if hasattr(self.model, 'names')
                        else f'obj_{cls_id}'
                    )

                    dist = self._get_distance(depth_array, cx, cy, x1, y1, x2, y2)
                    if dist is None:
                        continue

                    hist_key = f'{class_name}_{cx // 80}_{cy // 80}'
                    hist = self._dist_history.setdefault(hist_key, [])
                    hist.append(dist)
                    if len(hist) > 4:
                        hist.pop(0)
                    dist = float(np.median(hist))

                    angle_deg = (cx - img_w / 2.0) / img_w * self.camera_hfov
                    direction = (
                        'left' if angle_deg < -15.0
                        else 'right' if angle_deg > 15.0
                        else 'ahead'
                    )

                    det = {
                        'class_name': class_name,
                        'distance_m': dist,
                        'angle_deg': angle_deg,
                        'confidence': conf,
                        'bbox': (x1, y1, x2, y2),
                        'center': (cx, cy),
                        'direction': direction,
                        'timestamp': time.time(),
                    }
                    detections.append(det)

                    if dist <= self.max_distance:
                        msg = DetectedObject()
                        msg.class_name = class_name
                        msg.distance_meters = float(dist)
                        msg.angle_degrees = float(angle_deg)
                        msg.direction = direction
                        msg.confidence = conf
                        msg.center_x = cx
                        msg.center_y = cy
                        self.pub.publish(msg)

            with self._lock:
                self._last_detections = detections

        except Exception as e:
            self.get_logger().error(f'YOLO background error: {e}')
        finally:
            self._infer_busy = False

    def _draw_live_overlay(self, frame):
        annotated = frame.copy()
        img_h, img_w = annotated.shape[:2]

        now = time.time()
        dt = now - self._last_view_time
        if dt > 0:
            self._view_fps = 1.0 / dt
        self._last_view_time = now

        with self._lock:
            detections = list(self._last_detections)

        active_count = 0

        for det in detections:
            # Hide stale boxes after 1.5 sec
            if now - det.get('timestamp', 0) > 1.5:
                continue

            dist = det['distance_m']
            if dist > self.display_max_distance:
                continue

            active_count += 1
            x1, y1, x2, y2 = det['bbox']
            cx, cy = det['center']
            class_name = det['class_name']
            angle_deg = det['angle_deg']
            dist_cm = dist * 100.0
            conf = det['confidence']

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.circle(annotated, (cx, cy), 4, (0, 0, 255), -1)

            label = f'{class_name} | {dist_cm:.0f} cm | {angle_deg:+.1f} deg'
            text_y = max(25, y1 - 10)

            cv2.putText(
                annotated, label, (x1, text_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (0, 255, 0), 2, cv2.LINE_AA
            )
            cv2.putText(
                annotated, f'conf {conf:.2f}', (x1, min(img_h - 10, text_y + 22)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                (255, 255, 255), 1, cv2.LINE_AA
            )

        header = (
            f'EGB LIVE | camera FPS {self._view_fps:.1f} | YOLO async | '
            f'imgsz {self.yolo_imgsz} | objects {active_count}'
        )
        cv2.rectangle(annotated, (0, 0), (img_w, 34), (0, 0, 0), -1)
        cv2.putText(
            annotated, header, (10, 23),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55,
            (255, 255, 255), 1, cv2.LINE_AA
        )

        return annotated

    def _get_distance(self, depth_array, cx, cy, x1, y1, x2, y2):
        h, w = depth_array.shape

        try:
            half = 10
            patch = depth_array[
                max(0, cy - half):min(h, cy + half),
                max(0, cx - half):min(w, cx + half)
            ]
            good = patch[patch > 0]
            if good.size >= 5:
                return float(np.median(good)) / self.distance_scale
        except Exception:
            pass

        try:
            bw = max(1, x2 - x1)
            bh = max(1, y2 - y1)
            reg = depth_array[
                max(0, y1 + bh // 4):min(h, y2 - bh // 4),
                max(0, x1 + bw // 4):min(w, x2 - bw // 4)
            ]
            good = reg[reg > 0]
            if good.size >= 3:
                return float(np.median(good)) / self.distance_scale
        except Exception:
            pass

        return None


def main(args=None):
    rclpy.init(args=args)
    node = CameraProcessorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
