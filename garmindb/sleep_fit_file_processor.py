"""Class that takes a parsed sleep FIT file object and imports it into a database."""

__author__ = "Tom Goetz"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import logging
import sys
import datetime

import fitfile

from .garmindb import SleepDb, SleepEvents, SleepAssessments, Sleep, Naps
from .fit_data import FitData
from .fit_file_processor import FitFileProcessor


logger = logging.getLogger(__file__)
logger.addHandler(logging.StreamHandler(stream=sys.stdout))
root_logger = logging.getLogger()


class GarminSleepFitData(FitData):
    """Class for importing sleep FIT files into a database."""

    _progress_label = 'Processing sleep FIT files'

    def __init__(self, input_dir, latest, measurement_system, debug, simple_output=False):
        """
        Return an instance of GarminSleepFitData.

        Parameters:
        ----------
        input_dir (string): directory (full path) to check for monitoring data files
        latest (Boolean): check for latest files only
        measurement_system (enum): which measurement system to use when importing the files
        debug (Boolean): enable debug logging
        simple_output (Boolean): print progress as lines instead of a progress bar

        """
        super().__init__(input_dir, debug, latest, True, [fitfile.FileType.sleep], measurement_system, simple_output=simple_output)


class SleepFitFileProcessor(FitFileProcessor):
    """Class that takes a parsed sleep FIT file object and imports it into a database."""

    def __init__(self, db_params, debug=0):
        """
        Return a new SleepFitFileProcessor instance.

        Paramters:
        db_params (dict): database access configuration
        debug (Boolean): if True, debug logging is enabled
        """
        super().__init__(db_params, debug=debug)
        self.sleep_db = SleepDb(self.db_params, self.debug - 1)

    def write_file(self, fit_file):
        """Given a Fit File object, write all of its messages to the DB."""
        self.sleep_start = None
        self.sleep_stop = None
        self.overall_sleep_score = None
        self.nap = False
        # the duration of the current sleep event is the time from the last event, so track last events
        self.last_sleep_event = None
        self.last_sleep_level = None
        self.time_in_level = {
            fitfile.fields.SleepActivityLevel.awake : datetime.timedelta(),
            fitfile.fields.SleepActivityLevel.light_sleep : datetime.timedelta(),
            fitfile.fields.SleepActivityLevel.deep_sleep : datetime.timedelta(),
            fitfile.fields.SleepActivityLevel.rem_sleep : datetime.timedelta()
        }
        with self.garmin_db.managed_session() as self.garmin_db_session, self.sleep_db.managed_session() as self.sleep_db_session:
            self._write_message_types(fit_file, fit_file.message_types)
            if self.sleep_start is None or not fitfile.checks.dt_is_valid(self.sleep_start) or self.sleep_stop is None or not fitfile.checks.dt_is_valid(self.sleep_stop):
                raise ValueError(f'bad sleep time for fitfile {fit_file}: type {fit_file.type} start {self.sleep_start} stop {self.sleep_stop}')
            if not self.nap:
                sleep = {
                    'day'           : fit_file.utc_datetime_to_local(self.sleep_stop).replace(hour=0, minute=0, second=0, microsecond=0),
                    'start'         : fit_file.utc_datetime_to_local(self.sleep_start),
                    'end'           : fit_file.utc_datetime_to_local(self.sleep_stop),
                    'total_sleep'   : fitfile.conversions.timedelta_to_time(self.time_in_level[fitfile.fields.SleepActivityLevel.light_sleep]
                                                                            + self.time_in_level[fitfile.fields.SleepActivityLevel.deep_sleep]
                                                                            + self.time_in_level[fitfile.fields.SleepActivityLevel.rem_sleep]),
                    'deep_sleep'    : fitfile.conversions.timedelta_to_time(self.time_in_level[fitfile.fields.SleepActivityLevel.deep_sleep]),
                    'light_sleep'   : fitfile.conversions.timedelta_to_time(self.time_in_level[fitfile.fields.SleepActivityLevel.light_sleep]),
                    'rem_sleep'     : fitfile.conversions.timedelta_to_time(self.time_in_level[fitfile.fields.SleepActivityLevel.rem_sleep]),
                    'awake'         : fitfile.conversions.timedelta_to_time(self.time_in_level[fitfile.fields.SleepActivityLevel.awake]),
                    'score'         : self.overall_sleep_score
                }
                root_logger.debug("sleep summary: %r", sleep)
                Sleep.s_insert_or_update(self.sleep_db_session, sleep)

    def _write_sleep_data_info_entry(self, fit_file, message_fields):
        # old sleep files use sleep_data_info for start
        if self.sleep_start is None and fitfile.checks.dt_is_valid(message_fields.timestamp):
            root_logger.debug("sleep data info: %s", message_fields.timestamp)
            self.sleep_start = message_fields.timestamp
            self.last_sleep_event = self.sleep_start

    def _write_sleep_end_entry(self, fit_file, message_fields):
        # old sleep files use sleep_end for end
        if self.sleep_stop is None and fitfile.checks.dt_is_valid(message_fields.timestamp):
            root_logger.debug("sleep end: %s", message_fields.timestamp)
            self.sleep_stop = message_fields.timestamp

    def _write_event_entry(self, fit_file, message_fields):
        # new sleep files use start and stop events for sleep start and stop
        if message_fields.get('event') == fitfile.fields.Event.detect_sleep:
            if message_fields.get('event_type') == fitfile.fields.EventType.start and fitfile.checks.dt_is_valid(message_fields.timestamp):
                self.sleep_start = message_fields.timestamp
                self.last_sleep_event = self.sleep_start
                root_logger.debug("sleep start event: %s", self.sleep_start)
            elif message_fields.get('event_type') == fitfile.fields.EventType.stop and fitfile.checks.dt_is_valid(message_fields.timestamp):
                self.sleep_stop = message_fields.timestamp
                root_logger.debug("sleep stop event: %s", self.sleep_stop)

    def _write_nap_event_entry(self, fit_file, message_fields):
        self.nap = True
        self.sleep_start = message_fields.get('start_time')
        self.sleep_stop = message_fields.get('end_time')
        if self.sleep_start is None or not fitfile.checks.dt_is_valid(self.sleep_start) or self.sleep_stop is None or not fitfile.checks.dt_is_valid(self.sleep_stop):
            raise ValueError(f'bad nap time for fitfile {fit_file}: type {fit_file.type} start {self.sleep_start} stop {self.sleep_stop}')
        sleep = {
            'day'           : fit_file.utc_datetime_to_local(self.sleep_stop).replace(hour=0, minute=0, second=0, microsecond=0),
            'start'         : fit_file.utc_datetime_to_local(self.sleep_start),
            'end'           : fit_file.utc_datetime_to_local(self.sleep_stop),
            'duration'      : fitfile.conversions.timedelta_to_time(self.sleep_stop - self.sleep_start),
            'feedback'      : message_fields.get('nap_period_feedback'),
        }
        root_logger.debug("sleep summary: %r", sleep)
        Naps.s_insert_or_update(self.sleep_db_session, sleep)

    def _write_sleep_level_entry(self, fit_file, message_fields):
        sleep_level = message_fields.get('sleep_level')
        # don't record consecutive awake events
        if sleep_level is not fitfile.fields.SleepActivityLevel.awake or self.last_sleep_level is not fitfile.fields.SleepActivityLevel.awake:
            # don't record unmeasurable sleep events
            if sleep_level.value > fitfile.fields.SleepActivityLevel.unmeasurable.value and self.last_sleep_event is not None and message_fields.timestamp > self.last_sleep_event:
                duration = fitfile.conversions.timedelta_to_time(message_fields.timestamp - self.last_sleep_event)
                self.time_in_level[sleep_level] += fitfile.conversions.time_to_timedelta(duration)
                sleep_event = {
                    'timestamp' : fit_file.utc_datetime_to_local(self.last_sleep_event),
                    'event'     : sleep_level.name,
                    'duration'  : duration
                }
                root_logger.debug("sleep level event: %r -> %r", message_fields, sleep_event)
                SleepEvents.s_insert_or_update(self.sleep_db_session, sleep_event)
            self.last_sleep_event = message_fields.timestamp
            self.last_sleep_level = sleep_level

    def _write_sleep_assessment_entry(self, fit_file, message_fields):
        if fit_file.end_time:
            self.overall_sleep_score = message_fields.get('overall_sleep_score')
            sleep_assessment = {
                'day'                       : fit_file.end_time.date(),
                'combined_awake_score'      : message_fields.get('combined_awake_score'),
                'awake_time_score'          : message_fields.get('awake_time_score'),
                'awakenings_count_score'    : message_fields.get('awakenings_count_score'),
                'sleep_duration_score'      : message_fields.get('sleep_duration_score'),
                'light_sleep_score'         : message_fields.get('light_sleep_score'),
                'overall_sleep_score'       : message_fields.get('overall_sleep_score'),
                'sleep_quality_score'       : message_fields.get('sleep_quality_score'),
                'sleep_recovery_score'      : message_fields.get('sleep_recovery_score'),
                'rem_sleep_score'           : message_fields.get('rem_sleep_score'),
                'sleep_restlessness_score'  : message_fields.get('sleep_restlessness_score'),
                'awakenings_count'          : message_fields.get('awakenings_count'),
            }
            logger.debug("sleep level assessment: %r -> %r", message_fields, sleep_assessment)
            SleepAssessments.s_insert_or_update(self.sleep_db_session, sleep_assessment)
        else:
            logger.info("fit_file %s skipping sleep_assessment - no end_time %s", fit_file.filename, fit_file)
