"""Test the order in which FIT file messages are written to the database."""

__author__ = "Daniel Bellen"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import unittest

import fitfile

from garmindb.fit_file_processor import FitFileProcessor


class RecordingFitFileProcessor(FitFileProcessor):
    """FitFileProcessor that records the order of message type writes instead of writing to a database."""

    def __init__(self):
        self.written = []

    def _FitFileProcessor__write_message_type(self, fit_file, message_type):
        if message_type in fit_file.message_types:
            self.written.append(message_type)


class FakeFitFile():
    """Minimal stand in for a parsed FIT file."""

    filename = 'test_ACTIVITY.fit'
    time_created_local = None
    type = fitfile.FileType.activity
    messages = []

    def __init__(self, message_types):
        self.message_types = message_types


class TestFitMessageOrder(unittest.TestCase):
    """Child rows of an activity need the activities row, so session messages have to be written first."""

    def test_session_written_before_dependent_messages(self):
        # Order of first appearance in a running activity file from a Forerunner 965.
        message_types = [fitfile.MessageType.file_id, fitfile.MessageType.activity, fitfile.MessageType.activity_metrics,
                         fitfile.MessageType.record, fitfile.MessageType.lap, fitfile.MessageType.event, fitfile.MessageType.session,
                         fitfile.MessageType.device_info, fitfile.MessageType.best_effort]
        processor = RecordingFitFileProcessor()
        processor._write_message_types(FakeFitFile(message_types), message_types)
        written = processor.written
        self.assertCountEqual(written, message_types)
        for dependent in (fitfile.MessageType.activity_metrics, fitfile.MessageType.best_effort,
                          fitfile.MessageType.record, fitfile.MessageType.lap):
            self.assertLess(written.index(fitfile.MessageType.session), written.index(dependent), dependent)


if __name__ == '__main__':
    unittest.main(verbosity=2)
