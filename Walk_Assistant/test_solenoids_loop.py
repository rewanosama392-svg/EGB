#!/usr/bin/env python3
import time
import RPi.GPIO as GPIO

# BCM GPIO pins
PINS = [17, 18, 27, 22, 23]

PULSE_TIME = 0.15   # مدة النبضة الواحدة بالثواني
REST_TIME  = 0.35   # راحة بين كل نبضة
REPEATS    = 3      # كل سولينويد يشتغل كام مرة

GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

try:
    # Setup all pins as output and OFF
    for pin in PINS:
        GPIO.setup(pin, GPIO.OUT)
        GPIO.output(pin, GPIO.LOW)

    print("Starting solenoid test...")
    print("Pins:", PINS)

    for index, pin in enumerate(PINS):
        print(f"\nTesting Solenoid {index} on GPIO{pin}")

        for r in range(REPEATS):
            print(f"  Pulse {r + 1}/{REPEATS}")

            GPIO.output(pin, GPIO.HIGH)
            time.sleep(PULSE_TIME)

            GPIO.output(pin, GPIO.LOW)
            time.sleep(REST_TIME)

        time.sleep(0.7)

    print("\nTest finished successfully.")

except KeyboardInterrupt:
    print("\nStopped by user.")

finally:
    print("Turning all solenoids OFF...")
    for pin in PINS:
        try:
            GPIO.output(pin, GPIO.LOW)
        except Exception:
            pass
    GPIO.cleanup()
