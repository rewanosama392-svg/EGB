#!/usr/bin/env python3
import json
import threading
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from blind_assist.msg import DetectedObject

# ── Zones مع overlap ──────────────────────────────────────────────────────────
SOLENOID_ZONES = [
    (-65, -25),   # 0 — يسار بعيد
    (-40,  -5),   # 1 — يسار وسط
    (-18, +18),   # 2 — مركز
    ( +5, +40),   # 3 — يمين وسط
    (+25, +65),   # 4 — يمين بعيد
]


def angle_to_solenoids(angle: float) -> list:
    """
    Calibrated mapping after Astra Pro depth center offset.

    Current depth calibration makes:
    - center around angle 0.0
    - right zone around +11.7
    - left zone around -11.7 / -23.4

    So +11.7 must activate the far-right solenoid [4],
    not solenoid [3].
    """
    angle = float(angle)

    if angle <= -18.0:
        return [0]   # far left
    elif angle < -5.0:
        return [1]   # left
    elif angle <= 5.0:
        return [2]   # center
    elif angle < 10.0:
        return [3]   # slight right
    else:
        return [4]   # right / far right


def dist_to_interval(dist: float):
    """
    Gradual haptic intensity:
    closer obstacle  -> faster pulses
    farther obstacle -> slower pulses

    This changes pulse interval continuously instead of fixed hard steps.
    """
    try:
        d = float(dist)
    except Exception:
        return None

    min_dist = 0.25
    max_dist = 3.00

    # interval in seconds
    fastest = 0.07
    slowest = 1.10

    if d >= max_dist:
        return None

    d = max(min_dist, min(max_dist, d))

    # t=0 near, t=1 far
    t = (d - min_dist) / (max_dist - min_dist)

    interval = fastest + t * (slowest - fastest)
    return float(interval)


class SolenoidControllerNode(Node):

    def __init__(self):
        super().__init__('solenoid_controller_node')

        self.declare_parameter('gpio_mode',     'simulate')
        self.declare_parameter('solenoid_pins', [23, 22, 27, 18, 17])

        self.gpio_mode     = self.get_parameter('gpio_mode').value
        self.solenoid_pins = list(self.get_parameter('solenoid_pins').value)

        self._gpio = None
        if self.gpio_mode == 'gpio':
            try:
                import RPi.GPIO as GPIO
                self._gpio = GPIO
                GPIO.setmode(GPIO.BCM)
                for pin in self.solenoid_pins:
                    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)
                self.get_logger().info('GPIO ready (BCM)')
            except Exception as e:
                self.get_logger().error(f'GPIO failed → simulate: {e}')
                self.gpio_mode = 'simulate'

        self.cmd_pub = self.create_publisher(String, '/solenoid_commands', 10)

        self.create_subscription(
            DetectedObject, '/priority_objects',
            self.priority_cb, 20)

        self._active   = set()
        self._interval = None
        self._lock     = threading.Lock()
        self._running  = True
        self._last_time = 0.0

        threading.Thread(target=self._pulse_loop, daemon=True).start()
        self.create_timer(0.3, self._check_stale)

        self.get_logger().info(
            f'SolenoidController ready | mode={self.gpio_mode}')

    def priority_cb(self, msg: DetectedObject):
        angle    = float(msg.angle_degrees)
        dist     = float(msg.distance_meters)
        interval = dist_to_interval(dist)
        sols     = angle_to_solenoids(angle)

        with self._lock:
            self._last_time = time.monotonic()
            if interval is None or not sols:
                self._active   = set()
                self._interval = None
            else:
                self._active   = set(sols)
                self._interval = interval

        self.get_logger().info(
            f'[SOL] {msg.class_name} | '
            f'angle={angle:+.1f}deg | '
            f'dist={dist:.2f}m | '
            f'solenoids={sols} | '
            f'interval={interval}s')

    def _check_stale(self):
        with self._lock:
            if self._last_time > 0 and \
               time.monotonic() - self._last_time > 0.8:
                self._active   = set()
                self._interval = None

    def _pulse_loop(self):
        while self._running:
            with self._lock:
                active   = set(self._active)
                interval = self._interval
            if active and interval:
                self._fire(active, interval)
                time.sleep(interval)
            else:
                time.sleep(0.07)

    def _fire(self, indices: set, interval: float):
        for idx in indices:
            cmd = {'solenoid': idx,
                   'interval_ms': int(interval * 1000),
                   'active': True}
            m      = String()
            m.data = json.dumps(cmd)
            self.cmd_pub.publish(m)

            if self.gpio_mode == 'simulate':
                self.get_logger().info(
                    f'[SIM] solenoid[{idx}] '
                    f'pin={self.solenoid_pins[idx]} CLICK')
            elif self._gpio:
                pin = self.solenoid_pins[idx]
                threading.Thread(
                    target=self._pulse_gpio,
                    args=(pin,), daemon=True).start()

    def _pulse_gpio(self, pin: int):
        try:
            self._gpio.output(pin, self._gpio.HIGH)
            time.sleep(0.07)
            self._gpio.output(pin, self._gpio.LOW)
        except Exception as e:
            self.get_logger().error(f'GPIO pin {pin}: {e}')

    def destroy_node(self):
        self._running = False
        if self._gpio:
            try:
                self._gpio.cleanup()
            except Exception:
                pass
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = SolenoidControllerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
