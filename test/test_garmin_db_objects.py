"""Test Garmin database data."""

__author__ = "Tom Goetz"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import datetime
import tempfile
import unittest
import logging
import datetime
# from sqlalchemy.exc import LookupError

import fitfile
import idbutils

from garmindb import GarminConnectConfigManager
from garmindb.garmindb import GarminDb, File, Attributes, DailySummary, MonitoringDb, MonitoringClimb


root_logger = logging.getLogger()
handler = logging.FileHandler('garmin_db_objects.log', 'w')
root_logger.addHandler(handler)
root_logger.setLevel(logging.INFO)

logger = logging.getLogger(__name__)


class TestGarminDbObjects(unittest.TestCase):
    """Class for testing Garmin database data."""

    @classmethod
    def setUpClass(cls):
        cls.garmin_db = GarminDb(GarminConnectConfigManager().get_db_params(test_db=True))

    def check_file_obj(self, filename_with_path, file_type, file_serial_number):
        (file_id, file_name) = File.name_and_id_from_path(filename_with_path)
        file_dict = {
            'id'            : file_id,
            'name'          : file_name,
            'type'          : file_type,
            'serial_number' : file_serial_number,
        }
        logger.info("check_file_table: %r", file_dict)
        File.insert_or_update(self.garmin_db, file_dict)
        file = File.get(self.garmin_db, file_id)
        self.assertEqual(file.id, file_dict['id'])
        self.assertEqual(file.name, file_dict['name'])
        self.assertEqual(file.type, file_dict['type'])
        self.assertEqual(file.serial_number, file_dict['serial_number'])

    def test_file_good(self):
        file_id = 123345678
        filename = '%d.fit' % file_id
        filename_with_path = '/test/directory/' + filename
        file_type = File.FileType.fit_goals
        file_serial_number = 987654321
        self.check_file_obj(filename_with_path, file_type, file_serial_number)

    def test_file_good_with_activity_name(self):
        file_id = 123345678
        filename = '%d_ACTIVITY.fit' % file_id
        filename_with_path = '/test/directory/' + filename
        file_type = File.FileType.fit_goals
        file_serial_number = 987654321
        self.check_file_obj(filename_with_path, file_type, file_serial_number)

    def test_file_good_with_watch_name(self):
        file_id = 'SBK82515'
        filename = '%s.fit' % file_id
        filename_with_path = '/test/directory/' + filename
        file_type = File.FileType.fit_goals
        file_serial_number = 987654321
        self.check_file_obj(filename_with_path, file_type, file_serial_number)

    def test_file_xbad_type(self):
        file_id = 123345678
        filename = '%d.fit' % file_id
        filename_with_path = '/test/directory/' + filename
        file_type = 'xxxxx'
        file_serial_number = 987654321
        with self.assertRaises(LookupError):
            self.check_file_obj(filename_with_path, file_type, file_serial_number)

    def test_file_type(self):
        file_types_list = list(File.FileType)
        self.assertIn(File.FileType.convert(fitfile.FileType.goals), file_types_list)

    def test_get_default(self):
        result = Attributes.get(self.garmin_db, 'test_String')
        self.assertEqual(result, None)
        result = Attributes.get(self.garmin_db, 'test_String', 'default_value')
        self.assertEqual(result, 'default_value')
        #
        result = Attributes.get_string(self.garmin_db, 'test_String')
        self.assertEqual(result, None)
        result = Attributes.get_string(self.garmin_db, 'test_String', 'default_value')
        self.assertEqual(result, 'default_value')

    def test_set_get_default(self):
        Attributes.set(self.garmin_db, 'test_String', 'test_value')
        result = Attributes.get_string(self.garmin_db, 'test_String')
        self.assertEqual(result, 'test_value')
        result = Attributes.get_string(self.garmin_db, 'test_String', 'default_value')
        self.assertEqual(result, 'test_value')
        #
        Attributes.set_if_unset(self.garmin_db, 'test_String', 'test_value2')
        result = Attributes.get_string(self.garmin_db, 'test_String')
        self.assertEqual(result, 'test_value')

    def test_get_float(self):
        Attributes.set(self.garmin_db, 'test_String', 2.2)
        result = Attributes.get_float(self.garmin_db, 'test_String')
        self.assertEqual(result, 2.2)
        result = Attributes.get_float(self.garmin_db, 'test_String', 'default_value')
        self.assertEqual(result, 2.2)
        #
        Attributes.set_if_unset(self.garmin_db, 'test_String', 2.2)
        result = Attributes.get_float(self.garmin_db, 2.2)

    def test_measurement_system(self):
        result = Attributes.measurements_type(self.garmin_db, fitfile.MeasurementSystem.metric)
        self.assertEqual(result, fitfile.MeasurementSystem.metric)
        for value in fitfile.MeasurementSystem:
            Attributes.set(self.garmin_db, 'measurement_system', value)
            result = Attributes.measurements_type(self.garmin_db)
            self.assertEqual(result, value)

    def test_monitoring_climb_floors_units(self):
        day = datetime.datetime(2026, 6, 1)
        ascent = fitfile.Distance.from_meters(30.0)
        for system in (fitfile.MeasurementSystem.metric, fitfile.MeasurementSystem.statute):
            with tempfile.TemporaryDirectory() as tmp_dir:
                mon_db = MonitoringDb(idbutils.DbParams(db_type='sqlite', db_path=tmp_dir))
                cum_ascent = fitfile.Distance.feet_or_meters(ascent, system)
                with mon_db.managed_session() as session:
                    MonitoringClimb.s_insert_or_update(
                        session, {'timestamp': day + datetime.timedelta(hours=12), 'cum_ascent': cum_ascent}
                    )
                    stats = MonitoringClimb.get_daily_stats(session, day, system)
                self.assertEqual(stats['floors'], 10, f'Expected 10 floors for {system} (cum_ascent={cum_ascent})')
    
    def test_daily_summary_weekly_intensity_time(self):
        week_start = datetime.datetime(2025, 3, 5)
        # (moderate minutes, vigorous minutes) for each day of the week, with some days without any activity
        days = [(30, 10), (0, 0), (60, 0), (0, 15), (45, 0), (0, 0), (20, 0)]
        for index, (moderate_mins, vigorous_mins) in enumerate(days):
            DailySummary.insert_or_update(self.garmin_db, {
                'day'                       : week_start + datetime.timedelta(days=index),
                'moderate_activity_time'    : datetime.time(moderate_mins // 60, moderate_mins % 60),
                'vigorous_activity_time'    : datetime.time(vigorous_mins // 60, vigorous_mins % 60),
                'intensity_time_goal'       : datetime.time(2, 30),
            })
        with self.garmin_db.managed_session() as session:
            stats = DailySummary.get_weekly_stats(session, week_start)
        # the weekly times are the totals for the week, as Garmin Connect reports them
        self.assertEqual(stats['moderate_activity_time'], datetime.time(2, 35))
        self.assertEqual(stats['vigorous_activity_time'], datetime.time(0, 25))
        # vigorous minutes count double towards intensity minutes
        self.assertEqual(stats['intensity_time'], datetime.time(3, 25))
        # the goal is a weekly goal stored on every day, so it is not summed
        self.assertEqual(stats['intensity_time_goal'], datetime.time(2, 30))


if __name__ == '__main__':
    unittest.main(verbosity=2)
