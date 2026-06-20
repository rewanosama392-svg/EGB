#!/usr/bin/env python3

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, LogInfo
from launch.launch_description_sources import AnyLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution

from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    astra_launch = PathJoinSubstitution([
        FindPackageShare("astra_camera"),
        "launch",
        "astra_pro.launch.xml"
    ])

    return LaunchDescription([
        LogInfo(msg="[ blind_assist depth-only ] Starting fast haptic system without YOLO..."),

        DeclareLaunchArgument("gpio_mode", default_value="simulate"),
        DeclareLaunchArgument("haptic_depth_scale", default_value="500.0"),
        DeclareLaunchArgument("min_distance", default_value="0.25"),
        DeclareLaunchArgument("max_distance", default_value="3.0"),
        DeclareLaunchArgument("publish_hz", default_value="15.0"),
        DeclareLaunchArgument("smooth_alpha", default_value="0.65"),

        IncludeLaunchDescription(
            AnyLaunchDescriptionSource(astra_launch),
            launch_arguments={
                "use_uvc_camera": "false",
                "enable_color": "false",
            }.items()
        ),

        Node(
            package="blind_assist",
            executable="depth_haptic_node.py",
            name="depth_haptic_node",
            output="screen",
            parameters=[{
                "depth_scale": LaunchConfiguration("haptic_depth_scale"),
                "min_distance": LaunchConfiguration("min_distance"),
                "max_distance": LaunchConfiguration("max_distance"),
                "publish_hz": LaunchConfiguration("publish_hz"),
                "smooth_alpha": LaunchConfiguration("smooth_alpha"),
                "depth_hfov": 58.4,
                "roi_y_min": 0.25,
                "roi_y_max": 0.85,
                "depth_percentile": 15.0,
                "min_valid_pixels": 80,
            }]
        ),

        Node(
            package="blind_assist",
            executable="solenoid_controller_node.py",
            name="solenoid_controller_node",
            output="screen",
            parameters=[{
                "gpio_mode": LaunchConfiguration("gpio_mode"),
                "solenoid_pins": [23, 22, 27, 18, 17],
            }]
        ),
    ])
