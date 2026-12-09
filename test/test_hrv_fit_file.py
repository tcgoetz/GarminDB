"""Test FIT file parsing."""

__author__ = "Tom Goetz"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import unittest
import logging
import tempfile
from pathlib import Path

import fitfile
from idbutils import DbParams, FileProcessor

from garmindb.garmindb import HrvStatusSummary
from garmindb.hrv_fit_file_processor import HrvFitFileProcessor

from test_fit_file import TestFitFile


root_logger = logging.getLogger()
handler = logging.FileHandler('test_hrv_fit_file.log', 'w')
root_logger.addHandler(handler)
root_logger.setLevel(logging.DEBUG)

logger = logging.getLogger(__name__)


class TestHrvFitFile(TestFitFile):
    """Class for testing FIT file parsing."""

    def check_hrv_status_file(self, filename):
        logger.info('parsing %s', filename)
        fit_file = fitfile.file.File(filename, self.measurement_system)
        logger.info('%s (%s) hrv status file message types: %s', filename, fit_file.time_created_local, fit_file.message_types)
        self.check_message_types(fit_file, dump_message=True)
        self.check_file_id(fit_file, fitfile.FileType.hrv_status)

    def test_import_hrv_status_fields(self):
        path = Path(__file__).parent / 'test_files/fit/hrv/anonymized_HRV_STATUS.fit'
        fit_file = fitfile.File(str(path), self.measurement_system)
        with tempfile.TemporaryDirectory() as directory:
            processor = HrvFitFileProcessor(DbParams(db_type='sqlite', db_path=directory))
            processor.write_file(fit_file)
            timestamp = fit_file[fitfile.MessageType.hrv_status_summary][0].fields.timestamp
            row = HrvStatusSummary.get(processor.hrv_db, timestamp)
            self.assertEqual(row.last_night_average, 53)
            self.assertEqual(row.last_night, 87)
            self.assertEqual(row.baseline_low, 49)
            self.assertEqual(row.baseline_high, 62)
            self.assertEqual(row.baseline_balanced_low, 49)
            self.assertEqual(row.baseline_balanced_high, 62)

    def test_parse_hrv_status(self):
        # root_logger.setLevel(logging.DEBUG)
        hrv_path = self.file_path + '/hrv'
        file_names = FileProcessor.dir_to_files(hrv_path, fitfile.file.name_regex, False)
        if len(file_names) > 0:
            for file_name in file_names:
                self.check_hrv_status_file(file_name)
        else:
            logger.error("Add test files to %s", hrv_path)


if __name__ == '__main__':
    unittest.main(verbosity=2)
