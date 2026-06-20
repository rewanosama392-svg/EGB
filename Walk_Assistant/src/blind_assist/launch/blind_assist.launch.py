import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, LogInfo
from launch.conditions import IfCondition
from launch.launch_description_sources import AnyLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():

    args = [
        DeclareLaunchArgument('model_path',
            default_value=os.path.join(
                os.path.expanduser('~'), 'models', 'yolov8n.pt')),
        DeclareLaunchArgument('conf_thresh', default_value='0.35'),

        # System detection range
        DeclareLaunchArgument('max_distance', default_value='3.0'),

        # What appears on the live camera overlay
        DeclareLaunchArgument('display_max_distance', default_value='1.0'),

        DeclareLaunchArgument('camera_hfov', default_value='60.0'),
        DeclareLaunchArgument('min_bbox_area', default_value='500'),
        DeclareLaunchArgument('mirror_image', default_value='true'),

        # Speed params
        DeclareLaunchArgument('yolo_imgsz', default_value='224'),
        DeclareLaunchArgument('process_every_n_frames', default_value='6'),
        DeclareLaunchArgument('torch_threads', default_value='2'),
        DeclareLaunchArgument('max_det', default_value='12'),

        DeclareLaunchArgument('cooldown_seconds', default_value='2.0'),
        DeclareLaunchArgument('high_priority_dist', default_value='1.0'),
        DeclareLaunchArgument('window_seconds', default_value='0.15'),
        DeclareLaunchArgument('gpio_mode', default_value='simulate'),

        # Show annotated camera window automatically
        DeclareLaunchArgument('show_viewer', default_value='false'),
        DeclareLaunchArgument('publish_annotated', default_value='false'),
        DeclareLaunchArgument('viewer_width', default_value='480'),
        DeclareLaunchArgument('viewer_height', default_value='360'),
    ]

    orbbec = IncludeLaunchDescription(
        AnyLaunchDescriptionSource(
            os.path.join(
                get_package_share_directory('astra_camera'),
                'launch', 'astra_pro.launch.xml')
        ),
        launch_arguments={
            'use_uvc_camera': 'true',
            'enable_color': 'true',
            'uvc_vendor_id': '0x2bc5',
            'uvc_product_id': '0x050e',
        }.items(),
    )

    camera = Node(
        package='blind_assist',
        executable='camera_processor_node.py',
        name='camera_processor_node',
        output='screen',
        parameters=[{
            'model_path': LaunchConfiguration('model_path'),
            'conf_thresh': LaunchConfiguration('conf_thresh'),
            'max_distance': LaunchConfiguration('max_distance'),
            'display_max_distance': LaunchConfiguration('display_max_distance'),
            'camera_hfov': LaunchConfiguration('camera_hfov'),
            'min_bbox_area': LaunchConfiguration('min_bbox_area'),
            'mirror_image': LaunchConfiguration('mirror_image'),
            'yolo_imgsz': LaunchConfiguration('yolo_imgsz'),
            'process_every_n_frames': LaunchConfiguration('process_every_n_frames'),
            'torch_threads': LaunchConfiguration('torch_threads'),
            'max_det': LaunchConfiguration('max_det'),
            'viewer_width': LaunchConfiguration('viewer_width'),
            'viewer_height': LaunchConfiguration('viewer_height'),
            'publish_annotated': LaunchConfiguration('publish_annotated'),
        }],
    )

    viewer = Node(
        package='blind_assist',
        executable='annotated_viewer_node.py',
        name='annotated_viewer_node',
        output='screen',
        condition=IfCondition(LaunchConfiguration('show_viewer')),
        parameters=[{
            'image_topic': '/egb/annotated_image',
        }],
    )

    priority = Node(
        package='blind_assist',
        executable='priority_filter_node.py',
        name='priority_filter_node',
        output='screen',
        parameters=[{
            'window_seconds': LaunchConfiguration('window_seconds'),
        }],
    )

    alert = Node(
        package='blind_assist',
        executable='alert_node.py',
        name='alert_node',
        output='screen',
        parameters=[{
            'cooldown_seconds': LaunchConfiguration('cooldown_seconds'),
            'high_priority_dist': LaunchConfiguration('high_priority_dist'),
        }],
    )

    solenoid = Node(
        package='blind_assist',
        executable='solenoid_controller_node.py',
        name='solenoid_controller_node',
        output='screen',
        parameters=[{
            'gpio_mode': LaunchConfiguration('gpio_mode'),
        }],
    )

    return LaunchDescription([
        *args,
        LogInfo(msg='[ blind_assist v4 annotated-fast ] Starting...'),
        orbbec,
        camera,
        viewer,
        priority,
        alert,
        solenoid,
    ])
