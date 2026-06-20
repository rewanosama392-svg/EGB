#!/usr/bin/env python3
"""
alert_node.py
=============
تحذيرات صوتية للخطيرة فقط — بتستقبل من /priority_objects.
"""
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from blind_assist.msg import DetectedObject

ARABIC = {
    'person':'شخص','car':'سيارة','truck':'شاحنة','bus':'حافلة',
    'motorcycle':'دراجة نارية','bicycle':'دراجة','train':'قطار',
    'fire hydrant':'صنبور إطفاء','stop sign':'لافتة توقف',
    'parking meter':'عداد주차','chair':'كرسي','couch':'أريكة',
    'dining table':'طاولة','bed':'سرير','toilet':'مرحاض',
    'potted plant':'نبتة','bench':'مقعد',
}


class AlertNode(Node):

    def __init__(self):
        super().__init__('alert_node')

        self.declare_parameter('cooldown_seconds',   2.0)
        self.declare_parameter('high_priority_dist', 1.0)

        self.cooldown       = float(self.get_parameter('cooldown_seconds').value)
        self.high_prio_dist = float(self.get_parameter('high_priority_dist').value)
        self._last: dict    = {}

        self.create_subscription(
            DetectedObject, '/priority_objects',
            self.cb, 20)

        self.pub = self.create_publisher(String, '/voice_alert', 10)
        self.get_logger().info('AlertNode ready — listening to /priority_objects')

    def cb(self, msg: DetectedObject):
        name = msg.class_name
        dist = float(msg.distance_meters)
        ang  = float(msg.angle_degrees)

        if dist <= 0:
            return

        high = dist < self.high_prio_dist
        key  = (name, round(ang / 15) * 15)  # cooldown per name+zone

        now  = time.monotonic()
        if not high and now - self._last.get(key, 0) < self.cooldown:
            return
        self._last[key] = now

        name_ar = ARABIC.get(name, name)

        # الاتجاه بالدرجات
        if ang < -15:
            dir_ar = f'على اليسار {abs(ang):.0f} درجة'
        elif ang > 15:
            dir_ar = f'على اليمين {ang:.0f} درجة'
        else:
            dir_ar = 'أمامك مباشرة'

        if dist < 1.0:
            dist_ar = f'{int(dist*100)} سنتيمتر'
        else:
            dist_ar = f'{dist:.1f} متر'

        prefix = '⚠️ تحذير: ' if high else ''
        text   = f'{prefix}{name_ar} {dir_ar} — {dist_ar}'

        out      = String()
        out.data = text
        self.pub.publish(out)
        self.get_logger().info(f'[ALERT] {text}')


def main(args=None):
    rclpy.init(args=args)
    node = AlertNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
