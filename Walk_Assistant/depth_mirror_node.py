#!/usr/bin/env python3
import cv2
import numpy as np
import rclpy

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class DepthMirrorNode(Node):
    def __init__(self):
        super().__init__("depth_mirror_node")

        self.bridge = CvBridge()

        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=1
        )

        self.sub = self.create_subscription(
            Image,
            "/camera/depth/image_raw",
            self.cb,
            qos
        )

        self.pub = self.create_publisher(
            Image,
            "/camera/depth/image_mirrored",
            qos
        )

        self.get_logger().info("Depth mirror node started.")
        self.get_logger().info("Publishing: /camera/depth/image_mirrored")

    def cb(self, msg):
        try:
            img = self.bridge.imgmsg_to_cv2(msg, desired_encoding="passthrough")
            flipped = cv2.flip(np.asarray(img), 1)

            out = self.bridge.cv2_to_imgmsg(flipped, encoding=msg.encoding)
            out.header = msg.header

            self.pub.publish(out)

        except Exception as e:
            self.get_logger().warn(f"Mirror error: {e}")


def main():
    rclpy.init()
    node = DepthMirrorNode()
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
