cmake_minimum_required(VERSION 3.8)
project(blind_assist)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/DetectedObject.msg"
  DEPENDENCIES std_msgs
)

install(PROGRAMS
  blind_assist/camera_processor_node.py
  blind_assist/alert_node.py
  blind_assist/visualizer_node.py
  blind_assist/annotated_viewer_node.py
  blind_assist/priority_filter_node.py
  blind_assist/solenoid_controller_node.py
  blind_assist/depth_haptic_node.py
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY launch msg
  DESTINATION share/${PROJECT_NAME}/
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
