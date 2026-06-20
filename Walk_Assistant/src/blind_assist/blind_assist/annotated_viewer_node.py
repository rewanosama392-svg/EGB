#!/usr/bin/env python3
import os
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy


class AnnotatedViewerNode(Node):
    def __init__(self):
        super().__init__('annotated_viewer_node')

        self.declare_parameter('image_topic', '/egb/annotated_image')
        self.image_topic = self.get_parameter('image_topic').value

        self.bridge = CvBridge()

        qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.BEST_EFFORT
        )

        self.sub = self.create_subscription(
            Image,
            self.image_topic,
            self.image_callback,
            qos
        )

        cv2.namedWindow('EGB AI Camera', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('EGB AI Camera', 960, 720)

        self.get_logger().info(f'Live annotated camera viewer started: {self.image_topic}')
        self.get_logger().info('Press Q inside the camera window to close viewer.')

    def image_callback(self, msg):
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        cv2.imshow('EGB AI Camera', frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            rclpy.shutdown()

    def destroy_node(self):
        cv2.destroyAllWindows()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = AnnotatedViewerNode()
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
