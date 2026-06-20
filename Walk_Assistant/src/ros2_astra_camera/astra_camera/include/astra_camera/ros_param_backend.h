#pragma once
#include <rclcpp/rclcpp.hpp>
#include <functional>
#include <vector>
namespace astra_camera {
class ParametersBackend {
 public:
  explicit ParametersBackend(rclcpp::Node* node);
  ~ParametersBackend();
  void addOnSetParametersCallback(
      std::function<rcl_interfaces::msg::SetParametersResult(
          const std::vector<rclcpp::Parameter>&)> callback);
 private:
  rclcpp::Node* node_;
  rclcpp::Logger logger_;
  rclcpp::node_interfaces::OnSetParametersCallbackHandle::SharedPtr ros_callback_;
};
}  // namespace astra_camera
