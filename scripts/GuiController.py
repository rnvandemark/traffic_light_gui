from sys import argv as sargv
from collections import OrderedDict

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from rclpy import init as rclpy_init
from traffic_light_playback_interfaces.msg import PlaybackUpdate
from traffic_light_playback_interfaces.srv import RequestPlaybackCommand

from scripts import GuiUtils
from scripts.GuiNode import GuiNode
from scripts.YouTubeVideoListing import YouTubeVideoListing

#
# Constants
#

# None

#
# Class definitions
#

## A class to describe a sound file as it moves through the download, analysis,
#  etc. pipeline.
class QueuedAudio(object):

    ## The constructor.
    #  @param self The object pointer.
    #  @param youtube_listing_dict The result from the original YouTube query.
    def __init__(self, youtube_listing_dict):
        self.youtube_listing_dict = youtube_listing_dict
        self.local_url = None
        self.characteristics = None

## A class used to pipe data back and forth from the audio download action server.
class AudioDownloadManager(object):

    ## The constructor.
    #  @param self The object pointer.
    #  @param controller The GUI controller.
    def __init__(self, controller):
        self.video_id = None
        self.controller = controller
        self.send_audio_download_goal_future = None
        self.audio_download_result_future = None

    ## Send a goal to the action server to start a download.
    #  @param self The object pointer.
    #  @param video_id The unique video ID according to YouTube.
    def send_goal(self, video_id):
        self.video_id = video_id
        self.send_audio_download_goal_future = self.controller.gui_node.queue_youtube_video_for_download(
            self.handle_feedback,
            self.video_id
        )
        if self.send_audio_download_goal_future:
            self.send_audio_download_goal_future.add_done_callback(self.handle_request_response)
            return True
        else:
            return False

    ## Callback for the download request's result (accepted or rejected?).
    #  @param self The object pointer.
    #  @param future The finished future object containing the response.
    def handle_request_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.controller.gui_node.log_err(
                "Audio download request was rejected: '{0}'".format(self.video_id)
            )
        else:
            self.audio_download_result_future = goal_handle.get_result_async()
            self.audio_download_result_future.add_done_callback(self.handle_result)

    ## Callback for a download's feedback updates.
    #  @param self The object pointer.
    #  @param feedback The download's feedback.
    def handle_feedback(self, feedback):
        completion = feedback.feedback.completion
        self.controller.audio_download_completion_updated.emit(self.video_id, completion)
        self.controller.gui_node.log_debug(
            "Download of '{0}' {1}% complete.".format(self.video_id, completion)
        )

    ## Callback for a download's result.
    #  @param self The object pointer.
    #  @param future The finished future object containing the result's value.
    def handle_result(self, future):
        result = future.result().result
        self.controller.handle_completed_video_download(
            self.video_id,
            result.local_urls
        )

## A class used to pipe data back and forth from the audio analysis action server.
class AudioAnalysisManager(object):

    ## The constructor.
    #  @param self The object pointer.
    #  @param controller The GUI controller.
    def __init__(self, controller):
        self.video_id = None
        self.local_url = None
        self.controller = controller
        self.send_audio_analysis_goal_future = None
        self.audio_analysis_result_future = None

    ## Send a goal to the action server to start audio analysis.
    #  @param self The object pointer.
    #  @param video_id The unique video ID according to YouTube.
    #  @param local_url The local file URL of the sound file to analyze.
    def send_goal(self, video_id, local_url):
        self.video_id = video_id
        self.local_url = local_url
        self.send_audio_analysis_goal_future = self.controller.gui_node.request_audio_analysis(
            self.handle_feedback,
            self.local_url
        )
        if self.send_audio_analysis_goal_future:
            self.send_audio_analysis_goal_future.add_done_callback(self.handle_request_response)
            return True
        else:
            return False

    ## Callback for the analysis request's result (accepted or rejected?).
    #  @param self The object pointer.
    #  @param future The finished future object containing the response.
    def handle_request_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.controller.gui_node.log_err(
                "Audio analysis request was rejected: '{0}'".format(self.video_id)
            )
        else:
            self.audio_analysis_result_future = goal_handle.get_result_async()
            self.audio_analysis_result_future.add_done_callback(self.handle_result)

    ## Callback for an analysis' feedback updates.
    #  @param self The object pointer.
    #  @param feedback The analysis' feedback.
    def handle_feedback(self, feedback):
        status = feedback.feedback.status
        self.controller.audio_analysis_status_updated.emit(self.video_id, status)
        self.controller.gui_node.log_debug(
            "Analysis of '{0}' (originally '{1}') finished stage {2}.".format(
                self.local_url,
                self.video_id,
                status
            )
        )

    ## Callback for an analysis' result.
    #  @param self The object pointer.
    #  @param future The finished future object containing the result's value.
    def handle_result(self, future):
        result = future.result().result
        self.controller.handle_completed_audio_analysis(
            self.video_id,
            result.characteristics
        )

## A class used to pipe data back and forth from the sound file player action server.
class SoundFilePlayerManager(object):

    ## The constructor.
    #  @param self The object pointer.
    #  @param controller The GUI controller.
    def __init__(self, controller):
        self.controller = controller
        self.reset()

    ## Reset to an 'initial' state.
    #  @param self The object pointer.
    def reset(self):
        self.video_id = None
        self.local_url = None
        self.characteristics = None
        self.active = False
        self.paused = False
        self.stopped = False
        self.send_sound_file_playback_goal_future = None
        self.sound_file_playback_result_future = None

    ## Send a goal to the action server to start playback of a sound file.
    #  @param self The object pointer.
    #  @param video_id The unique video ID according to YouTube that was audio was downloaded from.
    #  @param local_url The absolute filename of the sound file saved locally.
    #  @param characteristics The characteristics of the audio found from analysis.
    #  @return Whether or not the goal response's future is initialized.
    def send_goal(self, video_id, local_url, characteristics):
        self.reset()
        self.video_id = video_id
        self.local_url = local_url
        self.characteristics = characteristics
        self.active = True
        self.send_sound_file_playback_goal_future = self.controller.gui_node.request_play_sound_file(
            self.handle_feedback,
            self.local_url,
            self.characteristics
        )
        if self.send_sound_file_playback_goal_future:
            self.send_sound_file_playback_goal_future.add_done_callback(self.handle_request_response)
            return True
        else:
            return False

    ## Callback for the play request's result (accepted or rejected?).
    #  @param self The object pointer.
    #  @param future The finished future object containing the response.
    def handle_request_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.active = False
            self.controller.gui_node.log_err(
                "Request to play sound file was rejected: '{0}'".format(self.local_url)
            )
        else:
            self.sound_file_playback_result_future = goal_handle.get_result_async()
            self.sound_file_playback_result_future.add_done_callback(self.handle_result)

    ## Callback for a playback's feedback updates.
    #  @todo Implement playback title.
    #  @param self The object pointer.
    #  @param feedback The playback's feedback.
    def handle_feedback(self, feedback):
        update = feedback.feedback.update
        self.paused = update.is_paused
        self.controller.playback_status_updated.emit(
            update,
            "",
            self.active
        )

    ## Callback for a play request's result.
    #  @param self The object pointer.
    #  @param future The finished future object containing the result's value.
    def handle_result(self, future):
        result = future.result().result
        self.controller.gui_node.log_info(
            "Finished playing '{0}' (originally from {1}).".format(self.video_id, self.local_url)
        )
        self.active = False
        self.stopped = result.was_stopped
        self.controller.handle_completed_sound_file_playback(self.video_id)

## A controller for the smart home hub node, and a utility for the GUI as well.
class GuiController(QObject):

    #
    # Qt Signals
    #

    ## Emits a signal that a video reuested to be downloaded was confirmed
    audio_download_queue_confirmed = pyqtSignal(dict)
    ## Emits the audio download's latest progress for the corresponding video
    audio_download_completion_updated = pyqtSignal(str, float)
    ## Emits the audio analysis' latest status
    audio_analysis_status_updated = pyqtSignal(str, int)
    ## Emits the video ID of a queued sound that is about to start playing
    starting_sound_file_playback = pyqtSignal(str)
    ## Emits updates on the current sound file playback status
    playback_status_updated = pyqtSignal(PlaybackUpdate, str, bool)

    ## The constructor.
    #  @param self The object pointer.
    #  @param parent This object's optional Qt parent.
    def __init__(self, parent=None):
        super(GuiController, self).__init__(parent)

        self.one_hertz_timer = QTimer(parent=self)

        self.audio_download_managers = {}
        self.audio_analysis_managers = {}
        self.queued_audios = OrderedDict()
        self.sound_file_player_manager = SoundFilePlayerManager(self)

        # Init ROS and create node interface
        rclpy_init(args=sargv)
        self.gui_node = GuiNode(self)

    ## Start all peripherals.
    #  @param self The object pointer.
    def start(self):
        self.gui_node.traffic_light_start()
        self.one_hertz_timer.start(1000)

    ## Blocking call to stop all peripherals.
    #  @param self The object pointer.
    def stop(self):
        self.one_hertz_timer.stop()
        self.gui_node.traffic_light_stop()

    ## Helper function to pass the sound file playback command to the ROS node interface.
    #  @param self The object pointer.
    #  @param command The playback command to issue.
    def send_playback_command(self, command):
        if -1 == command:
            if self.sound_file_player_manager.paused or self.sound_file_player_manager.stopped:
                command = RequestPlaybackCommand.Request.RESUME
            else:
                command = RequestPlaybackCommand.Request.PAUSE
        if (
            (not self.sound_file_player_manager.active)
            and (command == RequestPlaybackCommand.Request.RESUME)
        ):
            self.check_for_next_playback(True)
        self.gui_node.send_playback_command(command)

    ## Handle the user's request to queue a new YouTube video for sound file playback.
    #  If the listing is not set, simply ignore the request.
    #  @param self The object pointer.
    #  @param youtube_listing_dict The YouTube query result that describes the video.
    def queue_youtube_video_for_download(self, youtube_listing_dict):
        video_id = youtube_listing_dict["id"]
        if video_id:
            audio_download_manager = AudioDownloadManager(self)
            if audio_download_manager.send_goal(video_id):
                self.audio_download_queue_confirmed.emit(youtube_listing_dict)
                self.audio_download_managers[video_id] = audio_download_manager
                self.queued_audios[video_id] = QueuedAudio(youtube_listing_dict)
            else:
                self.gui_node.log_err("Failed to send audio download request.")

    ## Handle a YouTube video download having been completed.
    #  @param self The object pointer.
    #  @param video_id The unique YouTube video ID.
    #  @param local_urls The list of local file URLs that the download(s) were saved to.
    def handle_completed_video_download(self, video_id, local_urls):
        self.gui_node.log_info(
            "Video with id '{0}' saved locally to {1}.".format(
                video_id,
                local_urls
        ))

        # TODO: improve this, for now assume local_urls[1] is the WAV file
        wav_url = local_urls[1]
        self.queued_audios[video_id].local_url = wav_url
        del self.audio_download_managers[video_id]

        audio_analysis_manager = AudioAnalysisManager(self)
        if audio_analysis_manager.send_goal(video_id, wav_url):
            self.audio_analysis_managers[video_id] = audio_analysis_manager
        else:
            self.gui_node.log_err("Failed to send audio analysis request.")

    ## Handle a sound file audio analysis having completed.
    #  @param self The object pointer.
    #  @param video_id The original unique YouTube video ID.
    #  @param characteristics The audio characteristics found.
    def handle_completed_audio_analysis(self, video_id, characteristics):
        self.gui_node.log_info(
            "Finished audio analysis for video with id '{0}'.".format(video_id)
        )
        self.queued_audios[video_id].characteristics = characteristics
        del self.audio_analysis_managers[video_id]
        self.check_for_next_playback(False)

    ## Handle a sound file's playback having finished.
    #  @param self The object pointer.
    #  @param video_id The unique YouTube video ID.
    def handle_completed_sound_file_playback(self, video_id):
        self.playback_status_updated.emit(
            PlaybackUpdate(),
            "",
            False
        )
        del self.queued_audios[video_id]
        self.check_for_next_playback(False)

    ## Check if the next queued downloaded sound file, if any, should be started.
    #  If any should, the request is sent. If not, this does nothing.
    #  @param self The object pointer.
    #  @param ignore_stopped Whether or not the next playback should proceed
    #  even though playback is currently stopped.
    def check_for_next_playback(self, ignore_stopped):
        if (
            (not self.sound_file_player_manager.active)
            and (ignore_stopped or (not self.sound_file_player_manager.stopped))
            and self.queued_audios
        ):
            video_id = next(iter(self.queued_audios))
            local_url = self.queued_audios[video_id].local_url
            characteristics = self.queued_audios[video_id].characteristics
            if local_url:
                self.sound_file_player_manager.send_goal(
                    video_id,
                    local_url,
                    characteristics
                )
                self.starting_sound_file_playback.emit(video_id)
