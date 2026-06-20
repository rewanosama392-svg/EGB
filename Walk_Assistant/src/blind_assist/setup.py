from setuptools import setup, find_packages
import os
from glob import glob

package_name = 'blind_assist'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        # Register the package with ament index
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        # Include package.xml
        ('share/' + package_name, ['package.xml']),
        # Include launch files
        (os.path.join('share', package_name, 'launch'),
            glob('launch/*.launch.py')),
        # Include message definitions
        (os.path.join('share', package_name, 'msg'),
            glob('msg/*.msg')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='BlindAssist Developer',
    maintainer_email='dev@blindassist.local',
    description='Blind assistance smart glasses system — YOLOv8n + Orbbec Dabai on LIMO ROS2',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'camera_processor_node = blind_assist.camera_processor_node:main',
            'alert_node = blind_assist.alert_node:main',
        ],
    },
)
