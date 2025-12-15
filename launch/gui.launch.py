from launch import LaunchDescription
from launch.actions import Shutdown
from launch_ros.actions import Node
from os.path import join as ojoin

def generate_launch_description():
    desc = LaunchDescription()
    desc.add_action(Node(
        package="traffic_light_gui",
        executable="traffic_light_gui",
        namespace="traffic_light",
        on_exit=Shutdown(),
    ))
    return desc
