#!/usr/bin/env python3
import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy


class CameraViewerNode(Node):
    def __init__(self):
        super().__init__('camera_viewer_node')

        self.declare_parameter('image_topic', '/camera/color/image_raw')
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

        self.get_logger().info(f'Camera viewer started on {self.image_topic}')
        self.get_logger().info('Press Q inside the image window to close.')

    def image_callback(self, msg):
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        cv2.imshow('EGB Live Camera', frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            rclpy.shutdown()

    def destroy_node(self):
        cv2.destroyAllWindows()
        super().destroy_node()


def main():
    rclpy.init()
    node = CameraViewerNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
