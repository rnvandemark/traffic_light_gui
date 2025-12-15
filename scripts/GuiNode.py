from PyQt5.QtCore import QThread

from rclpy import spin as rclpy_spin, shutdown as rclpy_shutdown
from rclpy.node import Node
from rclpy.action import ActionClient

from scripts import GuiUtils

import traffic_light_names_constants
from traffic_light_playback_interfaces.srv import RequestPlaybackCommand
from traffic_light_playback_interfaces.action import DownloadAudio, \
    PlaySoundFile, AnalyzeSoundFile
from traffic_light_playback_interfaces.msg import OnsetDetectionAlgorithms, \
    WindowingAlgorithms, RhythmDetectionAlgorithms, LabeledAudioCharacteristics

#
# Class definitions
#

## A very simple QThread to run the ROS spin routine.
class SimpleRosThread(QThread):

    ## The constructor.
    #  @param self The object pointer.
    #  @param node The ROS node to async spin.
    #  @param parent This object's optional Qt parent.
    def __init__(self, node, parent=None):
        super(SimpleRosThread, self).__init__(parent)
        self.node = node

    ## Do the ROS spin routine until ROS has shutdown.
    #  @param self The object pointer.
    def run(self):
        self.node.log_info("Starting ROS spin.")
        rclpy_spin(self.node)
        self.node.log_info("Exiting ROS spin.")

## A class that owns all ROS elements, acting as the means of ROS connectivity for the smart home GUI.
class GuiNode(Node):

    ## The constructor.
    #  @param self The object pointer.
    #  @param qt_parent The Qt object used to interact with the Qt framework.
    def __init__(self, qt_parent):
        super(GuiNode, self).__init__("traffic_light_gui")

        #
        # ROS publishers
        #

        # None

        #
        # ROS subscribers
        #

        # None

        #
        # ROS service clients
        #

        self.request_playback_command_cli = self.create_client(
            RequestPlaybackCommand,
            traffic_light_names_constants.services.REQUEST_PLAYBACK_COMMAND
        )

        #
        # ROS action clients
        #

        self.download_audio_act = ActionClient(
            self,
            DownloadAudio,
            traffic_light_names_constants.actions.DOWNLOAD_AUDIO
        )

        self.analyze_audio_act = ActionClient(
            self,
            AnalyzeSoundFile,
            traffic_light_names_constants.actions.ANALYZE_SOUND_FILE
        )

        self.play_sound_file_act = ActionClient(
            self,
            PlaySoundFile,
            traffic_light_names_constants.actions.PLAY_SOUND_FILE
        )

        # Local variable(s)
        self.qt_parent = qt_parent
        self.ros_thread = SimpleRosThread(self, self.qt_parent)

        # Done
        self.log_info("Started.")

    ## Log info to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_info(self, smsg):
        self.get_logger().info(smsg)

    ## Log debug to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_debug(self, smsg):
        self.get_logger().debug(smsg)

    ## Log warn to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_warn(self, smsg):
        self.get_logger().warn(smsg)

    ## Log err to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_err(self, smsg):
        self.get_logger().error(smsg)

    ## Log fatal to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_fatal(self, smsg):
        self.get_logger().fatal(smsg)

    ## Log fatal to ROSOUT.
    #  @param self The object pointer.
    #  @param smsg The string message to log.
    def log_fatal(self, smsg):
        self.get_logger().fatal(smsg)

    ## With the node already configured, do any startup operations.
    #  @param self The object pointer.
    def traffic_light_start(self):
        self.ros_thread.start()

    ## With the node running, do any stop operations.
    #  @param self The object pointer.
    def traffic_light_stop(self):
        rclpy_shutdown()
        self.ros_thread.wait()

    ## Publish the given ROS msg playback command.
    #  @param self The object pointer.
    #  @param command The playback command to issue.
    def send_playback_command(self, command):
        req = RequestPlaybackCommand.Request()
        req.cmd = command
        resp = self.request_playback_command_cli.call(req)
        if resp.success:
            self.log_info("Successfully sent sound playback command [{0}].".format(command))
        else:
            self.log_error("Error sending sound playback command [{0}].".format(command))

    ## Place a request to download a YouTube video with the specified ID.
    #  @param self The object pointer.
    #  @param feedback_callback The callback function to handle feedback from the action server.
    #  @param video_id The unique ID of the YouTube video.
    #  @param quality The desired quality of the downloaded audio.
    #  @param file_formats_data The desired file formats.
    #  @return The future object created for the goal request.
    def queue_youtube_video_for_download(
            self,
            feedback_callback,
            video_id,
            quality=DownloadAudio.Goal.QUALITY_320,
            file_formats_data=["m4a", "wav"]
    ):
        return GuiUtils.send_action_goal_async(
            self.download_audio_act,
            DownloadAudio.Goal(
                video_id=video_id,
                quality=quality,
                file_formats=file_formats_data),
            fb_cb=feedback_callback
        )

    ## Place a request to analyze the audio of a sound file at the specified path.
    #  @param self The object pointer.
    #  @param feedback_callback The callback function to handle feedback from the action server.
    #  @param local_url The absolute filename of the sound file saved locally.
    #  @param onset_alg The algorithm to use for onset detection.
    #  @param rhythm_alg The algorithm to use for rhythm/beat detection.
    #  @param window_alg The algorithm to use for windowing.
    #  @return The future object created for the goal request.
    def request_audio_analysis(
            self,
            feedback_callback,
            local_url,
            onset_alg=OnsetDetectionAlgorithms.HFC,
            rhythm_alg=RhythmDetectionAlgorithms.MULTIFEATURE,
            window_alg=WindowingAlgorithms.HAMMING
    ):
        return GuiUtils.send_action_goal_async(
            self.analyze_audio_act,
            AnalyzeSoundFile.Goal(
                local_url=local_url,
                onset=OnsetDetectionAlgorithms(alg=onset_alg),
                rhythm=RhythmDetectionAlgorithms(alg=rhythm_alg),
                window=WindowingAlgorithms(alg=window_alg)),
            fb_cb=feedback_callback
        )

    ## Place a request to play the sound file at the specified path.
    #  @param self The object pointer.
    #  @param feedback_callback The callback function to handle feedback from the action server.
    #  @param local_url The absolute filename of the sound file saved locally.
    #  @param characteristics The characteristics of the audio found from analysis.
    #  @return The future object created for the goal request.
    def request_play_sound_file(self, feedback_callback, local_url, characteristics):
        return GuiUtils.send_action_goal_async(
            self.play_sound_file_act,
            PlaySoundFile.Goal(labeled_audio_characteristics=LabeledAudioCharacteristics(
                local_url=local_url,
                characteristics=characteristics
            )),
            fb_cb=feedback_callback
        )
