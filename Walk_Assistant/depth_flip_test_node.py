#!/usr/bin/env python3
import cv2
import numpy as np
import rclpy

from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class DepthFlipTestNode(Node):
    def __init__(self):
        super().__init__("depth_flip_test_node")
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

        self.pub_h = self.create_publisher(Image, "/camera/depth/image_hflip", qos)
        self.pub_v = self.create_publisher(Image, "/camera/depth/image_vflip", qos)
        self.pub_r = self.create_publisher(Image, "/camera/depth/image_rot180", qos)

        self.get_logger().info("Depth flip test node started.")
        self.get_logger().info("Publishing:")
        self.get_logger().info("/camera/depth/image_hflip")
        self.get_logger().info("/camera/depth/image_vflip")
        self.get_logger().info("/camera/depth/image_rot180")

    def make_msg(self, arr, header, encoding):
        out = self.bridge.cv2_to_imgmsg(arr, encoding=encoding)
        out.header = header
        return out

    def cb(self, msg):
        try:
            img = self.bridge.imgmsg_to_cv2(msg, desired_encoding="passthrough")
            img = np.asarray(img)

            hflip = cv2.flip(img, 1)
            vflip = cv2.flip(img, 0)
            rot180 = cv2.flip(img, -1)

            self.pub_h.publish(self.make_msg(hflip, msg.header, msg.encoding))
            self.pub_v.publish(self.make_msg(vflip, msg.header, msg.encoding))
            self.pub_r.publish(self.make_msg(rot180, msg.header, msg.encoding))

        except Exception as e:
            self.get_logger().warn(f"Flip error: {e}")


def main():
    rclpy.init()
    node = DepthFlipTestNode()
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
