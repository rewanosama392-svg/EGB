#!/usr/bin/env python3
import time
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy

from sensor_msgs.msg import Image
from cv_bridge import CvBridge, CvBridgeError

from blind_assist.msg import DetectedObject


class DepthHapticNode(Node):
    """
    Depth-only haptic navigation node for Orbbec Astra Pro.

    Uses Astra Pro depth stream only:
    - 640x480 depth
    - horizontal FOV ~= 58.4 degrees
    - depth-based zone selection
    - publishes DetectedObject to /priority_objects
    """

    def __init__(self):
        super().__init__("depth_haptic_node")

        self.declare_parameter("depth_topic", "/camera/depth/image_raw")
        self.declare_parameter("publish_topic", "/priority_objects")

        self.declare_parameter("depth_scale", 500.0)

        # Astra Pro official practical depth starts around 0.6m.
        # We keep 0.45m for safety because very close obstacles still matter.
        self.declare_parameter("min_distance", 0.45)
        self.declare_parameter("max_distance", 3.0)

        # Orbbec Astra Pro depth FOV
        self.declare_parameter("depth_hfov", 58.4)

        # Region used for walking obstacles
        self.declare_parameter("roi_y_min", 0.25)
        self.declare_parameter("roi_y_max", 0.85)

        # More stable than using tiny close pixels
        self.declare_parameter("depth_percentile", 20.0)
        self.declare_parameter("min_valid_pixels", 350)
        self.declare_parameter("min_fill_ratio", 0.010)

        # Publish / decision rate
        self.declare_parameter("publish_hz", 15.0)

        # Distance smoothing
        self.declare_parameter("smooth_alpha", 0.55)

        # Direction stability
        self.declare_parameter("switch_margin", 1.25)
        self.declare_parameter("center_priority", 1.20)

        # Calibration offset if depth optical center is not aligned with headset center.
        # Positive value shifts logical center to the right.
        self.declare_parameter("center_offset_norm", 0.20)

        self.depth_topic = self.get_parameter("depth_topic").value
        self.publish_topic = self.get_parameter("publish_topic").value
        self.depth_scale = float(self.get_parameter("depth_scale").value)
        self.min_distance = float(self.get_parameter("min_distance").value)
        self.max_distance = float(self.get_parameter("max_distance").value)
        self.depth_hfov = float(self.get_parameter("depth_hfov").value)
        self.roi_y_min = float(self.get_parameter("roi_y_min").value)
        self.roi_y_max = float(self.get_parameter("roi_y_max").value)
        self.depth_percentile = float(self.get_parameter("depth_percentile").value)
        self.min_valid_pixels = int(self.get_parameter("min_valid_pixels").value)
        self.min_fill_ratio = float(self.get_parameter("min_fill_ratio").value)
        self.publish_hz = float(self.get_parameter("publish_hz").value)
        self.smooth_alpha = float(self.get_parameter("smooth_alpha").value)
        self.switch_margin = float(self.get_parameter("switch_margin").value)
        self.center_priority = float(self.get_parameter("center_priority").value)
        self.center_offset_norm = float(self.get_parameter("center_offset_norm").value)

        self.bridge = CvBridge()
        self.last_publish_time = 0.0
        self.last_log_time = 0.0

        self.zone_dist_smooth = [None, None, None, None, None]
        self.active_zone = None
        self.active_score = 0.0

        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )

        self.sub = self.create_subscription(
            Image,
            self.depth_topic,
            self.depth_callback,
            qos
        )

        self.pub = self.create_publisher(DetectedObject, self.publish_topic, 20)

        self.get_logger().info(
            f"DepthHapticNode calibrated for Astra Pro | "
            f"HFOV={self.depth_hfov}deg | topic={self.depth_topic} | "
            f"range={self.min_distance}-{self.max_distance}m | hz={self.publish_hz}"
        )

    def depth_callback(self, msg: Image):
        now = time.monotonic()
        min_period = 1.0 / max(1.0, self.publish_hz)

        if now - self.last_publish_time < min_period:
            return

        try:
            depth_raw = self.bridge.imgmsg_to_cv2(msg, desired_encoding="passthrough")
        except CvBridgeError as e:
            self.get_logger().warn(f"Depth conversion error: {e}")
            return

        depth = np.asarray(depth_raw)

        if depth.size == 0:
            return

        if depth.dtype == np.float32 or depth.dtype == np.float64:
            depth_m = depth.astype(np.float32)
        else:
            depth_m = depth.astype(np.float32) / self.depth_scale

        h, w = depth_m.shape[:2]

        y1 = int(h * self.roi_y_min)
        y2 = int(h * self.roi_y_max)
        y1 = max(0, min(h - 1, y1))
        y2 = max(y1 + 1, min(h, y2))

        roi = depth_m[y1:y2, :]

        # Equal 5 zones using the depth image itself
        zone_edges = [0.00, 0.20, 0.40, 0.60, 0.80, 1.00]

        zone_results = []

        for i in range(5):
            x1 = int(w * zone_edges[i])
            x2 = int(w * zone_edges[i + 1])

            zone = roi[:, x1:x2]

            valid = zone[
                np.isfinite(zone)
                & (zone > self.min_distance)
                & (zone < self.max_distance)
            ]

            zone_area = max(1, zone.shape[0] * zone.shape[1])
            fill_ratio = valid.size / zone_area

            if valid.size < self.min_valid_pixels or fill_ratio < self.min_fill_ratio:
                self.zone_dist_smooth[i] = None
                continue

            dist = float(np.percentile(valid, self.depth_percentile))

            old = self.zone_dist_smooth[i]
            if old is None:
                smooth = dist
            else:
                smooth = self.smooth_alpha * dist + (1.0 - self.smooth_alpha) * old

            self.zone_dist_smooth[i] = smooth

            # Danger score: closer distance = higher score
            # Center gets slight priority for walking safety
            zone_weight = self.center_priority if i == 2 else 1.0
            score = zone_weight / max(smooth, 0.01)

            zone_results.append((i, smooth, score))

        if not zone_results:
            return

        candidate_zone, candidate_dist, candidate_score = max(zone_results, key=lambda x: x[2])

        # Hysteresis: do not switch direction unless new zone is clearly more dangerous
        if self.active_zone is not None:
            current = [z for z in zone_results if z[0] == self.active_zone]
            if current:
                _, current_dist, current_score = current[0]
                if candidate_zone != self.active_zone and candidate_score < current_score * self.switch_margin:
                    candidate_zone = self.active_zone
                    candidate_dist = current_dist
                    candidate_score = current_score

        self.active_zone = candidate_zone
        self.active_score = candidate_score

        # Convert zone to angle using Astra depth HFOV
        zone_center_norm = (candidate_zone + 0.5) / 5.0
        logical_center = 0.5 + self.center_offset_norm
        angle = -((zone_center_norm - logical_center) * self.depth_hfov)

        direction = "ahead"
        if angle < -8.0:
            direction = "left"
        elif angle > 8.0:
            direction = "right"

        zone_width = w / 5.0
        center_x = int((candidate_zone + 0.5) * zone_width)
        center_y = int((y1 + y2) / 2)

        out = DetectedObject()
        out.class_name = "obstacle"
        out.distance_meters = float(candidate_dist)
        out.angle_degrees = float(angle)
        out.direction = direction
        out.confidence = 1.0
        out.center_x = center_x
        out.center_y = center_y

        self.pub.publish(out)
        self.last_publish_time = now

        if now - self.last_log_time > 0.5:
            self.get_logger().info(
                f"[DEPTH] zone={candidate_zone} | angle={angle:+.1f}deg | "
                f"dist={candidate_dist:.2f}m | direction={direction} | "
                f"score={candidate_score:.2f}"
            )
            self.last_log_time = now


def main(args=None):
    rclpy.init(args=args)
    node = DepthHapticNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
