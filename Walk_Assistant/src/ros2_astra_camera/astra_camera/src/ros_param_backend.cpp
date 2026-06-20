#include "astra_camera/ros_param_backend.h"
namespace astra_camera {
ParametersBackend::ParametersBackend(rclcpp::Node *node)
    : node_(node), logger_(node_->get_logger()) {}
ParametersBackend::~ParametersBackend() {
  ros_callback_.reset();
}
void ParametersBackend::addOnSetParametersCallback(
    std::function<rcl_interfaces::msg::SetParametersResult(
        const std::vector<rclcpp::Parameter>&)> callback) {
  ros_callback_ = node_->add_on_set_parameters_callback(callback);
}
}  // namespace astra_camera
